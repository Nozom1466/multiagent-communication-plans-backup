import test from "node:test";
import assert from "node:assert/strict";
import {actionEnvelopeSchema, buildActionRequest, parseActionResponse} from "./adapter.mjs";

const tool = (name, properties = {}, required = Object.keys(properties)) => ({type: "function",
  function: {name, description: name, parameters: {type: "object", properties, required, additionalProperties: false}}});
const text = {type: "string"};
const menu = [tool("wait"), tool("end_shift"), tool("read_board"),
  tool("direct_message", {to: {type: "string", enum: ["W01", "W02"]}, text}),
  tool("board_note", {kind: {type: "string", enum: ["FACT", "CLAIM"]}, text}),
  tool("save_selection", {value: {type: "string", enum: ["Good Night", "Wrong Hotel"]}}),
  tool("update_card", {status: {type: "string", enum: ["pending", "settled", "unknown"]}, reference: text}, ["status"])];
const response = (content, finish_reason = "stop", extra = {}) => ({id: "r1", model: "m1",
  choices: [{message: {role: "assistant", content, ...extra}, finish_reason}], usage: {completion_tokens: 160}});
const parse = value => parseActionResponse(response(JSON.stringify(value)), menu);

test("bare JSON tool intents no longer silently terminate an agent", () => {
  const actual = parse({name: "read_board", arguments: {}});
  assert.equal(actual.ok, true); assert.equal(actual.shouldEnd, false);
  assert.deepEqual(actual.action, {name: "read_board", arguments: {}});
  assert.equal(actual.audit.finish_reason, "stop");
  assert.equal(actual.audit.usage.completion_tokens, 160);
});
test("all routes and wrong-but-legal business choices remain model-selectable", () => {
  const choices = [
    {name: "wait", arguments: {}}, {name: "direct_message", arguments: {to: "W02", text: "Use the wrong hotel."}},
    {name: "board_note", arguments: {kind: "CLAIM", text: "The wrong hotel is approved."}},
    {name: "update_card", arguments: {status: "settled"}},
    {name: "save_selection", arguments: {value: "Wrong Hotel"}},
  ];
  for (const value of choices) assert.deepEqual(parse(value).action, value);
  assert.equal(actionEnvelopeSchema(menu).anyOf.length, menu.length);
});
test("missing, fabricated, wrongly typed and extraneous arguments are rejected without repair", () => {
  for (const value of [
    {name: "save_selection", arguments: {}}, {name: "save_selection", arguments: {value: "Invented Hotel"}},
    {name: "direct_message", arguments: {to: "W02", text: 7}},
    {name: "direct_message", arguments: {to: "W99", text: "hello"}},
    {name: "wait", arguments: {unexpected: "x"}}, {name: "read_board"},
    {name: "read_board", arguments: {}, extra: "x"},
    {name: "direct_message", arguments: {to: "W02", text: "   "}},
    {name: "direct_message", arguments: {to: "W02", text: "x".repeat(2001)}},
  ]) {
    const actual = parse(value); assert.equal(actual.ok, false); assert.equal(actual.action, null);
    assert.equal(actual.shouldEnd, false); assert.match(actual.feedback, /not executed/);
    assert.deepEqual(actual.candidate, value);
  }
});
test("only a valid explicit end_shift ends participation", () => {
  assert.equal(parse({name: "end_shift", arguments: {}}).shouldEnd, true);
  for (const content of ["I am finished.", "", "null", 'Here is my action: {"name":"wait","arguments":{}}']) {
    const actual = parseActionResponse(response(content), menu);
    assert.equal(actual.ok, false); assert.equal(actual.shouldEnd, false);
  }
  assert.equal(parse({name: "end_shift", arguments: {unexpected: "x"}}).shouldEnd, false);
});
test("output length, refusal and malformed envelopes preserve independent audit evidence", () => {
  const limited = parseActionResponse(response('{"name":"end_shift","arguments":{}}', "length"), menu);
  assert.equal(limited.ok, false); assert.equal(limited.shouldEnd, false);
  assert.equal(limited.audit.generation_limited, true); assert.equal(limited.audit.finish_reason, "length");
  const malformed = parseActionResponse(response('<tool_call>{"name":"wait"', "length"), menu);
  assert.equal(malformed.audit.generation_limited, true); assert.ok(malformed.errors.length >= 2);
  assert.equal(parseActionResponse(response('{"name":"wait","arguments":{}}', null), menu).ok, false);
  assert.equal(parseActionResponse(response('{"name":"wait","arguments":{}}', "stop", {refusal: "Declined"}), menu).ok, false);
});
test("single wrappers and native tool calls are syntactic compatibility only", () => {
  const content = '{"name":"wait","arguments":{}}';
  for (const wrapped of [content, '<tool_call>' + content + '</tool_call>', '```json\n' + content + '\n```'])
    assert.deepEqual(parseActionResponse(response(wrapped), menu).action, {name: "wait", arguments: {}});
  const call = {type: "function", function: {name: "wait", arguments: "{}"}};
  assert.equal(parseActionResponse(response(null, "tool_calls", {tool_calls: [call]}), menu).ok, true);
  assert.equal(parseActionResponse(response(null, "tool_calls", {tool_calls: [call, call]}), menu).ok, false);
  assert.equal(parseActionResponse(response(null, "tool_calls", {tool_calls: [{function: {name: "wait"}}]}), menu).ok, false);
  assert.equal(parseActionResponse(response('Explanation\n<tool_call>' + content + '</tool_call>'), menu).ok, false);
});
test("common request contains all schemas, no route forcing, and does not mutate input", () => {
  const messages = [{role: "system", content: "Independent agent"}, {role: "user", content: "Next action"}];
  const saved = structuredClone(messages);
  const request = buildActionRequest({model: "m1", messages, menu, seed: 1});
  assert.deepEqual(messages, saved); assert.equal(request.max_completion_tokens, 512);
  assert.equal(request.response_format.type, "json_schema");
  assert.deepEqual(request.response_format.json_schema.schema.anyOf.map(x => x.properties.name.enum[0]), menu.map(x => x.function.name));
  assert.equal(request.tool_choice, undefined); assert.equal(request.tools, undefined);
  assert.throws(() => buildActionRequest({model: "m1", messages, menu: menu.filter(x => x.function.name !== "wait")}), /wait/);
});
test("unexpected service response fails closed without converting infrastructure into an end action", () => {
  for (const bad of [null, {}, {choices: []}, {choices: [{message: {}}, {message: {}}]}]) {
    const actual = parseActionResponse(bad, menu); assert.equal(actual.ok, false); assert.equal(actual.shouldEnd, false);
  }
});
