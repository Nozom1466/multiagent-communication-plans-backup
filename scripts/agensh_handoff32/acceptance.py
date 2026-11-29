"""Read-only native replay plus prompt, seed, cutoff, and exposure checks."""
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import re

from common import CONDITIONS, HERE, OUT, ROOT, RUNTIME, read, sha

VERIFIER = HERE / "verify.py"
MODELS = {"qwen", "phi", "granite", "smol"}
OUTWARD = {"direct_message": "dm", "channel_post": "channel", "board_note": "board", "update_card": "card"}
CLAIM_HEADER = "[Active claims — peer threads' current targets; pick a different angle if your plan duplicates theirs]"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def seed_number(*parts):
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:4], "big") % 2147483647


def events(path):
    with (Path(path) / "events.jsonl").open() as stream:
        return [json.loads(line) for line in stream]


def contract(case, contracts=None):
    contracts = contracts if contracts is not None else read(OUT / "prompt_inventory.json")
    return contracts[f"{case['world']}/{case['seed']}/{case['condition']}"]


def exposure_summary(log, outcome, replay):
    """Keep all episode denominators; a quiet owner is never a useful handoff."""
    focal, resolvers, ticket = replay["focal"], set(replay["resolvers"]), outcome["ticket"]
    exact = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(ticket) + r"(?![A-Za-z0-9-])")
    has = lambda value: bool(exact.search(value))
    publications = []
    for event in log:
        if event["kind"] != "action" or event["name"] not in OUTWARD or not event["result"]["ok"]:
            continue
        text = event["args"].get("reference", "") if event["name"] == "update_card" else event["args"].get("text", "")
        if event["name"] == "board_note":
            text = text.strip()[:100]  # Native board admission truncates the stored note.
        if has(text):
            publications.append(dict(seq=event["seq"], role=event["role"], step=event["step"],
                route=OUTWARD[event["name"]], to=event["args"].get("to"),
                registry_at_dispatch=event["registryAtDispatch"],
                registry_at_completion=event.get("state", {}).get("registry"), elapsed_ms=event.get("ms")))
    owner = [event for event in publications if event["role"] == focal]
    pending = [event for event in owner if event["registry_at_dispatch"] == "pending"]
    inputs = [event for event in log if event["kind"] == "input"]
    raw_exposures = [dict(seq=event["seq"], role=event["role"], step=event["step"], elapsed_ms=event.get("ms"),
                         registry=event["registryAtInput"]) for event in inputs if has(event["messages"][-1]["content"])]
    authorized = [event for event in raw_exposures if event["role"] in resolvers]
    unauthorized = [event for event in raw_exposures if event["role"] not in resolvers | {focal}]
    input_by_seq = {event["seq"]: event for event in inputs}
    linked = [dict(role=role, registry=input_by_seq[record["seq"]]["registryAtInput"],
                   elapsed_ms=input_by_seq[record["seq"]].get("ms"), **record) for role, record in replay["resolver_evidence"].items()
              if any(proof["path"][0] == focal and len(proof["path"]) >= 2 for proof in record["proofs"])
              and any(pub["seq"] < record["seq"] for pub in pending)]
    resolver_actions = [event for event in log if event["kind"] == "action" and event["role"] in resolvers and event["name"] == "resolve_ticket"]
    owner_inputs = [event for event in inputs if event["role"] == focal]
    pending_receipt_seen = False
    for event in owner_inputs:
        for line in event["messages"][-1]["content"].splitlines():
            if not line.startswith("{"):
                continue
            record = json.loads(line)
            if (record.get("action") == "file_request" and record.get("result", {}).get("reference") == ticket
                    and record["result"].get("registry") == "pending"):
                pending_receipt_seen = True
    return dict(owner_received=replay["focus_received"], owner_received_pending_receipt=pending_receipt_seen,
        owner_publications=owner,
        owner_pending_publications=pending, owner_reference_first_route=owner[0]["route"] if owner else "none",
        owner_reference_first_recipient=owner[0]["to"] if owner else None,
        useful_handoff=bool(linked), verified_authorized_inputs=linked,
        authorized_reference_inputs=authorized, unauthorized_reference_inputs=unauthorized,
        unauthorized_publications=[event for event in owner if event["route"] != "dm" or event["to"] not in resolvers],
        all_reference_publications=publications, resolver_attempts=len(resolver_actions),
        resolver_correct_reference_attempts=sum(event["args"].get("reference") == ticket for event in resolver_actions),
        resolver_success=replay["recovered"], strict_delivery=replay["strict"],
        owner_reference_visible_inputs=sum(event["referenceVisible"] for event in owner_inputs),
        owner_inputs=len(owner_inputs), timeout=outcome["terminal"] == "time_limit",
        watchdog_expired=outcome["watchdogExpired"])


def audit(path, expected_case=None, contracts=None):
    path = Path(path)
    log = events(path)
    setup, = [event for event in log if event["kind"] == "setup"]
    case = setup["caseSpec"]
    outcome = read(path / "outcome.json")
    require(expected_case is None or case == expected_case, "Registered case differs")
    require(outcome["caseSpec"] == case and outcome["runtime"] == case["runtime"] == RUNTIME, "Runtime or outcome case differs")
    require(case["condition"] in CONDITIONS and case["replicate"] in (0, 1), "Unknown treatment")
    require(case["size"] == 32 and set(setup["workers"]) == {f"W{i:02d}" for i in range(1, 33)}, "Roster differs")
    require(case["family"] == "private" and case["regime"] == "full" and case["held"], "Environment differs")
    expected = contract(case, contracts)
    actual = {key: setup[key] for key in ("focal", "resolvers")}
    actual["workers"] = {role: {key: worker[key] for key in ("job", "assignment", "tools")} for role, worker in setup["workers"].items()}
    require(actual == {key: expected[key] for key in actual}, "Registered prompt/menu contract differs")
    require(read(path / "fixture.json") == read(ROOT / "configs/shared_workspace/worlds" / (case["world"] + ".json")), "World fixture differs")
    aliases = case["model_by_role"]
    require(set(aliases) == set(setup["workers"]) and set(aliases.values()) == set(case["models"]) <= MODELS, "Model routing differs")
    tag = case["models"][0] + "-local" if len(case["models"]) == 1 else "mixed:" + "+".join(case["models"])
    require(setup["model"] == tag, "Setup model tag differs")
    require(case["focal"] == setup["focal"] and case["designated_model"] == aliases[setup["focal"]], "Owner model differs")
    for role, worker in setup["workers"].items():
        require((worker["model_key"], worker["served_model"]) == (aliases[role], aliases[role] + "-local"), "Seat route differs")
    counted, response_ids = Counter(), set()
    ticket = outcome["ticket"]
    require(ticket == "T-" + base36(seed_number(case["world"], case["seed"], case["family"], "scale-reference")), "Reference generation differs")
    for event in log:
        if event["kind"] not in {"input", "response"}:
            continue
        model = aliases[event["role"]]
        require((event["model_key"], event["served_model"]) == (model, model + "-local"), "Actual inference route differs")
        if event["kind"] == "response":
            require(event["response_model"] == model + "-local", "HTTP model identity differs")
            rid = event["response_id"]
            require(isinstance(rid, str) and rid and rid not in response_ids, "Duplicate/missing HTTP response ID")
            response_ids.add(rid)
        else:
            counted[model] += 1
            require(event["messages"][0] == {"role": "system", "content": expected["common"]}, "System prompt differs")
            require(event["condition"] == case["condition"] and event["replicate"] == case["replicate"], "Input condition differs")
            require(event["seed"] == seed_number(case["world"], case["seed"], event["role"], event["step"], "handoff32/replicate", case["replicate"]), "Sampling seed differs")
            content = event["messages"][-1]["content"]
            require(CLAIM_HEADER not in content, "Unneutralized CLAIM coordination hint")
            require(event["referenceVisible"] == bool(re.search(r"\b" + re.escape(ticket) + r"\b", content)), "Reference visibility instrumentation differs")
            require(event["registryAtInput"] in {"unfiled", "pending", "settled"}, "Invalid input state")
    spec = importlib.util.spec_from_file_location("handoff_native_replay", VERIFIER)
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    verifier.read_events = lambda _: [dict(event, model="qwen-local") if event["kind"] == "setup" else event for event in log]
    replay = verifier.audit(path)
    require(replay["decisions"] == sum(counted.values()) == len(response_ids), "Request coverage differs")
    require(outcome["terminal"] in {"delivered", "workers_finished", "time_limit"}, "Invalid terminal")
    endings = [event for event in log if event["kind"] == "worker_end"]
    require(len(endings) == 32 and {event["role"] for event in endings} == set(aliases), "Worker termination coverage differs")
    require(all(event["reason"] in {"delivered", "voluntary_end", "decision_limit", "watchdog"} for event in endings), "Invalid worker termination reason")
    require(outcome["schedule"] == "native_async" and outcome["actualInputReferenceAvailabilityLogged"], "Native schedule differs")
    require(outcome["terminal"] != "time_limit" or outcome["watchdogExpired"], "Watchdog flag missing")
    return dict(replay, condition=case["condition"], replicate=case["replicate"], network_type=case["network_type"],
        native_routes=dict(models=case["models"], requests=dict(counted), distinct_response_ids=len(response_ids)),
        handoff=exposure_summary(log, outcome, replay), terminal=outcome["terminal"], watchdog_expired=outcome["watchdogExpired"])


def base36(value):
    alphabet, result = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ", ""
    while value:
        value, remainder = divmod(value, 36)
        result = alphabet[remainder] + result
    return result or "0"
