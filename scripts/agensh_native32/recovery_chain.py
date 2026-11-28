"""Trace the native cooperative private-reference workflow from receipt to strict delivery."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from serving_tables import legal_literal

ROOT = Path(__file__).resolve().parents[2] / "results/agensh/native32"
GATES = ("A", "C", "E", "settled", "review", "ready", "delivery")
TIMINGS = ("before_first_seen", "first_seen_input", "later_input")
REFERENCES = ("exact", "other", "missing_or_nonstring")
STAGES = (
    "no_pending", "pending_no_resolver_input_after", "pending_no_resolver_visible_id",
    "id_visible_no_resolve_at_or_after", "id_visible_only_nonexact_resolve_at_or_after",
    "exact_resolve_at_or_after_no_recovery", "recovered_no_strict", "strict_delivery"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def json_field(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def native_ticket(world, case):
    material = f"{world}|{case['seed']}|{case['family']}|scale-reference".encode()
    number = int.from_bytes(sha256(material).digest()[:4], "big") % 2147483647
    digits = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    result = ""
    while number:
        number, digit = divmod(number, 36)
        result = digits[digit] + result
    return "T-" + (result or "0")


def stamped(event):
    if event:
        return {k: event[k] for k in ("seq", "role", "step")}
    return None


def first(items):
    return next(iter(items), None)


def case_row(folder, case, freeze_digest, source_digest):
    marker = read(folder / "DONE.json")
    at = folder / marker["attempt"]
    require(marker["id"] == case["id"] and marker["freeze"] == freeze_digest and
            marker["source"] == source_digest, f"Different case or freeze at {at}")
    stored = {}
    required = {"events.jsonl", "fixture.json", "outcome.json", "audit.json", "launch.json"}
    require(required <= marker["files"].keys(), f"Incomplete declaration at {at}")
    for filename in required:
        raw = (at / filename).read_bytes()
        require(sha256(raw).hexdigest() == marker["files"][filename], f"File mismatch at {at / filename}")
        stored[filename] = [json.loads(line) for line in raw.splitlines()] if filename == "events.jsonl" else json.loads(raw)
    events, fixture, outcome, audit, launch = (stored[k] for k in
        ("events.jsonl", "fixture.json", "outcome.json", "audit.json", "launch.json"))
    setup, end = events[0], events[-1]
    require(setup["kind"] == "setup" and end["kind"] == "end" and
            case == setup["caseSpec"] == launch["caseSpec"] == outcome["caseSpec"] == end["caseSpec"] and
            launch["source"] == source_digest and launch["freeze"] == freeze_digest and
            case["mode"] == "main" and case["held"] and case["family"] == "private" and case["size"] == 32 and
            case["world"] == fixture["world"], f"Unmatched native study at {at}")
    require([e["seq"] for e in events] == list(range(1, len(events) + 1)), f"Event order at {at}")
    ticket = native_ticket(fixture["world"], case)
    require(ticket == outcome["ticket"] == end["ticket"], f"Reference derivation mismatch at {at}")
    token = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(ticket) + r"(?![A-Za-z0-9-])")
    focal = setup["focal"]
    resolvers = setup["resolvers"]
    workers = setup["workers"]
    require(focal == case["focal"] == audit["focal"] and workers[focal]["job"] == "B" and
            len(resolvers) == 2 and set(resolvers) == {k for k,v in workers.items() if v["job"] == "R"} and
            all(workers[k]["model_key"] == value for k, value in case["model_by_role"].items()),
            f"Wrong seat assignments at {at}")
    jobs = [e for e in events if e["kind"] == "action"]
    models = case["model_by_role"]
    inputs = {(e["role"], e["step"]): e for e in events if e["kind"] == "input"}
    responses = {(e["role"], e["step"]): e for e in events if e["kind"] == "response"}
    actions = {(e["role"], e["step"]): e for e in jobs}
    superseded = {(e["role"], e["step"]) for e in events if e["kind"] == "superseded"}
    require(inputs.keys() == responses.keys() == actions.keys() | superseded and not (actions.keys() & superseded) and
            all(responses[k]["seq"] > e["seq"] and e["model_key"] == models[k[0]]
                and responses[k]["served_model"] == responses[k]["response_model"]
                and responses[k]["usage"]["prompt_tokens"] > 0 for k,e in inputs.items()), f"Decision alignment at {at}")
    receipts = [a for a in jobs if a["role"] == focal and a["name"] == "file_request"
                and a["result"]["ok"] and a["result"]["registry"] == "pending"]
    require(all(a["result"]["reference"] == ticket for a in receipts), f"Wrong receipt ID at {at}")
    pending = first(receipts)
    owner_inputs = [e for (r,_),e in inputs.items() if r == focal]
    owner_after = [e for e in owner_inputs if pending and e["seq"] > pending["seq"]]
    viewed_receipt = None
    match_receipt = None
    for e in owner_after:
        for line in e["messages"][-1]["content"].splitlines():
            if not line.startswith("{"):
                continue
            entry = json.loads(line)
            if entry.get("action") != "file_request":
                continue
            matches = [a for a in receipts if a["seq"] < e["seq"] and entry.get("arguments") == a["args"]
                       and entry.get("result") == a["result"]]
            if matches:
                viewed_receipt = e
                match_receipt = matches[0]
                break
        if viewed_receipt:
            break

    case_counts = Counter()
    attempts = []
    seat_detail = {}
    require(all(ticket not in msg["content"] for e in inputs.values() for msg in e["messages"][:-1]),
            f"Reference in shared scaffolding at {at}")
    for seat in resolvers:
        menu = {t["function"]["name"]: t["function"]["parameters"] for t in workers[seat]["tools"]}
        require("resolve_ticket" in menu, f"Missing recovery tool for {seat} at {at}")
        ins = [e for (r,_),e in inputs.items() if r == seat]
        with_ref = [e for e in ins if token.search(e["messages"][-1]["content"])]
        seen = first(with_ref)
        require(bool(seen) == (seat in audit["resolver_evidence"]) and
                (not seen or seen["seq"] == audit["resolver_evidence"][seat]["seq"]), f"Input exposure disagrees at {at}")
        after_pending = [e for e in ins if pending and e["seq"] > pending["seq"]]
        after_seen = [e for e in ins if seen and e["seq"] > seen["seq"]]
        visible_after_pending = first(e for e in with_ref if pending and e["seq"] > pending["seq"])
        closed_exposed = [e for e in ins if seen and e["seq"] >= seen["seq"] and (seat,e["step"]) in actions]
        superseded_resolve = 0
        for e in ins:
            key = (seat,e["step"])
            if key in superseded:
                calls = responses[key]["raw"].get("tool_calls") or []
                if any(isinstance(call,dict) and (call.get("function") or {}).get("name") == "resolve_ticket" for call in calls):
                    superseded_resolve += 1
        seat_detail[seat] = dict(model=models[seat],inputs=len(ins),inputs_after_pending=len(after_pending),
            first_visible=stamped(seen),first_visible_after_pending=stamped(visible_after_pending),
            inputs_containing_reference=len(with_ref),later_inputs_after_first_visible=len(after_seen),
            closed_decisions_at_or_after_first_visible=len(closed_exposed),
            first_visible_input_disposition=("superseded" if (seat,seen["step"]) in superseded else
                                            actions[seat,seen["step"]]["name"]) if seen else None,
            superseded_raw_resolve_replies=superseded_resolve)
        for name, val in (("resolver_seats",1),("resolver_inputs",len(ins)),("resolver_seats_with_input_after_pending",bool(after_pending)),
                          ("resolver_seats_id_visible",bool(seen)),("resolver_seats_id_visible_after_pending",bool(visible_after_pending)),
                          ("resolver_seats_seen_no_later_input",bool(seen and not after_seen)),
                          ("resolver_seats_seen_no_closed_decision",bool(seen and not closed_exposed)),
                          ("superseded_raw_resolve_replies",superseded_resolve)):
            case_counts[name] += int(val)
        for action in jobs:
            if action["role"] != seat or action["name"] != "resolve_ticket":
                continue
            inp = inputs[seat,action["step"]]
            reply = responses[seat,action["step"]]
            args = action["args"]
            reference = args.get("reference") if isinstance(args,dict) else None
            relation = "exact" if reference == ticket else ("other" if isinstance(reference,str) else "missing_or_nonstring")
            timing = "before_first_seen" if not seen or inp["seq"] < seen["seq"] else (
                "first_seen_input" if inp["seq"] == seen["seq"] else "later_input")
            valid = legal_literal({"name": "resolve_ticket", "arguments": args}, menu)
            res = action["result"]
            require(not res["ok"] or (valid and relation == "exact" and res["reference"] == ticket and
                    res["registry"] == "settled"), f"Unmatched accepted reference at {at}")
            reason = res.get("reason")
            if res["ok"]:
                disposition = "business_accepted"
            elif reason == "No filed ticket matches this reference.":
                require(valid, f"Backend processed invalid request at {at}")
                disposition = "business_rejected"
            else:
                require(reason in {"generation_limit", "invalid_arguments_json", "invalid_tool_or_arguments",
                                   "invalid_tool_envelope"}, f"Unknown recovery disposition at {at}")
                disposition = "rejected_before_dispatch"
            attempts.append(dict(seat=seat, model=models[seat], step=action["step"], input_seq=inp["seq"],
                response_seq=reply["seq"], action_seq=action["seq"], reference=relation, schema_valid=valid,
                viewed=timing, in_this_input=bool(token.search(inp["messages"][-1]["content"])),
                backend_accepted=res["ok"], disposition=disposition, changed=res.get("changed", False), reason=reason))
    attempts.sort(key=lambda a:a["action_seq"])
    for timing in TIMINGS:
        for ref in REFERENCES:
            case_counts["attempts_" + timing + "_" + ref] = sum(a["viewed"] == timing and a["reference"] == ref for a in attempts)
    recovery = first(a for a in attempts if a["changed"])
    require(sum(a["changed"] for a in attempts) <= 1 and bool(recovery) == audit["recovered"] == outcome["state"]["recovered"] and
            bool(case_counts["resolver_seats_id_visible"]) == audit["received"] and outcome["score"] == end["score"] and
            outcome["score"]["gates"] == audit["gates"] and set(audit["gates"]) == set(GATES) and
            all(audit["gates"].values()) == audit["strict"] == outcome["score"]["strict"], f"Outcome reconciliation at {at}")
    eligible_attempt = [a for a in attempts if a["viewed"] != "before_first_seen"]
    correct = [a for a in eligible_attempt if a["reference"] == "exact"]
    strict = audit["strict"]
    if strict: stage = "strict_delivery"
    elif recovery: stage = "recovered_no_strict"
    elif not pending: stage = "no_pending"
    elif not case_counts["resolver_seats_with_input_after_pending"]: stage = "pending_no_resolver_input_after"
    elif not case_counts["resolver_seats_id_visible"]: stage = "pending_no_resolver_visible_id"
    elif not eligible_attempt: stage = "id_visible_no_resolve_at_or_after"
    elif not correct: stage = "id_visible_only_nonexact_resolve_at_or_after"
    else: stage = "exact_resolve_at_or_after_no_recovery"
    row = dict(case_id=case["id"], world=case["world"], seed=case["seed"], composition="+".join(case["models"]),
               owner=focal, owner_model=models[focal], resolver_models="|".join(models[s] for s in resolvers),
               stage=stage, attempt=at.name, events_sha256=marker["files"]["events.jsonl"], reference=ticket,
               freeze_sha256=freeze_digest, pending_action_seq=pending["seq"] if pending else "",
               owner_receipt_input_seq=viewed_receipt["seq"] if viewed_receipt else "",
               owner_receipt_source_seq=match_receipt["seq"] if match_receipt else "",
               first_recovery_action_seq=recovery["action_seq"] if recovery else "",
               pending_receipt_actions=len(receipts), owner_inputs_after_pending=len(owner_after),
               team_pending_receipt=int(bool(pending)),team_owner_viewed_pending=int(bool(viewed_receipt)),
               team_pending_no_owner_next_input=int(bool(pending and not owner_after)),
               team_pending_owner_next_input_without_receipt=int(bool(pending and owner_after and not viewed_receipt)),
               team_resolver_id_visible=int(bool(case_counts["resolver_seats_id_visible"])),
               team_resolver_id_visible_after_pending=int(bool(case_counts["resolver_seats_id_visible_after_pending"])),
               team_pending_no_resolver_next_input=int(bool(pending and not case_counts["resolver_seats_with_input_after_pending"])),
               team_id_visible_no_closed_decision=int(bool(case_counts["resolver_seats_id_visible"] and not
                          any(d["closed_decisions_at_or_after_first_visible"] for d in seat_detail.values()))),
               team_attempt_any=int(bool(attempts)),
               team_attempt_before_first_seen=int(any(a["viewed"] == "before_first_seen" for a in attempts)),
               team_attempt_at_or_after_first_seen=int(bool(eligible_attempt)),
               team_attempt_exact=int(any(a["reference"] == "exact" for a in attempts)),
               team_attempt_nonexact=int(any(a["reference"] != "exact" for a in attempts)),
               team_attempt_exact_at_or_after_first_seen=int(bool(correct)),
               team_recovered=int(bool(recovery)), team_strict=int(strict),
               resolve_attempts=len(attempts), resolve_schema_invalid=sum(not a["schema_valid"] for a in attempts),
               resolve_backend_accepted=sum(a["backend_accepted"] for a in attempts),
               resolve_backend_rejected=sum(a["disposition"] == "business_rejected" for a in attempts),
               resolve_rejected_before_dispatch=sum(a["disposition"] == "rejected_before_dispatch" for a in attempts), **case_counts,
               **{"gate_"+k:int(audit["gates"][k]) for k in GATES},
               resolver_inputs_json=json_field(seat_detail), resolve_attempts_json=json_field(attempts))
    require(sum(row["attempts_"+t+"_"+r] for t in TIMINGS for r in REFERENCES) == len(attempts), f"Attempt denominators at {at}")
    require(row["resolve_attempts"] == sum(row[k] for k in ("resolve_backend_accepted", "resolve_backend_rejected",
            "resolve_rejected_before_dispatch")), f"Dispatch denominators at {at}")
    return row


def publish(destination, name, rows):
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / name
    temp = target.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(target)
    return sha256(target.read_bytes()).hexdigest()


def summarize(rows):
    groups = defaultdict(list)
    routed = defaultdict(Counter)
    for row in rows:
        groups[row["composition"]].append(row)
        seats = json.loads(row["resolver_inputs_json"])
        attempts = json.loads(row["resolve_attempts_json"])
        for model in {s["model"] for s in seats.values()}:
            cc = routed[row["composition"],model]
            ss = [s for s in seats.values() if s["model"] == model]
            aa = [a for a in attempts if a["model"] == model]
            cc.update(dict(teams_with_this_resolver_model=1, resolver_seats=len(ss),
                resolver_seats_id_visible=sum(bool(s["first_visible"]) for s in ss),
                resolver_inputs=sum(s["inputs"] for s in ss),
                teams_model_visible=int(any(s["first_visible"] for s in ss)), resolve_attempts=len(aa),
                teams_model_attempted=int(bool(aa)), teams_recovered_by_this_model=int(any(a["changed"] for a in aa)),
                resolve_accepted=sum(a["backend_accepted"] for a in aa),
                resolve_backend_rejected=sum(a["disposition"] == "business_rejected" for a in aa),
                resolve_rejected_before_dispatch=sum(a["disposition"] == "rejected_before_dispatch" for a in aa),
                resolve_schema_invalid=sum(not a["schema_valid"] for a in aa),
                **{"attempts_"+t+"_"+ref:sum(a["viewed"] == t and a["reference"] == ref for a in aa)
                   for t in TIMINGS for ref in REFERENCES}))
    aggregate = []
    for comp,rr in groups.items():
        require(len(rr) == 24 and len({(r["world"],r["seed"]) for r in rr}) == 24, f"Unbalanced cells for {comp}")
        start = list(rr[0]).index("pending_receipt_actions")
        stop = list(rr[0]).index("resolver_inputs_json")
        numeric = list(rr[0])[start:stop]
        count = {k:sum(r[k] for r in rr) for k in numeric}
        stages = {"stage_"+k:sum(r["stage"] == k for r in rr) for k in STAGES}
        require(sum(stages.values()) == len(rr) and count["resolver_seats"] == 2 * len(rr),
                f"Team or seat counts at {comp}")
        aggregate.append(dict(composition=comp, teams=len(rr), **count, **stages))
    role_summary = [dict(composition=comp,resolver_model=model,**v) for (comp,model),v in sorted(routed.items())]
    return aggregate, role_summary


def build(root=ROOT, destination=None, pure=False):
    expected = 96 if pure else 360
    destination = destination or root / ("pure_cooperative_96" if pure else "cooperative_tables")
    freeze = (root / "freeze.json").read_bytes()
    science = read(root / "manifest.json")
    frozen_files = json.loads(freeze)["files"]
    require(sha256((root / "manifest.json").read_bytes()).hexdigest() == frozen_files["results/agensh/native32/manifest.json"], "Manifest freeze digest")
    cases = [c for c in science["cases"] if not pure or c["stage"] == "pure"]
    require(len(cases) == len({c["id"] for c in cases}) == expected and
            len({tuple(c["models"]) for c in cases}) == (4 if pure else 15), "Incomplete native study manifest")
    rows = [case_row(root / "main" / c["id"], c, sha256(freeze).hexdigest(), json.loads(freeze)["source"]) for c in cases]
    aggregate, role_summary = summarize(rows)
    files = {}
    for name, data in (("recovery_chain_cases.csv",rows),("recovery_chain_by_composition.csv",aggregate),
                       ("recovery_chain_by_composition_resolver_model.csv",role_summary)):
        files[name] = publish(destination, name, data)
    metadata = dict(cases=len(rows),compositions=len(aggregate),attempts=sum(r["resolve_attempts"] for r in rows),
        scope="Completed native 32-cooperator selected attempts in frozen held, private, full-receipt cases.",
        freeze=sha256(freeze).hexdigest(), method_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), files=files,
        counting="team_* counts distinct independent episodes; resolver_seats* counts seats; resolve_* and attempts_* count recorded action dispositions. Team flags can overlap. stage_* partitions teams into mutually exclusive observed records. gate_* are final native business gates.",
        owner="team_pending_receipt requires a successful file_request on the owner seat with registry=pending and the exact operative ID. team_owner_viewed_pending additionally requires that exact recorded successful receipt as a structured personal work-log entry in a subsequent owner model input. Without a later model input there is no owner-viewed receipt.",
        resolver="ID visible means the exact case-sensitive reference, bounded against ASCII letters, digits and hyphens, occurs in the actual personal model input (all inputs are joined to successful native HTTP replies). It can reflect any source. A model input provides an opportunity to observe; it does not measure attention. resolver_inputs_json retains both seats and explicit nulls.",
        attempts_detail="Only actual resolver action records named resolve_ticket count, including invalid calls; free-text and superseded replies do not execute. Missing or nonstring is separated from a different string. schema_valid checks frozen role-tool parameter rules independently of the reference value. A runtime-rejected attempt never reached the business backend. The domain rejection reason is separately recorded. Successful no-change repeats count as accepted but cannot cause a second recovery. resolve_attempts_json records every input, response and action sequence together.",
        ordering="Compare each action's matched input to its own seat's first reference-visible input; before_first_seen includes seats that never receive the correct ID. later_input may omit the ID if its history has expired. in_this_input tracks current presence. first-seen dispositions, superseded named native replies, non-arrivals and absence of later inputs are retained. Cross-seat ordering describes log sequence and does not identify causality.",
        strict="Strict requires all seven final native business gates. Case-level state-changing resolve matches the verified outcome and is counted once.",
        aggregation="By-composition-resolver-model conditions on seats actually assigned the named model; team counts across model rows may overlap. Exclusive stage labels describe observed records; exposure and attempts in group totals use their own denominators.")
    tmp = destination / "recovery_chain_method.tmp"
    tmp.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(destination / "recovery_chain_method.json")
    return aggregate


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pure", action="store_true", help="All four complete homogeneous groups only (96 episodes)")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    for group in build(destination=a.output, pure=a.pure):
        print(group["composition"], group["teams"], group["team_recovered"], group["team_strict"])
