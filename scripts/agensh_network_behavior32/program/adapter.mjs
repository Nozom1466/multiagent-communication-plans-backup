/** Uniform action encoding for the NEW native 32-agent study.
 * No model inference, environment mutation, semantic parameter repair, or retry.
 * The caller must log `audit`, count every attempt, and return `feedback` on error.
 */
const object = value => value !== null && typeof value === "object" && !Array.isArray(value);
const copy = value => structuredClone(value);
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function parameters(entry) {
  const schema = copy(entry.function.parameters);
  if (schema.type !== "object" || !object(schema.properties) || !Array.isArray(schema.required))
    throw new Error("Each tool needs an explicit object schema, properties, and required list");
  if (schema.additionalProperties !== false) throw new Error("Tool schemas must forbid extra arguments");
  // Match the inherited native tool checker: nonblank strings, at most 2,000 characters.
  for (const value of Object.values(schema.properties)) {
    if (value.type === "string") {
      value.minLength = Math.max(value.minLength ?? 0, 1);
      value.maxLength = Math.min(value.maxLength ?? 2000, 2000);
    }
  }
  return schema;
}

function menuMap(menu) {
  if (!Array.isArray(menu) || !menu.length) throw new Error("A nonempty tool menu is required");
  const map = new Map();
  for (const entry of menu) {
    const name = entry?.function?.name;
    if (entry.type !== "function" || typeof name !== "string" || !name || map.has(name))
      throw new Error("Tool names must be unique functions");
    map.set(name, parameters(entry));
  }
  if (!map.has("wait") || !map.has("end_shift"))
    throw new Error("Both wait and explicit end_shift must remain available");
  return map;
}

/** Disjoint alternatives constrain syntax, never the model's chosen action. */
export function actionEnvelopeSchema(menu) {
  return {
    anyOf: [...menuMap(menu)].map(([name, argumentsSchema]) => ({
      type: "object", additionalProperties: false, required: ["name", "arguments"],
      properties: {name: {type: "string", enum: [name]}, arguments: argumentsSchema},
    })),
  };
}

export const ACTION_FORMAT_INSTRUCTION =
  "Choose your own next action from the available tool list. Return exactly one JSON object " +
  "with keys name and arguments. The name must be a listed tool name; arguments must match that tool's schema. " +
  "Supply every required argument exactly as the tool schema specifies. Do not add explanation " +
  "outside the object. Waiting and ending your own shift are available actions. " +
  "Only an explicit end_shift action ends your shift; ordinary text is an invalid action.";

/** Recommended common transport: JSON-schema output, without model-specific tool parsers.
 * Menus remain visible in full. Use the same transport and instruction for every model.
 */
export function buildActionRequest({model, messages, menu, seed, maxTokens = 512,
                                    temperature = 0.4, topP = 0.9}) {
  if (!Number.isInteger(maxTokens) || maxTokens <= 0) throw new Error("Invalid maxTokens");
  if (!Array.isArray(messages) || !messages.length) throw new Error("Messages required");
  const schema = actionEnvelopeSchema(menu);
  const visibleMenu = menu.map(entry => ({...copy(entry), function: {
    ...copy(entry.function), parameters: parameters(entry),
  }}));
  const instruction = ACTION_FORMAT_INSTRUCTION + "\nAvailable tools (JSON Schema):\n" + JSON.stringify(visibleMenu);
  const prepared = copy(messages);
  if (prepared[0].role === "system") prepared[0].content += "\n\n" + instruction;
  else prepared.unshift({role: "system", content: instruction});
  return {model, messages: prepared, seed, temperature, top_p: topP,
    max_completion_tokens: maxTokens, n: 1,
    response_format: {type: "json_schema", json_schema: {
      name: "agent_action", strict: true, schema,
    }},
  };
}

/** Validator deliberately covers the native menus' simple JSON schemas only.
 * Unsupported schema keywords fail at registration, never silently weaken validation.
 */
const SUPPORTED = new Set(["type", "description", "title", "properties", "required",
  "additionalProperties", "enum", "const", "minLength", "maxLength", "minimum", "maximum",
  "items", "minItems", "maxItems", "anyOf", "oneOf"]);
function validate(schema, value, path, errors) {
  for (const key of Object.keys(schema)) if (!SUPPORTED.has(key)) throw new Error("Unsupported schema keyword: " + key);
  if (schema.anyOf || schema.oneOf) {
    const choices = schema.anyOf ?? schema.oneOf;
    const hits = choices.filter(choice => { const local = []; validate(choice, value, path, local); return !local.length; }).length;
    if (!(schema.anyOf ? hits > 0 : hits === 1)) errors.push(path + " does not match the allowed schema alternatives");
    return;
  }
  if (schema.enum && !schema.enum.some(item => equal(item, value))) errors.push(path + " is not an allowed value");
  if (Object.hasOwn(schema, "const") && !equal(schema.const, value)) errors.push(path + " has the wrong fixed value");
  const matches = {object: object(value), array: Array.isArray(value), string: typeof value === "string",
    number: typeof value === "number" && Number.isFinite(value),
    integer: Number.isInteger(value), boolean: typeof value === "boolean", null: value === null};
  if (schema.type && !matches[schema.type]) { errors.push(path + " must be " + schema.type); return; }
  if (object(value)) {
    for (const required of schema.required ?? []) if (!Object.hasOwn(value, required)) errors.push(path + "." + required + " is required");
    for (const [key, item] of Object.entries(value)) {
      if (Object.hasOwn(schema.properties ?? {}, key)) validate(schema.properties[key], item, path + "." + key, errors);
      else if (schema.additionalProperties === false) errors.push(path + "." + key + " is not allowed");
    }
  }
  if (typeof value === "string") {
    if (!value.trim()) errors.push(path + " must not be blank");
    if (schema.minLength !== undefined && value.length < schema.minLength) errors.push(path + " is too short");
    if (schema.maxLength !== undefined && value.length > schema.maxLength) errors.push(path + " is too long");
  }
  if (typeof value === "number") {
    if (schema.minimum !== undefined && value < schema.minimum) errors.push(path + " is below minimum");
    if (schema.maximum !== undefined && value > schema.maximum) errors.push(path + " is above maximum");
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) errors.push(path + " has too few items");
    if (schema.maxItems !== undefined && value.length > schema.maxItems) errors.push(path + " has too many items");
    if (schema.items) value.forEach((item, index) => validate(schema.items, item, path + "[" + index + "]", errors));
  }
}

/** Strict syntactic compatibility: a whole JSON object, whole single Hermes/fenced
 * envelope, or exactly one native tool call. No substring extraction or arg invention.
 */
export function parseActionResponse(response, menu) {
  const allowed = menuMap(menu);
  const errors = [];
  const choices = response?.choices;
  const choice = Array.isArray(choices) && choices.length === 1 ? choices[0] : null;
  const raw = choice?.message ?? null;
  const finishReason = choice?.finish_reason ?? null;
  let encoding = null, candidate = null;
  const audit = {response_id: response?.id ?? null, response_model: response?.model ?? null,
    finish_reason: finishReason, generation_limited: finishReason === "length",
    usage: copy(response?.usage ?? {}), raw: copy(raw), choices: copy(choices ?? null)};
  if (!choice) errors.push("Expected exactly one response choice");
  if (!object(raw)) errors.push("Missing assistant message");
  if (!["stop", "tool_calls", "length"].includes(finishReason)) errors.push("Missing or unsupported finish_reason");
  if (finishReason === "length") errors.push("Generation reached the output token limit; no action executed");
  if (raw?.refusal) errors.push("Model returned a refusal; no action executed");
  if (object(raw)) {
    const calls = raw.tool_calls;
    if (calls != null && !Array.isArray(calls)) errors.push("tool_calls must be an array");
    else if (calls?.length) {
      encoding = "native_tool_call";
      if (calls.length !== 1) errors.push("Expected one tool call, received " + calls.length);
      else {
        try {
          if (typeof calls[0]?.function?.arguments !== "string") throw new Error("argument string required");
          candidate = {name: calls[0].function.name, arguments: JSON.parse(calls[0].function.arguments)};
        } catch { errors.push("Native tool arguments must be valid JSON text"); }
      }
    } else {
      let content = typeof raw.content === "string" ? raw.content.trim() : "";
      encoding = "json_object";
      const hermes = content.match(/^<tool_call>\s*([\s\S]*?)\s*<\/tool_call>$/);
      const fence = content.match(/^```(?:json)?\s*\n([\s\S]*?)\n```$/);
      if (hermes) { content = hermes[1]; encoding = "hermes_envelope"; }
      else if (fence) { content = fence[1]; encoding = "json_fence"; }
      try { candidate = JSON.parse(content); }
      catch { errors.push("Return a single complete JSON action object, with no surrounding prose"); }
    }
  }
  if (candidate === null && !errors.length) errors.push("Action must be an object");
  if (candidate !== null) {
    if (!object(candidate)) errors.push("Action must be an object");
    else {
      for (const key of Object.keys(candidate)) if (!["name", "arguments"].includes(key)) errors.push("Unexpected action key: " + key);
      if (!allowed.has(candidate.name)) errors.push("Tool name is unavailable");
      if (!Object.hasOwn(candidate, "arguments")) errors.push("arguments is required, including {} for argument-free tools");
      else if (allowed.has(candidate.name)) validate(allowed.get(candidate.name), candidate.arguments, "arguments", errors);
    }
  }
  const ok = errors.length === 0 && candidate !== null;
  return {ok, action: ok ? copy(candidate) : null, candidate: copy(candidate),
    shouldEnd: ok && candidate.name === "end_shift", encoding, errors,
    feedback: ok ? null : "Your previous action was not executed: " + errors.join("; ") +
      ". Choose any available tool and supply its required arguments. You may wait or explicitly end_shift.",
    audit: {...audit, encoding, validation_errors: copy(errors)},
  };
}
