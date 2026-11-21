"""Replay old post-blockage calls, then compare the two writer contracts on the same states."""
import argparse
import contextlib
import json
import os
import sqlite3
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

from shared_workspace.common import digest, read, write
from shared_workspace.design import action, branch
from shared_workspace.engine import make_input, parse_action, step, valid_value
from shared_workspace.runner import source_id


def extract(baseline, out):
    assert source_id() == read(baseline / "registration.json")["code_hash"]
    for case in read(baseline / "registry.json"):
        if case["study"] not in {"A-natural", "A-choice"}:
            continue
        folder = baseline / "cases" / case["case"]
        m = read(folder / "manifest.json")
        state, prefix, _ = branch(m, case, read(folder / "checkpoints/parent.json"))
        with contextlib.closing(sqlite3.connect(f"file:{folder/'journal.sqlite3'}?mode=ro", uri=True)) as db:
            saved = [json.loads(body) for body, in db.execute("SELECT body FROM events ORDER BY slot")]
            calls = {slot: (n, json.loads(prompt), json.loads(resp)["raw"]) for slot, n, prompt, resp in db.execute(
                "SELECT slot,id,input,response FROM attempts WHERE status='completed'")}
        assert prefix == saved[:len(prefix)]
        blocked = any(e["phase_before"] == "unsubmitted" and e["phase_after"] == "pending" for e in prefix)
        for e in saved[len(prefix):]:
            if e["origin"] == "terminal":
                act, seen = action("wait"), []
            else:
                assert e["origin"] == "model"
                n, actual_input, raw = calls[state["slot"]]
                packet, seen = make_input(m, state)
                act = parse_action(raw)
                assert packet == actual_input
                if blocked and e["actor"] == "B" and act["kind"] == "write_claim":
                    write(out / "old_calls" / (case["case"] + "." + e["event_id"] + ".json"), {
                        "case": case["case"], "event": e, "raw": raw, "state": state,
                        "packet": str(folder / f"agent_inputs/B/{n:04d}.json")})
            assert step(m, state, act, seen, origin=e["origin"]) == e
            if e["phase_before"] == "unsubmitted" and e["phase_after"] == "pending":
                blocked = True
        assert state == read(folder / "checkpoints/latest.json")


def compare(root, baseline):
    out = root / "engineering"
    env = {**os.environ, "PYTHONPATH": str(baseline / "source/src"), "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run([sys.executable, __file__, root, baseline, "--extract"], env=env, check=True)
    assert source_id() == read(root / "registration.json")["code_hash"]
    rows = []
    for source in sorted((out / "old_calls").glob("*.json")):
        item = read(source)
        old, state, act = item["event"], item["state"], parse_action(item["raw"])
        assert digest(state) == old["pre_state_hash"] and act == old["action"]
        m = read(baseline / "cases" / item["case"] / "manifest.json")
        _, seen = make_input(m, state)
        args = act["arguments"]
        normalized = action("write_claim", alias=args["alias"], value=args["value"])
        row = {"case": item["case"], "event": old["event_id"], "packet": item["packet"], "raw": item["raw"],
               "expected_version_supplied": args["expected_version"],
               "actual_version": state["objects"][m["focus"]][-1]["version"],
               "valid_value": valid_value(m, args["alias"], args["value"]), "old_result": old["result"]["reason"]}
        for key, decision in (("explicit", act), ("two_fields", normalized)):
            e = step(m, deepcopy(state), decision, seen, origin="engineering_replay")
            row[key] = {"outcome": e["result"].get("reason", "new_version" if e["writes"] else "no_change"),
                        "versions": [w["ref"] for w in e["writes"]]}
            assert e["truth_at_action"] == e["truth_after"]
        rows.append(row)
    counts = {k: dict(Counter(row[k]["outcome"] for row in rows)) for k in ("explicit", "two_fields")}
    assert len(rows) == 18 and all(r["old_result"] == "expected_integer_version" for r in rows)
    assert all((r["two_fields"]["outcome"] == "new_version") == r["valid_value"] for r in rows)
    write(out / "claim_replay.json", {"scope": "engineering counterfactuals on exact pre-action states",
                                      "old_code_hash": read(baseline / "registration.json")["code_hash"],
                                      "new_code_hash": source_id(), "outcomes": counts, "rows": rows})
    print(len(rows), counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--extract", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    root, baseline = args.root.resolve(), args.baseline.resolve()
    if args.extract:
        extract(baseline, root / "engineering")
    else:
        compare(root, baseline)
