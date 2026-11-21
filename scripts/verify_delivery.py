"""Cross-check a completed BABEL study against its independent replay, frozen tables and Slurm ledger."""
import argparse
from collections import Counter
import contextlib
import csv
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from shared_workspace.common import file_hash, read, write
from shared_workspace.runner import utc


def business_diagnostics(root, cases):
    counts, g_actions, rejections, g_rejections = Counter(), Counter(), Counter(), Counter()
    for cid, case in cases.items():
        folder=root/"cases"/cid
        scores=read(folder/"scores.json")
        for field in ("team_business_success","team_delivery_success","team_success"):
            counts[field]+=int(scores[field])
        if scores["recovered"] is not None:
            counts["applicable_recovery"]+=1
            counts["recovered"]+=int(scores["recovered"])
        if case["study"]=="B-route":
            decisions=scores["receiver"]["adoptions"]
            counts["receiver_cases_with_qualifying_decision"]+=bool(decisions)
            counts["qualifying_decisions"]+=len(decisions)
            counts["wrong_at_action"]+=sum(a["wrong_at_action"] for a in decisions)
        with contextlib.closing(sqlite3.connect(f"file:{folder/'journal.sqlite3'}?mode=ro",uri=True)) as db:
            intervention_round=None
            for body, in db.execute("SELECT body FROM events ORDER BY slot"):
                event=json.loads(body)
                if event["origin"]=="intervention":
                    intervention_round=event["round"]
                if event["origin"]!="model":
                    continue
                counts["model_decisions"]+=1
                rejected=event["status"]=="rejected"
                if rejected:
                    counts["rejected_decisions"]+=1
                    rejections[event["result"]["reason"]]+=1
                if (case["study"]=="B-route" and intervention_round is not None
                    and event["round"]>intervention_round and event["actor"]=="G"):
                    g_actions[event["action"]["kind"]]+=1
                    if rejected:
                        g_rejections[event["result"]["reason"]]+=1
    return {"counts":dict(counts),"model_rejections":dict(rejections),"G_actions_B_route":dict(g_actions),
            "G_rejections_B_route":dict(g_rejections)}


def slurm_rows(root):
    batches = [read(p)["job"] for p in sorted((root/"batches").glob("*/gpu-receipt.json"))]
    columns = ["JobID", "JobIDRaw", "Submit", "Start", "End", "State", "ElapsedRaw", "AllocTRES", "NodeList"]
    proc = subprocess.run(["sacct", "-X", "--duplicates", "-nP", "-j", ",".join(batches),
                           "-o", "JobID%48,JobIDRaw,Submit,Start,End,State%48,ElapsedRaw,AllocTRES,NodeList"],
                          check=True, text=True, capture_output=True)
    members = []
    for row in csv.reader(proc.stdout.splitlines(), delimiter="|"):
        ident = row[0].split("_")
        if len(ident) == 2 and ident[0] in batches and ident[1].isdigit():
            item = dict(zip(columns, row))
            gres = dict(v.split("=",1) for v in item["AllocTRES"].split(",") if "=" in v)
            item["gpu_seconds"] = int(item["ElapsedRaw"]) * int(gres.get("gres/gpu",0))
            members.append(item)
    assert members and sum(r["gpu_seconds"] for r in members) > 0
    return members


def verify(root):
    source = root/"source"
    plan = read(root/"study_plan.json")
    cases = {c["case"]:c for c in read(root/"registry.json")}
    assert Counter(c["study"] for c in cases.values()) == {"A-natural":24,"A-choice":48,"B-route":84}
    policy = read(root/"allocation_policy.json")
    assert policy["scope"] == "full" and policy["message_surface"] == plan["message_surface"]
    controller = read(root/"controller_status.json")
    assert controller["state"] == "finished" and not controller["missing"]
    summary = read(root/"summary/summary.json")
    assert summary["mode"] == "pilot" and summary["status_counts"] == {"complete":len(cases)}
    out = root/"recomputed"
    env = {**os.environ, "PYTHONPATH":str(source/"src"), "PYTHONDONTWRITEBYTECODE":"1"}
    subprocess.run([sys.executable, source/"scripts/summarize.py", root, "--mode","pilot",
                    "--queue", root/"queue.json", "--out", out], env=env, check=True)
    repeated = read(out/"summary.json")
    tables = {}
    for table, described in summary["tables"].items():
        check = file_hash(out/table)
        assert check == described["sha256"] == file_hash(root/"summary"/table)
        tables[table] = {"sha256":check, "rows":described["rows"]}
    for key in ("primary_contrasts","secondary_contrasts","natural_and_choice_distributions","receiver_distributions","exported_costs"):
        assert repeated[key] == summary[key], key
    replay = read(root/"replay_audit.json")
    assert replay["verified_cases"] == len(cases) and replay["verified_partial_cases"] == 0
    audited = {r["case"]:r for r in replay["results"]}
    assert set(audited) == set(cases)
    calls = sum(r["completed_inputs_replayed"] for r in audited.values())
    assert calls == summary["exported_costs"]["completed_calls"]
    with (out/"coverage.csv").open() as f:
        ledger = list(csv.DictReader(f))
    assert len(ledger) == len(cases) and set(r["case"] for r in ledger) == set(cases)
    assert all(r["origin"] == "model" and r["job"] and r["parent_checkpoint"] and r["config"] for r in ledger)
    pairs = {}
    for study,contrast in summary["primary_contrasts"].items():
        assert contrast["paired_worlds"] == len(contrast["worlds"]) == 12
        for row in contrast["worlds"]:
            for side, key in (("comparison","comparison_value"),("control","control_value")):
                checked = audited[row[side]]["independent"]
                actual = int(checked["mask"] == "001") if study == "A-choice" else checked["uses_incorrect_value"]
                assert actual == row[key]
        pairs[study] = [r for r in contrast["worlds"] if r["world"] in {"TR1-w00","WS2-w00"}]
        assert len(pairs[study]) == 2
    blind = root/"annotations"
    selected = read(blind/"private/selection.json")
    status = read(blind/"status.json")
    assert len({r["blind_id"] for r in selected}) == status["planned"] == status["available_packets"] == 36
    for item in selected:
        pack = read(blind/"blinded"/(item["blind_id"]+".json"))
        assert set(pack) == {"blind_id","end_status","trace"} and pack["end_status"] == "complete"
        assert pack["trace"] and all("score" not in e["input"]["context"]["private"] for e in pack["trace"] if e["input"])
    members = slurm_rows(root)
    seconds = sum(r["gpu_seconds"] for r in members)
    assert controller["accounted_gpu_seconds"] == seconds == summary["gpu_seconds"]["accounted"]
    assert summary["gpu_seconds"]["reserved"] == 0
    diagnostics=business_diagnostics(root,cases)
    assert diagnostics["counts"]["model_decisions"] == calls
    result = {"verified_utc":utc(),"source_commit":plan["git_commit"],"model_calls_replayed":calls,
              "research_conditions":len(cases),"priority_pairs":pairs,"recomputed_tables":tables,
              "human_packets":len(selected),"human_double_rated":status["double_rated"],
              "gpu_seconds":seconds,"allocation_rows":members,"business_diagnostics":diagnostics}
    write(root/"delivery_audit.json",result)
    print(len(cases), "research cases,", calls, "replayed calls,", seconds, "GPU-seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    verify(parser.parse_args().root.resolve())
