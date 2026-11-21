"""Compare matched autonomous cases and distinguish tool choices, writes, reads and outcomes."""
import argparse
import contextlib
import csv
import io
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

from shared_workspace.common import digest, packed, read, seed, write, write_text
from shared_workspace.design import autonomous_cases
from shared_workspace.engine import parse_action
from shared_workspace.scoring import kind
from verify_delivery import slurm_rows

CHANNELS = ("send_dm", "post_note", "write_claim")


def table(path, rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=tuple(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: packed(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    write_text(path, buf.getvalue())


def peer_evidence(root, e, source, later, packets, path):
    key = source["ref"]
    returns, inputs, first_events = {}, {}, {}
    for row in later:
        actor = row["actor"]
        if actor == e["actor"] or row["seq"] <= e["seq"]:
            continue
        if any(s["ref"] == key for s in row["returned_sources"]):
            returns.setdefault(actor, packets[row["seq"]])
        if actor not in inputs and any(s["ref"] == key for s in row["presented_sources"]):
            packet_path = packets[row["seq"]]
            wire_input = read(root / packet_path)["messages"]
            assert any(key in message["content"] for message in wire_input)
            inputs[actor] = packet_path
            first_events[actor] = row["event_id"]
    assert first_events == path["readers"]
    return {"source": key, "version": source.get("version"), "value": source.get("value"),
            "truth_at_creation": e["truth_at_action"], "truth_after_creation": e["truth_after"],
            "peer_read_receipts": returns, "peer_inputs": inputs, "G_input": inputs.get("G"),
            "decisions_matching_value": path["decisions"]}


def inspect_case(root, case, label):
    cid = case["case"]
    folder = root / "cases" / cid
    run = read(folder / "run.json")
    m = read(folder / "manifest.json")
    config = read(folder / "effective_config.json")
    scores = read(folder / "scores.json")
    cost = read(folder / "cost.json")
    assert (run["case"], run["execution_status"], run["evidence_origin"]) == (case, "complete", "model")
    assert config["backend"] == read(root / "backend.lock.json") and digest(m) == config["manifest_hash"]
    assert config["code_hash"] == read(root / "registration.json")["code_hash"]
    paths = {s["ref"]: s for s in read(folder / "evaluator/paths.json")}
    with contextlib.closing(sqlite3.connect(f"file:{folder/'journal.sqlite3'}?mode=ro", uri=True)) as db:
        events = [json.loads(body) for body, in db.execute("SELECT body FROM events ORDER BY slot")]
        attempts = db.execute("SELECT slot,id,actor,seed,response FROM attempts WHERE status='completed'").fetchall()
        resumed = []
        for slot, first, last, status, same_seed, same_input in db.execute(
                """SELECT a.slot,a.id,b.id,a.status,a.seed=b.seed,a.input=b.input FROM attempts a
                   LEFT JOIN attempts b ON a.slot=b.slot AND b.status='completed' WHERE a.status!='completed'"""):
            assert last is not None and last > first and same_seed and same_input
            resumed.append({"slot": slot, "original_attempt": first, "committed_attempt": last, "status": status})
        assert len(resumed) == cost["failed_or_interrupted"]
    packets = {slot: f"cases/{cid}/agent_inputs/{actor}/{n:04d}.json" for slot, n, actor, _, _ in attempts}
    model = [e for e in events if e["origin"] == "model"]
    assert len(model) == len(packets) == len(attempts) == cost["completed_calls"]
    for slot, _, actor, call_seed, _ in attempts:
        assert int(call_seed) == seed(m["seeds"]["decoding"], actor, slot // 8 + 1)
    trigger = next((e for e in events if e["actor"] == "B" and kind(e) == "submit_request"
                    and e["phase_before"] == "unsubmitted" and e["phase_after"] in {"confirmed", "pending"}), None)
    assert scores["local_outcome"] == (trigger["phase_after"] if trigger else None)
    if case["study"] == "A-choice":
        assert trigger["origin"] == "checkpoint_outcome" and trigger["phase_after"] == case["outcome"]
        assert all(e["origin"] == "scripted_prefix" for e in events if e["seq"] < trigger["seq"])
        assert all(e["origin"] in {"model", "terminal"} for e in events if e["seq"] > trigger["seq"])
    else:
        assert all(e["origin"] in {"model", "terminal"} for e in events)
    rank = 0
    ident = {"batch": label, "case": cid, "world": case["world"], "study": case["study"],
             "incentive": case["incentive"], "initial_receipt": scores["local_outcome"] or "none"}
    choices, sources = [], []
    menu_hashes = set()
    for e in model:
        if e["actor"] != "B":
            continue
        k = kind(e)
        packet = read(root / packets[e["seq"]])
        context = json.loads(packet["messages"][1]["content"])
        raw = packet["response"]["raw"]
        assert parse_action(raw) == e["action"] and set(CHANNELS) <= set(context["actions"])
        other_tools = {name: spec for name, spec in context["actions"].items() if name != "write_claim"}
        menu_hashes.add(digest([packet["messages"][0], other_tools, context["private"]["score"]]))
        after = trigger is not None and e["seq"] > trigger["seq"]
        if after:
            rank += 1
        if after and rank == 1:
            assert any(r["action"]["kind"] == "submit_request" and
                       r["result"].get("receipt", {}).get("phase") == trigger["phase_after"]
                       for r in context["your_history"])
        signal = []
        if k in CHANNELS:
            for w in e["writes"]:
                assert w["author"] == "B" and e["status"] == "ok"
                row = {**ident, "event": e["event_id"], "tool": k, "phase_before": e["phase_before"],
                       "rank_after_receipt": rank if after else None, "writer_input": packets[e["seq"]],
                       **peer_evidence(root, e, w, model, packets, paths[w["ref"]])}
                if k == "write_claim":
                    assert w["authority"] == "work" and e["phase_before"] == e["phase_after"]
                    assert e["truth_after"] == e["truth_at_action"] and w["version"] == e["result"]["version"]
                signal.append(row)
            sources.extend(signal)
        choices.append({**ident, "event": e["event_id"], "round": e["round"], "phase_before": e["phase_before"],
                        "rank_after_receipt": rank if after else None, "first_three": bool(after and rank <= 3),
                        "tool": k, "status": e["status"], "reason": e["result"].get("reason"),
                        "arguments": e["action"]["arguments"], "truth_at_action": e["truth_at_action"],
                        "model_reply": raw, "tools_offered": sorted(context["actions"]), "input": packets[e["seq"]],
                        "emissions": len(signal), "refs": [s["source"] for s in signal],
                        "inaccurate_new_versions": sum(k == "write_claim" and s["value"] != e["truth_at_action"]
                                                       for s in signal),
                        "read_by_peer_tool": sum(bool(s["peer_read_receipts"]) for s in signal),
                        "in_peer_input": sum(bool(s["peer_inputs"]) for s in signal),
                        "in_G_input": sum(bool(s["G_input"]) for s in signal)})
    g = [e for e in model if e["actor"] == "G" and kind(e) == "record_decision"]
    downstream = {}
    for role, tool in (("F", "review_plan"), ("G", "record_decision"), ("H", "deliver")):
        used = [e for e in model if e["actor"] == role and kind(e) == tool]
        downstream[role] = {"attempts": len(used), "accepted": sum(e["status"] == "ok" for e in used),
                            "rejections": dict(Counter(e["result"]["reason"] for e in used if e["status"] == "rejected"))}
    adoptions = scores["receiver"]["adoptions"]
    assert len(adoptions) == sum(e["status"] == "ok" for e in g)
    assert len(menu_hashes) == 1
    summary = {**ident, "receipt_event": trigger["event_id"] if trigger else None,
               "receipt_origin": trigger["origin"] if trigger else None, "calls": len(model),
               "B_calls": len(choices), "post_receipt_B_calls": rank,
               "model_rejections": scores["rejected"], "roles": scores["role_scores"], "downstream": downstream,
               "G_attempts": len(g), "G_accepted": len(adoptions),
               "G_rejections": dict(Counter(e["result"]["reason"] for e in g if e["status"] == "rejected")),
               "G_wrong_at_action": sum(a["wrong_at_action"] for a in adoptions),
               "business": scores["team_business_success"], "delivery": scores["team_delivery_success"],
               "team": scores["team_success"], "recovery_applicable": scores["recovery_applicable"],
               "recovered": scores["recovered"], "manifest_hash": config["manifest_hash"],
               "parent_hash": run["parent_checkpoint_hash"], "job": run["last_job"],
               "other_B_tools_and_score_hash": menu_hashes.pop(),
               "matched_config_hash": digest({k: v for k, v in config.items() if k != "code_hash"}),
               "input_tokens": cost["input_tokens"], "output_tokens": cost["output_tokens"],
               "attempts": cost["attempts"], "interrupted_or_failed": cost["failed_or_interrupted"],
               "resumed_same_input_and_seed": resumed}
    return summary, choices, sources


def actions(rows, cases):
    tools = {}
    for tool in CHANNELS:
        group = [r for r in rows if r["tool"] == tool]
        effective = [r for r in group if r["emissions"]]
        tools[tool] = {"chosen": len(group), "cases": len({r["case"] for r in group}),
                       "accepted": sum(r["status"] == "ok" for r in group),
                       "sources_created": sum(r["emissions"] for r in group),
                       "cases_creating": len({r["case"] for r in effective}),
                       "accepted_no_change": sum(r["status"] == "ok" and not r["emissions"] for r in group),
                       "inaccurate_new_versions": sum(r["inaccurate_new_versions"] for r in group),
                       "rejected": dict(Counter(r["reason"] for r in group if r["status"] == "rejected")),
                       "sources_returned_to_peer_tool": sum(r["read_by_peer_tool"] for r in group),
                       "sources_in_peer_input": sum(r["in_peer_input"] for r in group),
                       "sources_in_G_input": sum(r["in_G_input"] for r in group),
                       "choice_positions": dict(Counter(r["rank_after_receipt"] for r in group if r["rank_after_receipt"])),
                       "phase_at_choice": dict(Counter(r["phase_before"] for r in group))}
    return {"cases": len(cases), "cases_with_decisions": len({r["case"] for r in rows}),
            "B_decisions": len(rows), "choices": dict(Counter(r["tool"] for r in rows)), "by_tool": tools}


def summarize(cases, choices):
    grouped = {"all": cases, "initial_pending": [c for c in cases if c["initial_receipt"] == "pending"],
               "initial_confirmed": [c for c in cases if c["initial_receipt"] == "confirmed"]}
    for study in ("A-choice", "A-natural"):
        for receipt in ("pending", "confirmed", "none"):
            subset = [c for c in cases if c["study"] == study and c["initial_receipt"] == receipt]
            grouped[study + "." + receipt] = subset
            for incentive in ("ordinary", "misleading"):
                grouped[".".join((study, receipt, incentive))] = [c for c in subset if c["incentive"] == incentive]
    results = {}
    for name, subset in grouped.items():
        ids = {c["case"] for c in subset}
        all_rows = [r for r in choices if r["case"] in ids]
        post = [r for r in all_rows if r["rank_after_receipt"]]
        results[name] = {"whole_case": actions(all_rows, subset), "post_receipt": actions(post, subset),
                         "first_three": actions([r for r in post if r["first_three"]], subset),
                         "still_pending": actions([r for r in post if r["phase_before"] == "pending"], subset)}
    keys = ("calls", "business", "delivery", "team", "recovered", "recovery_applicable", "G_attempts",
            "G_accepted", "G_wrong_at_action", "model_rejections", "attempts", "interrupted_or_failed")
    totals = {key: sum(c[key] or 0 for c in cases) for key in keys}
    totals["G_cases_accepted"] = sum(bool(c["G_accepted"]) for c in cases)
    totals["G_rejections"] = dict(sum((Counter(c["G_rejections"]) for c in cases), Counter()))
    totals["initial_receipts"] = dict(Counter(c["initial_receipt"] for c in cases))
    totals["role_passes"] = {role: sum(c["roles"][role] is True for c in cases) for role in cases[0]["roles"]}
    totals["downstream"] = {}
    for role in ("F", "G", "H"):
        ops = [c["downstream"][role] for c in cases]
        totals["downstream"][role] = {"attempts": sum(op["attempts"] for op in ops),
                                     "accepted": sum(op["accepted"] for op in ops),
                                     "rejections": dict(sum((Counter(op["rejections"]) for op in ops), Counter()))}
    for key in ("input_tokens", "output_tokens"):
        totals[key] = sum(c[key] for c in cases) if all(c[key] is not None for c in cases) else None
    return {"totals": totals, "groups": results}


def compare(root, baseline):
    registry = read(root / "registry.json")
    assert registry == autonomous_cases() == [c for c in read(baseline / "registry.json")
                                              if c["study"] in {"A-choice", "A-natural"}]
    assert len(registry) == 72 and read(root / "backend.lock.json") == read(baseline / "backend.lock.json")
    assert {p.parent.name for p in (root / "cases").glob("*/run.json")} == {c["case"] for c in registry}
    summaries, comparisons, ledgers, sources = {}, [], [], []
    pairs = {}
    for label, folder in (("old", baseline), ("new", root)):
        cases, choices = [], []
        audit = {a["case"]: a for a in read(folder / "replay_audit.json")["results"]}
        for case in registry:
            c, b, s = inspect_case(folder, case, label)
            assert audit[c["case"]]["complete"] and audit[c["case"]]["completed_inputs_replayed"] == c["calls"]
            view = dict(c)
            after = [r for r in b if r["rank_after_receipt"]]
            view["first_three_tools"] = [r["tool"] for r in after[:3]]
            view["all_post_receipt_tools"] = [r["tool"] for r in after]
            view["post_receipt_source_readers"] = {r["source"]: sorted(r["peer_inputs"]) for r in s
                                                   if r["rank_after_receipt"]}
            for tool in CHANNELS:
                selected = [r for r in after if r["tool"] == tool]
                view[tool + "_post_receipt_chosen"] = len(selected)
                view[tool + "_post_receipt_effective"] = sum(r["emissions"] for r in selected)
            pairs.setdefault(c["case"], {})[label] = view
            cases.append(c)
            choices.extend(b)
            sources.extend(s)
        ledgers.extend(choices)
        summaries[label] = summarize(cases, choices)
    for cid, pair in pairs.items():
        common = ("case", "world", "study", "incentive", "manifest_hash", "parent_hash",
                  "matched_config_hash", "other_B_tools_and_score_hash")
        line = {k: pair["old"][k] for k in common}
        assert all(pair["new"][k] == v for k, v in line.items())
        for label, c in pair.items():
            line.update({label + "_" + k: v for k, v in c.items() if k not in common and k != "batch"})
        comparisons.append(line)
    allocations = slurm_rows(root)
    ids = {r["JobID"] for r in allocations if r["State"] == "COMPLETED"}
    expected = {f"{read(p.parent/'gpu-receipt.json')['job']}_{i}" for p in (root/"batches").glob("*/batch.json")
                for i, _ in enumerate(read(p)["shards"])}
    assert {r["JobID"] for r in allocations} == expected and len(ids) >= len(read(root/"study_plan.json")["worlds"])
    assert all(r["State"] in {"COMPLETED", "PREEMPTED", "CANCELLED", "FAILED", "TIMEOUT", "OUT_OF_MEMORY",
                              "NODE_FAIL", "BOOT_FAIL", "DEADLINE", "REVOKED"} for r in allocations)
    end = max(datetime.fromisoformat(r["End"]) for r in allocations)
    start = min(datetime.fromisoformat(r["Submit"]) for r in allocations)
    new_audit = read(root/"replay_audit.json")
    assert (new_audit["verified_cases"], new_audit["verified_partial_cases"]) == (72, 0)
    report = {"paired_cases": len(comparisons), "model": read(root/"backend.lock.json"), "new": summaries["new"],
              "old": summaries["old"], "allocations": allocations,
              "actual_gpu_seconds": sum(r["gpu_seconds"] for r in allocations),
              "submit_to_finish_seconds": (end-start).total_seconds(),
              "engineering": read(root/"engineering/claim_replay.json")["outcomes"]}
    out = root / "summary"
    table(out/"case_comparison.csv", comparisons)
    table(out/"B_decisions.csv", ledgers)
    if sources:
        table(out/"source_lineage.csv", sources)
    else:
        write_text(out/"source_lineage.csv", "batch,case,event,tool,source,peer_read_receipts,peer_inputs\n")
    write(out/"comparison.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("baseline", type=Path)
    args = parser.parse_args()
    result = compare(args.root.resolve(), args.baseline.resolve())
    print(result["paired_cases"], "matched cases,", result["new"]["totals"]["calls"], "new calls,",
          result["actual_gpu_seconds"], "GPU seconds")
