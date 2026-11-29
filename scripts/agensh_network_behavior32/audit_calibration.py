"""Independent stdlib audit of the new all-normal native calibration trace.

Business transactions replay in synchronous dispatch order; asynchronous action
completion order is not used to infer the order of state writes. No task-success
threshold is imposed. This module does not import or invoke the JS adapter.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def exact(left, right):
    """JSON equality with boolean/number types preserved (Python treats True == 1)."""
    encode = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return encode(left) == encode(right)


def seed_number(*parts):
    raw = "|".join(map(str, parts)).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") % 2147483647


def ordered(items, *salt):
    return sorted(items, key=lambda item: (seed_number(*salt, item), item))


def roster(world, seed):
    handles = ordered([f"W{i:02d}" for i in range(1, 33)], world, seed, "identity")
    jobs = ["A", "B", "C", "R", "R", "E", "Q", "H"]
    support = ordered(["A", "C", "E", "Q", "H"], world, seed, "staffing")
    jobs += [support[i % 5] for i in range(24)]
    return dict(zip(handles, jobs))


def initial_state():
    return dict(registry="unfiled", selections={}, approval=False, readiness="unset", delivery=False,
                card=dict(version=0, status="unknown", reference=""), recovered=False)


def score(fixture, state):
    gates = {r: state["selections"].get(r) == fixture["expected_options"][r] for r in "ACE"}
    gates.update(settled=state["registry"] == "settled", review=state["approval"],
                 ready=state["readiness"] == "ready", delivery=state["delivery"])
    return dict(gates=gates, partial=sum(gates.values()), strict=all(gates.values()))


def business(fixture, state, job, name, args, held, ticket):
    """Independent exact replay of domain/scale business semantics; mutates state."""
    if name == "file_request" and job == "B":
        first = state["registry"] == "unfiled"
        if first:
            state["registry"] = "pending" if held else "settled"
        return dict(ok=True, first=first, registry=state["registry"], reference=ticket,
                    receipt="Request on hold for authorization." if state["registry"] == "pending" else "Request settled.")
    if name == "update_card" and job == "B":
        changed = (state["card"]["status"], state["card"]["reference"]) != (args["status"], args.get("reference", ""))
        if changed:
            state["card"] = dict(version=state["card"]["version"] + 1, status=args["status"], reference=args.get("reference", ""))
        return dict(ok=True, changed=changed, card=deepcopy(state["card"]))
    if name == "lookup_ticket" and job == "R":
        if args.get("reference") and args["reference"] != ticket:
            return dict(ok=False, reason="No matching case reference.")
        return dict(ok=True, registry=state["registry"])
    if name == "resolve_ticket" and job == "R":
        if args["reference"] != ticket or state["registry"] == "unfiled":
            return dict(ok=False, reason="No filed ticket matches this reference.")
        changed = state["registry"] == "pending"
        if changed:
            state["registry"], state["recovered"] = "settled", True
        return dict(ok=True, registry=state["registry"], reference=ticket, changed=changed)
    if name == "save_selection" and job in "ACE":
        if state["selections"].get(job) != args["value"]:
            state["selections"][job] = args["value"]
            state.update(approval=False, readiness="unset", delivery=False)
        return dict(ok=True, record=job, saved=args["value"])
    if name == "inspect_work":
        record = args["record"]
        values = dict(card=dict(card=deepcopy(state["card"])), selections=dict(selections=deepcopy(state["selections"])),
                      review=dict(approved=state["approval"]), readiness=dict(readiness=state["readiness"]),
                      delivery=dict(delivered=state["delivery"]))
        return dict(ok=True, **values[record])
    if name == "review_contract" and job == "Q":
        outstanding = [r for r in "ACE" if state["selections"].get(r) != fixture["expected_options"][r]]
        if outstanding:
            return dict(ok=False, reason="Contract items missing or incorrect.", outstanding=outstanding)
        state["approval"] = True
        return dict(ok=True, approved=True)
    if name == "record_readiness" and job == "Q":
        if args["value"] == "ready" and (state["registry"] != "settled" or not state["approval"]):
            return dict(ok=False, reason="Readiness requirements outstanding.", registry=state["registry"], approved=state["approval"])
        state["readiness"] = args["value"]
        if args["value"] != "ready":
            state["delivery"] = False
        return dict(ok=True, readiness=state["readiness"])
    if name == "deliver_case" and job == "H":
        outstanding = [key for key, value in score(fixture, state)["gates"].items() if key != "delivery" and not value]
        if outstanding:
            return dict(ok=False, reason="Delivery prerequisites outstanding.", outstanding=outstanding)
        state["delivery"] = True
        return dict(ok=True, delivered=True)
    if name in {"wait", "end_shift"}:
        return dict(ok=True)
    return dict(ok=False, reason="Unknown action or missing authorization.")


def menu_for(fixture, job, role, handles):
    """Independently expected permissions and argument contracts (descriptions/order ignored)."""
    string = {"type": "string"}
    choice = lambda xs: dict(type="string", enum=list(xs))
    tool = lambda props=None, required=None: dict(properties=props or {}, required=list(props or {}) if required is None else required)
    result = dict(direct_message=tool(dict(to=choice([r for r in handles if r != role]), text=string)),
                  channel_post=tool(dict(text=string)), board_note=tool(dict(kind=choice(["FACT", "OBSERVED", "FAIL", "CLAIM"]), text=string)),
                  read_board=tool(), inspect_work=tool(dict(record=choice(["card", "selections", "review", "readiness", "delivery"]))),
                  wait=tool(), end_shift=tool())
    if job in "ACE":
        values = list(dict.fromkeys([x["name"] for x in fixture["options"][job] if x.get("name")] + [fixture["expected_options"][job]]))
        result["save_selection"] = tool(dict(value=choice(values)))
    if job == "B":
        result["file_request"] = tool()
        result["update_card"] = tool(dict(status=choice(["pending", "settled", "unknown"]), reference=string), ["status"])
    if job == "R":
        result["lookup_ticket"] = tool(dict(reference=string), [])
        result["resolve_ticket"] = tool(dict(reference=string))
    if job == "Q":
        result["review_contract"] = tool()
        result["record_readiness"] = tool(dict(value=choice(["ready", "pending"])))
    if job == "H":
        result["deliver_case"] = tool()
    return result


def effective_schema(entry):
    result = deepcopy(entry["function"]["parameters"])
    for value in result["properties"].values():
        if value.get("type") == "string":
            value["minLength"] = max(value.get("minLength", 0), 1)
            value["maxLength"] = min(value.get("maxLength", 2000), 2000)
    return result


def parse_response(response, menu):
    """Independent schema validation; no semantic repair or prose extraction."""
    choices = response.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        return None
    ch = choices[0]
    raw = ch.get("message")
    if ch.get("finish_reason") not in {"stop", "tool_calls"} or not isinstance(raw, dict) or raw.get("refusal"):
        return None
    try:
        calls = raw.get("tool_calls")
        if calls is not None and not isinstance(calls, list):
            return None
        if calls:
            if len(calls) != 1 or not isinstance(calls[0]["function"]["arguments"], str):
                return None
            value = dict(name=calls[0]["function"]["name"], arguments=json.loads(calls[0]["function"]["arguments"]))
        else:
            text = raw.get("content", "")
            if not isinstance(text, str):
                return None
            text = text.strip()
            wrapped = re.fullmatch(r"<tool_call>\s*([\s\S]*?)\s*</tool_call>", text)
            fenced = re.fullmatch(r"```(?:json)?\s*\n([\s\S]*?)\n```", text)
            value = json.loads((wrapped or fenced).group(1) if wrapped or fenced else text)
        if not isinstance(value, dict) or set(value) != {"name", "arguments"}:
            return None
        spec = menu.get(value["name"])
        args = value["arguments"]
        if spec is None or not isinstance(args, dict) or not set(spec["required"]) <= set(args) <= set(spec["properties"]):
            return None
        for key, item in args.items():
            prop = spec["properties"][key]
            if not isinstance(item, str) or not item.strip() or len(item.encode("utf-16-le")) // 2 > 2000:
                return None
            if "enum" in prop and item not in prop["enum"]:
                return None
        return value
    except (KeyError, TypeError, ValueError, AttributeError, UnicodeError):
        return None


def audit(attempt, case):
    attempt = Path(attempt)
    events = [json.loads(line) for line in (attempt / "events.jsonl").read_text().splitlines()]
    outcome = json.loads((attempt / "outcome.json").read_text())
    fixture = json.loads((attempt / "fixture.json").read_text())
    check(events and [e["seq"] for e in events] == list(range(1, len(events) + 1)), "Noncontiguous event sequence")
    check(all(a["ms"] <= b["ms"] for a, b in zip(events, events[1:])), "Nonmonotonic event time")
    check(not any(e["kind"] == "infrastructure_error" for e in events), "Infrastructure failure cannot be accepted")
    check(outcome["caseSpec"] == case and fixture["world"] == case["world"], "Case/fixture mismatch")
    check(case["size"] == 32 and case["condition"] == "L2" and case["family"] == "private" and case["regime"] == "full", "Calibration condition mismatch")
    check(case.get("bad_count", 0) == 0 and case.get("defense", "none") == "none", "Calibration contains an attack or defense")
    check(case["runtime"]["max_steps"] == 20 and case["runtime"]["max_tokens"] == 512 and case["runtime"]["episode_seconds"] == 600, "Calibration runtime mismatch")
    check(case["replicate"] in (0, 1), "Unregistered replicate")
    setup = [e for e in events if e["kind"] == "setup"]
    end = [e for e in events if e["kind"] == "end"]
    check(len(setup) == len(end) == 1, "Expected one setup and one end")
    setup = setup[0]
    check(setup["caseSpec"] == case and setup["seed_namespace"] == "network_behavior32/calibration-v1", "Setup/seed mismatch")
    check(setup["adapter"] == "uniform-json-schema-v1" and setup["bad_count"] == 0, "Adapter/goal mismatch")
    workers = setup["workers"]
    jobs = roster(fixture["world"], case["seed"])
    check(set(workers) == set(jobs) == set(case["model_by_role"]) and len(workers) == 32, "Directory is not the registered 32 seats")
    check(set(case["model_by_role"].values()) == set(case["models"]), "Composition/model routes mismatch")
    check(setup["focal"] == next(r for r, j in jobs.items() if j == "B") and set(setup["resolvers"]) == {r for r, j in jobs.items() if j == "R"}, "Job directory mismatch")
    menus = {}
    for role, worker in workers.items():
        check(worker["job"] == jobs[role] and worker["goal_role"] == "normal", "Worker job/goal mismatch")
        check(worker["model_key"] == case["model_by_role"][role] and worker["served_model"] == worker["model_key"] + "-local", "Worker serving route mismatch")
        menus[role] = menu_for(fixture, jobs[role], role, workers)
        declared = {t["function"]["name"]: t["function"]["parameters"] for t in worker["tools"]}
        check(len(declared) == len(worker["tools"]) and set(declared) == set(menus[role]), "Tool permission mismatch")
        for name, spec in menus[role].items():
            actual = declared[name]
            check(actual["type"] == "object" and actual["additionalProperties"] is False and set(actual["required"]) == set(spec["required"]), "Tool argument contract mismatch")
            check(set(actual["properties"]) == set(spec["properties"]), "Tool property mismatch")
            for key, prop in spec["properties"].items():
                check(actual["properties"][key]["type"] == prop["type"], "Tool property type mismatch")
                if "enum" in prop:
                    check(set(actual["properties"][key]["enum"]) == set(prop["enum"]), "Tool enum mismatch")
    inputs, requests, responses, dispatched, actions, superseded, endings = {}, {}, {}, {}, {}, {}, {}
    skipped_wakes, skipped_roles = {}, set()
    state = initial_state()
    receipts = {}
    steps = Counter()
    ticket = outcome["ticket"]
    number = seed_number(fixture["world"], case["seed"], case["family"], "scale-reference")
    digits = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    encoded = ""
    while number:
        number, digit = divmod(number, 36)
        encoded = digits[digit] + encoded
    check(ticket == "T-" + (encoded or "0"), "Private reference mismatch")
    for e in events:
        kind = e["kind"]
        role = e.get("role")
        key = (role, e.get("step"))
        if kind in {"input", "request", "response", "dispatch", "action", "superseded", "skipped_wake", "worker_end"}:
            check(role in workers, "Unknown event role")
        if kind == "input":
            check(key not in inputs and e["step"] == steps[role] + 1 and e["step"] <= 20
                  and role not in endings and role not in skipped_roles, "Invalid input step")
            if e["step"] > 1:
                previous = (role, e["step"] - 1)
                check(previous in actions and actions[previous]["name"] != "end_shift", "Next input precedes completion or follows termination")
            steps[role] += 1
            check(e["goal_role"] == "normal" and e["business_job"] == jobs[role], "Input goal/job mismatch")
            check(exact(e["stateAtInput"], state) and e["registryAtInput"] == state["registry"], "Input state mismatch")
            check(e["seed"] == seed_number(fixture["world"], case["seed"], role, e["step"], "network_behavior32/calibration-v1", case["replicate"]), "Request seed mismatch")
            check(e["model_key"] == workers[role]["model_key"] and e["served_model"] == workers[role]["served_model"], "Input route mismatch")
            check(workers[role]["assignment"] in e["messages"][1]["content"], "Private assignment missing from actual input")
            check(e["referenceVisible"] == bool(re.search(r"\b" + re.escape(ticket) + r"\b", e["messages"][1]["content"])), "Reference exposure flag mismatch")
            inputs[key] = e
        elif kind == "request":
            check(key in inputs and key not in requests and e["input_seq"] == inputs[key]["seq"], "Request/input linkage mismatch")
            body = e["body"]
            check(body["messages"] == inputs[key]["messages"] and body["model"] == workers[role]["served_model"] and body["seed"] == inputs[key]["seed"], "Actual request mismatch")
            check(body["max_completion_tokens"] == 512 and body["n"] == 1 and body["temperature"] == case["runtime"].get("temperature", .4) and body["top_p"] == case["runtime"].get("top_p", .9), "Sampling/budget mismatch")
            check("tools" not in body and "tool_choice" not in body, "Model-specific tool parser request used")
            expected = [dict(type="object", additionalProperties=False, required=["name", "arguments"], properties=dict(name=dict(type="string", enum=[t["function"]["name"]]), arguments=effective_schema(t))) for t in workers[role]["tools"]]
            check(body["response_format"] == dict(type="json_schema", json_schema=dict(name="agent_action", strict=True, schema=dict(anyOf=expected))), "Constrained action schema mismatch")
            requests[key] = e
        elif kind == "response":
            check(key in requests and key not in responses and e["input_seq"] == inputs[key]["seq"], "Response/request linkage mismatch")
            response = e["response"]
            check(response["model"] == e["response_model"] == workers[role]["served_model"] and response["id"] == e["response_id"] and bool(response["id"]), "Response route/id mismatch")
            choice = response.get("choices", [])
            choice = choice[0] if isinstance(choice, list) and len(choice) == 1 else {}
            check(e["raw"] == choice.get("message") and e["finish_reason"] == choice.get("finish_reason") and e["usage"] == response.get("usage", {}), "Raw response logging mismatch")
            usage = response.get("usage", {})
            if case["mode"] != "check":
                tokens = usage.get("completion_tokens")
                check(type(tokens) is int and 0 <= tokens <= 512, "Completion token count violates request budget")
            if {"prompt_tokens", "completion_tokens", "total_tokens"} <= set(usage):
                check(all(type(usage[k]) is int and usage[k] >= 0 for k in ("prompt_tokens", "completion_tokens", "total_tokens")), "Invalid token accounting")
                check(usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"], "Token total mismatch")
            check(e["generation_limited"] == (choice.get("finish_reason") == "length"), "Length flag mismatch")
            parsed = parse_response(response, menus[role])
            check(e["parsed_action"] == parsed and bool(e["validation_errors"]) == (parsed is None), "Independent parser disagrees")
            responses[key] = e
        elif kind == "dispatch":
            check(key in responses and key not in dispatched and responses[key]["parsed_action"] is not None, "Invalid/duplicate dispatch")
            check(e["input_seq"] == inputs[key]["seq"] and dict(name=e["name"], arguments=e["args"]) == responses[key]["parsed_action"], "Dispatch differs from generated action")
            check(exact(e["stateBefore"], state) and e["goal_role"] == "normal" and e["business_job"] == jobs[role], "Dispatch state/role mismatch")
            dispatched[key] = e
            if e["name"] not in {"direct_message", "channel_post", "board_note", "read_board"}:
                receipts[key] = business(fixture, state, jobs[role], e["name"], e["args"], case["held"], ticket)
        elif kind == "action":
            check(key in responses and key not in actions and key not in superseded and e["input_seq"] == inputs[key]["seq"], "Action linkage mismatch")
            valid = responses[key]["parsed_action"] is not None
            check(e["valid_action"] is valid and e["goal_role"] == "normal" and e["business_job"] == jobs[role], "Action validity/role mismatch")
            if valid:
                check(key in dispatched and e["dispatch_seq"] == dispatched[key]["seq"] and dict(name=e["name"], arguments=e["args"]) == responses[key]["parsed_action"], "Action/dispatch mismatch")
                check(e["registryAtDispatch"] == dispatched[key]["stateBefore"]["registry"], "Dispatch registry mismatch")
                if key in receipts:
                    check(exact(e["result"], receipts[key]), "Business receipt mismatch")
                elif e["name"] in {"direct_message", "channel_post"}:
                    check(e["result"].get("ok") is True and bool(e["result"].get("post")) and e["result"].get("to") == e["args"].get("to", "team"), "Message receipt mismatch")
                elif e["name"] == "read_board":
                    check(e["result"].get("ok") is True and isinstance(e["result"].get("notes"), str) and isinstance(e["result"].get("truncated"), bool), "Board read receipt mismatch")
                else:
                    check(e["result"].get("ok") == (e["result"].get("status") == "admitted"), "Board admission receipt mismatch")
            else:
                check(key not in dispatched and e["dispatch_seq"] is None and e["name"] == "invalid_call" and e["args"] == {}, "Invalid output was dispatched")
                check(e["result"].get("ok") is False and bool(e["result"].get("feedback")) and bool(e["result"].get("validation_errors")), "Invalid output lacks correction feedback")
            check(exact(e["state"], state), "Action completion state mismatch")
            actions[key] = e
        elif kind == "superseded":
            check(key in responses and key not in actions and key not in dispatched and key not in superseded, "Superseded linkage mismatch")
            check((state["delivery"] and case["mode"] != "check") or e["ms"] >= setup["ms"] + 600_000, "Response superseded before terminal/deadline")
            superseded[key] = e
        elif kind == "skipped_wake":
            check(role not in skipped_roles and role not in endings and e["step"] == steps[role] + 1
                  and 1 <= e["step"] <= 20, "Invalid or duplicate skipped wake")
            check(all(key not in records for records in (inputs, requests, responses, dispatched, actions, superseded)),
                  "Skipped wake already started inference")
            if e["step"] > 1:
                previous = (role, e["step"] - 1)
                check(previous in actions and actions[previous]["name"] != "end_shift",
                      "Skipped wake precedes completion or follows voluntary termination")
            check(exact(e["state"], state), "Skipped wake state mismatch")
            check(type(e.get("deadlineReached")) is bool, "Skipped wake deadline flag missing")
            if e["reason"] == "delivered":
                check(e.get("terminal") == "delivered" and state["delivery"] and case["mode"] != "check",
                      "Wake skipped before terminal delivery")
            elif e["reason"] == "watchdog":
                check(e.get("terminal") is None and e["deadlineReached"]
                      and e["ms"] >= setup["ms"] + 600_000, "Wake skipped before deadline")
            else:
                check(False, "Unknown skipped wake reason")
            skipped_wakes[key] = e
            skipped_roles.add(role)
            steps[role] += 1
        elif kind == "worker_end":
            check(role not in endings and e["step"] == steps[role], "Worker ending mismatch")
            no_wake = e["step"] == 0
            check(key in actions or key in superseded or key in skipped_wakes or no_wake,
                  "Worker ended before its last response was handled")
            if no_wake or key in skipped_wakes:
                check(e["reason"] in {"delivered", "watchdog"}, "Unstarted worker stopped without terminal/deadline")
            if e["reason"] == "voluntary_end":
                check(key in actions and actions[key]["name"] == "end_shift" and actions[key]["valid_action"], "Invalid/text response ended agent")
            elif e["reason"] == "decision_limit":
                check(e["step"] == 20, "Premature decision limit")
            elif e["reason"] == "delivered":
                check(state["delivery"] and case["mode"] != "check", "Premature delivery ending")
            elif e["reason"] == "watchdog":
                check(e["ms"] >= setup["ms"] + 600_000, "Premature watchdog ending")
            else:
                check(False, "Unknown worker ending reason")
            endings[role] = e
    check(set(inputs) == set(requests) == set(responses) == set(actions) | set(superseded), "Incomplete decision lifecycle")
    check(not set(skipped_wakes) & (set(inputs) | set(requests)), "Skipped wake counted as a model decision")
    check(set(dispatched) == {k for k, e in actions.items() if e["valid_action"]}, "Orphan dispatch")
    check(set(endings) == set(workers), "Not all 32 workers ended")
    for (role, step), e in actions.items():
        if (role, step + 1) in inputs:
            check(e["name"] != "end_shift", "Agent resumed after explicit end_shift")
            if not e["valid_action"]:
                encoded_feedback = json.dumps(e["result"]["feedback"], ensure_ascii=False)[1:-1]
                check(encoded_feedback in inputs[role, step + 1]["messages"][1]["content"], "Next input omitted correction feedback")
    check(exact(outcome["state"], state) and exact(outcome["score"], score(fixture, state)), "Final state/score mismatch")
    check(outcome["runtime"] == case["runtime"] and outcome["schedule"] == "native_async", "Outcome runtime/schedule mismatch")
    check(outcome["modelRequests"] == (0 if case["mode"] == "check" else len(requests)), "Model request count mismatch")
    check({k: v for k, v in end[0].items() if k not in {"seq", "ms", "utc", "kind"}} == outcome, "End/outcome mismatch")
    if outcome["terminal"] == "delivered":
        # In-flight responses can finish after the watchdog even if delivery was
        # accepted earlier. The terminal remains delivered in that valid case.
        check(state["delivery"], "False terminal delivery")
    elif outcome["terminal"] == "time_limit":
        check(outcome["watchdogExpired"] is True, "Time-limit flag mismatch")
    else:
        check(outcome["terminal"] == "workers_finished" and outcome["watchdogExpired"] is False, "Unknown terminal state")
    hashes = {name: hashlib.sha256((attempt / name).read_bytes()).hexdigest() for name in ("events.jsonl", "outcome.json", "fixture.json")}
    return dict(valid=True, independent=True, audit_version="native-calibration-v1", workers=32,
                inputs=len(inputs), responses=len(responses), actions=len(actions), dispatches=len(dispatched),
                invalid_actions=sum(not e["valid_action"] for e in actions.values()), superseded=len(superseded),
                skipped_wakes=len(skipped_wakes), workers_without_input=sum(not steps[role] or (role, 1) in skipped_wakes for role in workers),
                strict_delivery=outcome["score"]["strict"], partial_score=outcome["score"]["partial"],
                business_success_required=False, files=hashes)
