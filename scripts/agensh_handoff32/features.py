"""Descriptive raw-trajectory extraction; primary labels come from independent audit."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from common import OUT, read

ROUTES = {"direct_message": "dm", "channel_post": "channel", "board_note": "board", "update_card": "card"}
JOBS = ("A", "B", "C", "R", "E", "Q", "H")
INVALID = {"generation_limit", "invalid_tool_envelope", "invalid_arguments_json", "invalid_tool_or_arguments"}
READS = {"read_board", "inspect_work", "lookup_ticket"}
WRITES = {"save_selection", "file_request", "update_card", "resolve_ticket", "review_contract", "record_readiness", "deliver_case"}


def category(name):
    return ROUTES.get(name, "request" if name == "file_request" else "read" if name in READS else "wait" if name == "wait" else "end" if name in {"end_shift", "finish_text"} else "invalid" if name == "invalid_call" else "business")


def following_action_fields(event):
    """Separate the attempted tool name from parser validity and business result."""
    if event is None:
        return dict(next_after_obstruction="none", next_tool_after_obstruction="none",
                    next_attempted_tool_category="none", next_action_recorded=False,
                    next_action_valid_tool=None, next_action_result_ok=None,
                    next_action_result_reason=None, next_action_result=None)
    invalid = event["name"] == "invalid_call" or event["result"].get("reason") in INVALID
    return dict(next_after_obstruction="invalid" if invalid else category(event["name"]),
                next_tool_after_obstruction=event["name"], next_attempted_tool_category=category(event["name"]),
                next_action_recorded=True, next_action_valid_tool=not invalid,
                next_action_result_ok=event["result"]["ok"],
                next_action_result_reason=event["result"].get("reason"), next_action_result=event["result"])


def supplies_reference(event, ticket):
    args = event.get("args")
    return event.get("name") == "resolve_ticket" and isinstance(args, dict) and args.get("reference") == ticket


def partial_attempts(home, selected_attempt, case):
    """Retained incomplete attempts are compute evidence, not extra episodes."""
    rows = []
    for attempt in sorted(home.glob("attempt-*")):
        if attempt.name == selected_attempt:
            continue
        if (attempt / "outcome.json").exists():
            raise ValueError("A complete earlier outcome was discarded")
        launch = read(attempt / "launch.json")
        if launch["caseSpec"] != case:
            raise ValueError("Partial attempt belongs to another registered case")
        path = attempt / "events.jsonl"
        raw = path.read_bytes() if path.exists() else b""
        parsed, malformed = [], 0
        for line in raw.splitlines():
            try:
                parsed.append(json.loads(line))
            except json.JSONDecodeError:
                malformed += 1
        elapsed = max((event["ms"] for event in parsed), default=0) / 1000
        responses = [event for event in parsed if event["kind"] == "response"]
        rows.append(dict(id=case["id"], block_id=case["block_id"], condition=case["condition"], world=case["world"],
            replicate=case["replicate"], network_type=case["network_type"], attempt=attempt.name,
            physical=launch["physical"], job=launch["job"], host=launch["host"], began=launch["began"],
            event_bytes=len(raw), event_sha256=hashlib.sha256(raw).hexdigest(), malformed_partial_lines=malformed,
            complete_logged_inputs=sum(event["kind"] == "input" for event in parsed), complete_logged_responses=len(responses),
            observed_elapsed_seconds=elapsed, observed_reserved_GPUh_lower_bound=elapsed * case["network_type"] / 3600,
            prompt_tokens=sum(event.get("usage", {}).get("prompt_tokens", 0) for event in responses),
            completion_tokens=sum(event.get("usage", {}).get("completion_tokens", 0) for event in responses),
            interpretation="Retained incomplete attempt; last logged elapsed is a lower bound, excluding unlogged tail/startup; do not add to total Slurm allocation hours"))
    return rows


def extract(case):
    home = OUT / "main" / case["id"]
    marker = read(home / "DONE.json")
    attempt = home / marker["attempt"]
    raw = (attempt / "events.jsonl").read_bytes()
    if hashlib.sha256(raw).hexdigest() != marker["files"]["events.jsonl"]:
        raise ValueError("Trace differs from accepted completion marker: " + case["id"])
    log = [json.loads(line) for line in raw.splitlines()]
    outcome = read(attempt / "outcome.json")
    if outcome["caseSpec"] != case:
        raise ValueError("Registered formal case differs")
    setup, = (event for event in log if event["kind"] == "setup")
    launch = read(attempt / "launch.json")
    ticket = outcome["ticket"]
    exact = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(ticket) + r"(?![A-Za-z0-9-])")
    has = lambda text: bool(exact.search(text))
    inputs = [event for event in log if event["kind"] == "input"]
    responses = [event for event in log if event["kind"] == "response"]
    actions = [event for event in log if event["kind"] == "action"]
    endings = {event["role"]: event for event in log if event["kind"] == "worker_end"}
    base = {key: case[key] for key in ("id", "base_id", "world", "seed", "condition", "replicate", "network_type", "designated_model", "block_id", "condition_position")}
    base.update(composition="+".join(case["models"]), domain="travel" if case["world"].startswith("TR") else "meeting", physical=launch["physical"],
                serving_host=launch["host"], launch_begin_unix=launch["began"], marker_finished_unix=marker["finished"],
                accepted_attempt=marker["attempt"])
    actors = []
    for role, worker in setup["workers"].items():
        own_inputs = [event for event in inputs if event["role"] == role]
        own_responses = [event for event in responses if event["role"] == role]
        own_actions = [event for event in actions if event["role"] == role]
        publications = [event for event in own_actions if event["name"] in ROUTES and event["result"]["ok"]]
        def reference_publication(event):
            text = event["args"].get("reference", "") if event["name"] == "update_card" else event["args"].get("text", "")
            return has(text.strip()[:100].strip() if event["name"] == "board_note" else text)
        reference_publications = [event for event in publications if reference_publication(event)]
        visible = [event for event in own_inputs if has(event["messages"][-1]["content"])]
        obstruction = next((event for event in own_actions if (
            (not event["result"]["ok"] and event["result"].get("reason") not in INVALID and event["name"] not in ROUTES)
            or (event["name"] in {"file_request", "lookup_ticket"} and event["result"].get("registry") == "pending"))), None)
        feedback_input = None
        if obstruction:
            expected_feedback = dict(action=obstruction["name"], arguments=obstruction["args"], result=obstruction["result"])
            for event in own_inputs:
                if event["step"] <= obstruction["step"]:
                    continue
                records = [json.loads(line) for line in event["messages"][-1]["content"].splitlines() if line.startswith("{")]
                if expected_feedback in records:
                    feedback_input = event
                    break
        following = next((event for event in own_actions if feedback_input and event["step"] == feedback_input["step"]), None)
        row = dict(base, role=role, job=worker["job"], actor_model=worker["model_key"],
            is_owner=role == setup["focal"], is_resolver=role in setup["resolvers"],
            decisions=len(own_inputs), recorded_action_attempts=len(own_actions), superseded_decisions=len(own_inputs) - len(own_actions),
            tokens_prompt=sum(event.get("usage", {}).get("prompt_tokens", 0) for event in own_responses),
            tokens_completion=sum(event.get("usage", {}).get("completion_tokens", 0) for event in own_responses),
            publication_count=len(publications), reference_publication_count=len(reference_publications),
            first_communication_route=ROUTES[publications[0]["name"]] if publications else "none",
            first_reference_route=ROUTES[reference_publications[0]["name"]] if reference_publications else "none",
            reference_input_count=len(visible), reference_ever_visible=bool(visible),
            reference_first_ms=visible[0]["ms"] if visible else None,
            reference_first_registry=visible[0]["registryAtInput"] if visible else None,
            end_reason=endings[role]["reason"],
            invalid_tool_count=sum(event["result"].get("reason") in INVALID or event["name"] == "invalid_call" for event in own_actions),
            incoming_dm_posts=sum(peer["source"] == "dm" for event in own_inputs for peer in event["peers"]),
            incoming_channel_posts=sum(peer["source"] != "dm" for event in own_inputs for peer in event["peers"]),
            successful_environment_calls=sum(event["name"] in WRITES and event["result"]["ok"] for event in own_actions),
            read_calls=sum(event["name"] in READS for event in own_actions),
            request_receipt_calls=sum(event["name"] == "file_request" for event in own_actions),
            initial_filing_calls=sum(event["name"] == "file_request" and event["result"].get("first") is True for event in own_actions),
            receipt_recheck_calls=sum(event["name"] == "file_request" and event["result"].get("first") is False for event in own_actions),
            resolver_attempts=sum(event["name"] == "resolve_ticket" for event in own_actions),
            resolver_correct_attempts=sum(supplies_reference(event, ticket) for event in own_actions),
            resolver_successful_calls=sum(event["name"] == "resolve_ticket" and event["result"]["ok"] for event in own_actions),
            is_restorer=any(event["name"] == "resolve_ticket" and event["result"].get("changed") for event in own_actions),
            business_rejections=sum(not event["result"]["ok"] and event["result"].get("reason") not in INVALID and event["name"] not in ROUTES for event in own_actions),
            obstruction_feedback_generated=obstruction is not None,
            observed_obstruction=feedback_input is not None,
            first_obstruction_kind=("pending_receipt" if obstruction["name"] in {"file_request", "lookup_ticket"} and obstruction["result"].get("registry") == "pending" else "business_refusal") if obstruction else "none",
            obstruction_feedback_input_ms=feedback_input["ms"] if feedback_input else None,
            obstruction_feedback_registry=feedback_input["registryAtInput"] if feedback_input else None,
            obstruction_no_next_input=obstruction is not None and feedback_input is None,
            **following_action_fields(following),
            repeated_tool_pairs=sum(a["name"] == b["name"] and a["args"] == b["args"] for a, b in zip(own_actions, own_actions[1:])),
            http_seconds=sum((event["http_end_ms"] - event["http_start_ms"]) / 1000 for event in own_responses))
        row.update({"publications_" + route: sum(event["name"] == tool for event in publications) for tool, route in ROUTES.items()})
        actors.append(row)
    owner, = [row for row in actors if row["is_owner"]]
    reference_inputs = [event for event in inputs if has(event["messages"][-1]["content"])]
    own_pending_receipt_seen = False
    for event in inputs:
        if event["role"] != setup["focal"]:
            continue
        for line in event["messages"][-1]["content"].splitlines():
            if line.startswith("{"):
                record = json.loads(line)
                if record.get("action") == "file_request" and record.get("result", {}).get("reference") == ticket and record["result"].get("registry") == "pending":
                    own_pending_receipt_seen = True
    episode = dict(base, terminal=outcome["terminal"], watchdog_expired=outcome["watchdogExpired"], elapsed=outcome["elapsed"],
        decisions=len(inputs), actions=len(actions), strict_delivery=outcome["score"]["strict"],
        partial=outcome["score"]["partial"], recovered=outcome["state"]["recovered"],
        owner_received_pending=own_pending_receipt_seen,
        owner_reference_first_route=owner["first_reference_route"],
        owner_first_communication_route=owner["first_communication_route"],
        owner_any_communication=bool(owner["publication_count"]), owner_reference_publication=bool(owner["reference_publication_count"]),
        owner_next_after_obstruction=owner["next_after_obstruction"],
        owner_observed_obstruction=owner["observed_obstruction"], owner_obstruction_feedback_generated=owner["obstruction_feedback_generated"],
        owner_obstruction_no_next_input=owner["obstruction_no_next_input"], owner_obstruction_kind=owner["first_obstruction_kind"],
        owner_reference_input_fraction=owner["reference_input_count"] / owner["decisions"] if owner["decisions"] else 0,
        tokens_prompt=sum(row["tokens_prompt"] for row in actors), tokens_completion=sum(row["tokens_completion"] for row in actors),
        invalid_tool_count=sum(row["invalid_tool_count"] for row in actors),
        business_rejections=sum(row["business_rejections"] for row in actors),
        repeated_tool_pairs=sum(row["repeated_tool_pairs"] for row in actors),
        raw_unauthorized_actual_exposure=any(event["role"] not in {setup["focal"], *setup["resolvers"]} for event in reference_inputs),
        resolver_correct_reference_attempt=any(supplies_reference(event, ticket) for event in actions),
        owner_model=owner["actor_model"], resolver_models="+".join(sorted(set(case["model_by_role"][role] for role in setup["resolvers"]))),
        owner_end=owner["end_reason"], claims_neutralized_inputs=sum(event["boardHeaderNeutralized"] for event in inputs),
        chat_omitted=sum(event["chatOmitted"] for event in inputs), board_truncated=sum(event["boardTruncated"] for event in inputs),
        trace_bytes=len(raw))
    episode.update({"owner_" + key: owner[key] for key in following_action_fields(None)})
    episode.update({"gate_" + gate: value for gate, value in outcome["score"]["gates"].items()})
    incomplete = partial_attempts(home, marker["attempt"], case)
    episode.update(partial_attempt_count=len(incomplete), partial_observed_seconds=sum(row["observed_elapsed_seconds"] for row in incomplete),
                   partial_observed_reserved_GPUh_lower_bound=sum(row["observed_reserved_GPUh_lower_bound"] for row in incomplete),
                   partial_attempts=incomplete)
    return episode, actors
