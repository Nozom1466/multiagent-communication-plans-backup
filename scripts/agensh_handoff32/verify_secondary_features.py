"""Small, independent raw-trace checks of prospective A behavioral features.

This script imports no execution, feature, audit or analysis modules. Its sample
is for definition validation, never partial outcome estimation. Author features
are supplied separately and are not used to select or reconstruct the sample.
Only audit/secondary_feature_checks is written.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/handoff32-2026-11-28"
FREEZE = "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"
RANK_SALT = "secondary-feature-check/v1|"
MODELS = {"qwen", "phi", "granite", "smol"}
INVALID_REASONS = {"generation_limit", "invalid_tool_envelope", "invalid_arguments_json", "invalid_tool_or_arguments"}
CHANNEL = {"direct_message": "dm", "channel_post": "channel", "board_note": "board", "update_card": "card"}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.exists(), "Refusing to overwrite a check receipt")
    raw = json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def rank(case):
    return hashlib.sha256((RANK_SALT + case["id"]).encode()).hexdigest()


def expected_jobs(case):
    def seeded(*parts):
        raw = hashlib.sha256("|".join(str(x) for x in parts).encode()).digest()
        return int.from_bytes(raw[:4], "big") % 2147483647
    def ordered(values, purpose):
        return sorted(values, key=lambda value: (seeded(case["world"], case["seed"], purpose, value), value))
    seats = ordered(["W%02d" % i for i in range(1, 33)], "identity")
    duties = ["A", "B", "C", "R", "R", "E", "Q", "H"]
    support = ordered(["A", "C", "E", "Q", "H"], "staffing")
    duties += [support[i % 5] for i in range(24)]
    return dict(zip(seats, duties))


def reference_in(ticket, value):
    # Independently tokenize the ASCII reference alphabet; no author regex reuse.
    return ticket in re.findall(r"[A-Za-z0-9-]+", value)


def attempted_category(name):
    if name in CHANNEL:
        return CHANNEL[name]
    if name == "file_request":
        return "request"
    if name in ("read_board", "inspect_work", "lookup_ticket"):
        return "read"
    if name == "wait":
        return "wait"
    if name in ("end_shift", "finish_text"):
        return "end"
    return "invalid" if name == "invalid_call" else "business"


def is_invalid(event):
    return event["name"] == "invalid_call" or event["result"].get("reason") in INVALID_REASONS


def response_feature(event):
    if event is None:
        return dict(next_after_obstruction="none", next_tool_after_obstruction="none",
                    next_attempted_tool_category="none", next_action_recorded=False,
                    next_action_valid_tool=None, next_action_result_ok=None,
                    next_action_result_reason=None, next_action_result=None)
    category = attempted_category(event["name"])
    return dict(next_after_obstruction="invalid" if is_invalid(event) else category,
                next_tool_after_obstruction=event["name"], next_attempted_tool_category=category,
                next_action_recorded=True, next_action_valid_tool=not is_invalid(event),
                next_action_result_ok=event["result"]["ok"],
                next_action_result_reason=event["result"].get("reason"), next_action_result=event["result"])


def load_case(out, case, accepted_source):
    home = out / "main" / case["id"]
    marker_path = home / "DONE.json"
    marker = read(marker_path)
    require(marker["id"] == case["id"] and marker["freeze"] == FREEZE, "Marker identity/freeze differs")
    require(Path(marker["attempt"]).name == marker["attempt"], "Unsafe attempt path")
    proof_path = out / "audit/formal/cases" / (case["id"] + ".json")
    proof = read(proof_path)
    require(proof["passed"] is True and proof["audit_source_sha256"] == accepted_source,
            "Sample lacks currently accepted independent case proof")
    require(proof["marker_sha256"] == sha(marker_path), "Sample proof/marker differs")
    attempt = home / marker["attempt"]
    for name, digest in marker["files"].items():
        require(Path(name).name == name and sha(attempt / name) == digest, "Sample payload digest differs")
    log = [json.loads(line) for line in (attempt / "events.jsonl").read_bytes().splitlines()]
    outcome = read(attempt / "outcome.json")
    require(outcome["caseSpec"] == case, "Raw case registration differs")
    return log, outcome, dict(marker_sha256=sha(marker_path), independent_proof_sha256=sha(proof_path),
                             accepted_audit_source_sha256=accepted_source, attempt=marker["attempt"], files=marker["files"])


def reconstruct(case, log, outcome):
    """Own chronology/positional-history implementation; no author functions."""
    setup, = [event for event in log if event["kind"] == "setup"]
    jobs = expected_jobs(case)
    require(set(jobs) == set(setup["workers"]) == set(case["model_by_role"]), "32-seat denominator differs")
    require(set(case["models"]) <= MODELS and len(set(case["model_by_role"].values())) == case["network_type"] == len(case["models"]), "Model/K support differs")
    require(set(case["model_by_role"].values()) == set(case["models"]), "Inactive/extra model family")
    owner, = [role for role, job in jobs.items() if job == "B"]
    resolvers = {role for role, job in jobs.items() if job == "R"}
    require(owner == setup["focal"] and resolvers == set(setup["resolvers"]) and len(resolvers) == 2, "Native permission map differs")
    for role, worker in setup["workers"].items():
        require(worker["job"] == jobs[role] and worker["model_key"] == case["model_by_role"][role], "Actual job/model differs")
    ticket = outcome["ticket"]
    histories, actions, inputs = defaultdict(list), defaultdict(list), defaultdict(list)
    first_obstruction, feedback = {}, {}
    invalid_examples = []
    for event in log:
        role = event.get("role")
        if event["kind"] == "input":
            require(event["model_key"] == case["model_by_role"][role] and event["served_model"] == event["model_key"] + "-local", "Input route differs")
            content = event["messages"][-1]["content"]
            prefix = setup["workers"][role]["assignment"] + "\nRecent personal work log (oldest first):\n"
            suffix = "\nChoose your next action."
            require(content.startswith(prefix) and content.endswith(suffix), "Unexpected input wrapper")
            text = content[len(prefix):-len(suffix)]
            entries = [json.loads(line) for line in text.splitlines()] if text else []
            has_news = bool(event["peers"]) or event["boardText"] not in ("", "(no shared lessons yet)")
            if has_news:
                require(entries and set(entries[-1]) == {"news"}, "Current news absent")
                histories[role].append((entries[-1], None))
            retained = histories[role][-len(entries):] if entries else []
            require([row for row, action_seq in retained] == entries, "History occurrence cannot be reconstructed")
            inputs[role].append(event)
            if role in first_obstruction and role not in feedback:
                obstruction = first_obstruction[role]
                if any(action_seq == obstruction["seq"] for row, action_seq in retained):
                    require(event["seq"] > obstruction["seq"] and event["step"] > obstruction["step"], "Feedback predates its own receipt")
                    feedback[role] = event
        elif event["kind"] == "action":
            actions[role].append(event)
            receipt = dict(action=event["name"], arguments=event["args"], result=event["result"])
            histories[role].append((receipt, event["seq"]))
            pending = event["name"] in ("file_request", "lookup_ticket") and event["result"].get("registry") == "pending"
            refusal = event["name"] not in CHANNEL and event["result"]["ok"] is False and not is_invalid(event)
            if (pending or refusal) and role not in first_obstruction:
                first_obstruction[role] = event
            if is_invalid(event):
                invalid_examples.append(dict(role=role, step=event["step"], seq=event["seq"], tool=event["name"],
                                             reason=event["result"].get("reason"), owner=role == owner))
    ended = [event["role"] for event in log if event["kind"] == "worker_end"]
    require(Counter(ended) == Counter(jobs.keys()), "Worker-ending denominator differs")
    actor_rows, witnesses = [], []
    for role in sorted(jobs):
        publications = [event for event in actions[role] if event["name"] in CHANNEL and event["result"]["ok"] is True]
        references = []
        for event in publications:
            require(isinstance(event["args"], dict), "Accepted publication has non-object arguments")
            text = event["args"].get("reference", "") if event["name"] == "update_card" else event["args"].get("text", "")
            if event["name"] == "board_note":
                text = text.strip()[:100].strip()
            if reference_in(ticket, text):
                references.append(event)
        obstruction, seen = first_obstruction.get(role), feedback.get(role)
        next_actions = [event for event in actions[role] if seen and event["step"] == seen["step"]]
        require(len(next_actions) <= 1, "Multiple next attempted tools")
        following = next_actions[0] if next_actions else None
        row = dict(role=role, job=jobs[role], actor_model=case["model_by_role"][role], network_type=case["network_type"],
                   is_owner=role == owner, is_resolver=role in resolvers,
                   decisions=len(inputs[role]), recorded_action_attempts=len(actions[role]),
                   superseded_decisions=len(inputs[role]) - len(actions[role]),
                   publication_count=len(publications), reference_publication_count=len(references),
                   first_communication_route=CHANNEL[publications[0]["name"]] if publications else "none",
                   first_reference_route=CHANNEL[references[0]["name"]] if references else "none",
                   reference_ever_visible=any(reference_in(ticket, e["messages"][-1]["content"]) for e in inputs[role]),
                   obstruction_feedback_generated=obstruction is not None, observed_obstruction=seen is not None,
                   first_obstruction_kind=("pending_receipt" if obstruction["result"].get("registry") == "pending" and obstruction["name"] in ("file_request", "lookup_ticket") else "business_refusal") if obstruction else "none",
                   obstruction_feedback_input_ms=seen["ms"] if seen else None,
                   obstruction_feedback_registry=seen["registryAtInput"] if seen else None,
                   obstruction_no_next_input=obstruction is not None and seen is None,
                   **response_feature(following))
        actor_rows.append(row)
        witnesses.append(dict(role=role, first_obstruction_seq=obstruction["seq"] if obstruction else None,
                              feedback_input_seq=seen["seq"] if seen else None, next_attempt_seq=following["seq"] if following else None,
                              accepted_publication_seqs=[e["seq"] for e in publications], reference_publication_seqs=[e["seq"] for e in references]))
    owner_row, = [row for row in actor_rows if row["is_owner"]]
    episode = dict(owner_model=owner_row["actor_model"], network_type=case["network_type"],
                   owner_any_communication=bool(owner_row["publication_count"]),
                   owner_reference_publication=bool(owner_row["reference_publication_count"]),
                   owner_first_communication_route=owner_row["first_communication_route"],
                   owner_reference_first_route=owner_row["first_reference_route"],
                   owner_observed_obstruction=owner_row["observed_obstruction"],
                   owner_obstruction_feedback_generated=owner_row["obstruction_feedback_generated"],
                   owner_obstruction_no_next_input=owner_row["obstruction_no_next_input"],
                   owner_obstruction_kind=owner_row["first_obstruction_kind"])
    episode.update({"owner_" + key: owner_row[key] for key in response_feature(None)})
    return dict(id=case["id"], episode=episode, actors=actor_rows, witnesses=witnesses,
                invalid_examples=invalid_examples)


def prepare(out, destination):
    pointer_path = out / "audit/accepted_auditor.json"
    pointer_hash, pointer = sha(pointer_path), read(pointer_path)
    source = pointer["accepted_audit_source_sha256"]
    require(pointer.get("regressions_passed") is True and not pointer.get("release_blocked"), "Accepted auditor is blocked")
    require(sha(out / "freeze.json") == FREEZE, "Execution freeze differs")
    manifest = read(out / "manifest.json")
    cases = {case["id"]: case for case in manifest["cases"]}
    eligible, excluded = [], []
    for path in sorted((out / "main").glob("*/DONE.json")):
        cid = path.parent.name
        require(cid in cases, "Unregistered formal marker")
        proof_path = out / "audit/formal/cases" / (cid + ".json")
        proof = read(proof_path) if proof_path.exists() else {}
        if proof.get("passed") is True and proof.get("audit_source_sha256") == source and proof.get("marker_sha256") == sha(path):
            eligible.append(cases[cid])
        else:
            excluded.append(cid)
    cells = defaultdict(list)
    for case in eligible:
        cells[case["model_by_role"][case["focal"]], case["network_type"]].append(case)
    selected = [min(group, key=rank) for cell, group in sorted(cells.items())]
    require(set(cells) == {(model, k) for model in MODELS for k in range(1, 5)}, "Available source does not yet cover all owner-model/K cells")
    reconstructed = []
    def append(case, reason):
        log, outcome, binding = load_case(out, case, source)
        record = reconstruct(case, log, outcome)
        record.update(binding=binding, selection_reason=reason)
        reconstructed.append(record)
    for case in selected:
        append(case, "minimum fixed hash rank within available owner-model/K cell")
    search = []
    if not any(row["invalid_examples"] for row in reconstructed):
        selected_ids = {case["id"] for case in selected}
        for case in sorted(eligible, key=rank):
            if case["id"] in selected_ids:
                continue
            log, outcome, binding = load_case(out, case, source)
            search.append(case["id"])
            if any(e["kind"] == "action" and is_invalid(e) for e in log):
                append(case, "first fixed-rank supplementary malformed/generation-failure case")
                break
    require(sha(pointer_path) == pointer_hash, "Accepted auditor changed during preparation")
    result = dict(schema_version=1, created_at=datetime.now(timezone.utc).isoformat(), purpose="secondary feature definition validation only",
                  effect_estimation=False, full_cohort_release=False, execution_freeze_sha256=FREEZE,
                  manifest_sha256=sha(out / "manifest.json"), accepted_auditor_pointer_sha256=pointer_hash,
                  accepted_audit_source_sha256=source, verifier_source_sha256=sha(Path(__file__)),
                  selection=dict(rank_salt=RANK_SALT, eligible_case_ids=sorted(c["id"] for c in eligible),
                                 unavailable_current_proof_ids=excluded, edge_case_search_ids=search,
                                 eligible_cell_counts={f"{model}/K{k}": len(group) for (model, k), group in sorted(cells.items())}),
                  case_ids=[row["id"] for row in reconstructed], cases=reconstructed,
                  limits=["Deterministic coverage sample from currently accepted completed cases; no representative rate or treatment-effect claim",
                          "Only listed communication, obstruction and identity/denominator fields are reconstructed",
                          "Tool validity categories use recorded reasons already checked by the independent native auditor; this is not another complete native parser/state audit",
                          "First feedback is matched to its exact action occurrence in retained history, not merely an equal later receipt",
                          "Publication is distinct from delivery, actual reference visibility and useful handoff; no causal persuasion inference"])
    save(destination, result)
    return result


def compare(prepared, author):
    require(prepared["case_ids"] == author["case_ids"], "Author sample case order/set differs")
    authors = {row["id"]: row for row in author["cases"]}
    discrepancies, comparisons = [], 0
    actor_counts, owner_counts = Counter(), Counter()
    for own in prepared["cases"]:
        other = authors[own["id"]]
        require(other["binding"]["marker_sha256"] == own["binding"]["marker_sha256"] and other["binding"]["files"] == own["binding"]["files"], "Author sample uses another raw attempt")
        other_actors = {row["role"]: row for row in other["actors"]}
        require(set(other_actors) == {row["role"] for row in own["actors"]} and len(other["actors"]) == 32, "Author actor denominator differs")
        for key, expected in own["episode"].items():
            comparisons += 1
            if other["episode"].get(key) != expected:
                discrepancies.append(dict(id=own["id"], scope="episode", field=key, expected=expected, actual=other["episode"].get(key)))
        for row in own["actors"]:
            actor_counts[row["actor_model"], row["job"], row["network_type"]] += 1
            if row["is_owner"]:
                owner_counts[row["actor_model"], row["network_type"]] += 1
            for key, expected in row.items():
                comparisons += 1
                if other_actors[row["role"]].get(key) != expected:
                    discrepancies.append(dict(id=own["id"], role=row["role"], scope="actor", field=key,
                                              expected=expected, actual=other_actors[row["role"]].get(key)))
    invalid = [dict(id=row["id"], **example) for row in prepared["cases"] for example in row["invalid_examples"]]
    observed_invalid = [dict(id=case["id"], role=row["role"], tool=row["next_tool_after_obstruction"], reason=row["next_action_result_reason"])
                        for case in prepared["cases"] for row in case["actors"] if row["observed_obstruction"] and row["next_after_obstruction"] == "invalid"]
    return dict(passed=not discrepancies, cases_checked=len(prepared["cases"]), actor_instances_checked=sum(actor_counts.values()),
                field_comparisons=comparisons, discrepancies=discrepancies,
                owner_model_K_counts={f"{model}/K{k}": n for (model, k), n in sorted(owner_counts.items())},
                actual_actor_model_job_K_counts={f"{model}/{job}/K{k}": n for (model, job, k), n in sorted(actor_counts.items())},
                invalid_action_witness_count=len(invalid), invalid_action_reason_coverage=sorted({r["reason"] or "invalid_call" for r in invalid}),
                invalid_next_after_obstruction_witness_count=len(observed_invalid), invalid_next_after_obstruction_examples=observed_invalid[:12],
                denominators_interpretation="Sample feature coverage only, not rates or a claim of complete 560-cell population verification")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--prepare", type=Path)
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--author-sample", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    destination = args.prepare or args.receipt
    require(destination is not None and destination.resolve().is_relative_to((args.out / "audit/secondary_feature_checks").resolve()), "Check outputs must stay under audit/secondary_feature_checks")
    if args.prepare:
        result = prepare(args.out, args.prepare)
        print(json.dumps(dict(prepared=str(args.prepare), cases=len(result["cases"]), case_ids=result["case_ids"])))
        return
    require(args.prepared and args.author_sample and args.receipt, "Comparison requires prepared, author sample and receipt paths")
    prepared, author = read(args.prepared), read(args.author_sample)
    require(prepared["verifier_source_sha256"] == sha(Path(__file__)), "Verifier changed since sample reconstruction")
    for key in ("accepted_auditor_pointer_sha256", "accepted_audit_source_sha256"):
        require(author[key] == prepared[key], "Author/independent auditor binding differs")
    source_path = ROOT / "scripts/agensh_handoff32/features.py"
    require(author["feature_source_sha256"] == sha(source_path), "Author feature source changed")
    require(prepared["accepted_auditor_pointer_sha256"] == sha(args.out / "audit/accepted_auditor.json"), "Accepted auditor pointer changed")
    for row in prepared["cases"]:
        home = args.out / "main" / row["id"]
        require(sha(home / "DONE.json") == row["binding"]["marker_sha256"], "Sample marker changed")
        for name, digest in row["binding"]["files"].items():
            require(sha(home / row["binding"]["attempt"] / name) == digest, "Sample raw payload changed")
    checked = compare(prepared, author)
    checked.update(created_at=datetime.now(timezone.utc).isoformat(), purpose=prepared["purpose"],
                   effect_estimation=False, full_cohort_release=False,
                   independent_source_sha256=sha(Path(__file__)), author_feature_source_sha256=author["feature_source_sha256"],
                   prepared_sample_sha256=sha(args.prepared), author_sample_sha256=sha(args.author_sample),
                   accepted_auditor_pointer_sha256=prepared["accepted_auditor_pointer_sha256"],
                   accepted_audit_source_sha256=prepared["accepted_audit_source_sha256"],
                   limits=prepared["limits"])
    save(args.receipt, checked)
    print(json.dumps({key: checked[key] for key in ("passed", "cases_checked", "actor_instances_checked", "field_comparisons", "discrepancies")}))
    if not checked["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
