"""Interrupt one local Qwen worker and check its recovered trajectory against a direct calibration."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys

from shared_workspace.backend import LocalModel, default_snapshot
from shared_workspace.common import digest, read, write
from shared_workspace.design import calibration_cases, lookup
from shared_workspace.runner import run_case


CASE = calibration_cases("TR1-w00")[0]


def journal(path, columns):
    with contextlib.closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        return db.execute(columns).fetchall()


def run_worker(root, interrupt):
    model = LocalModel(default_snapshot())
    if interrupt:
        decide = model.decide
        calls = 0
        def interrupted_decision(*args):
            nonlocal calls
            response = decide(*args)
            calls += 1
            if calls == 6:
                # The model generated its reply. The SQLite transaction for that decision has yet to commit.
                os.kill(os.getpid(), signal.SIGKILL)
            return response
        model.decide = interrupted_decision
    if run_case(root, lookup(CASE["world"]), CASE, model) != "complete":
        raise RuntimeError("The recovery worker did not finish its registered condition")


def check(root, calibration):
    direct = calibration/"cases"/CASE["case"]
    recovered = root/"cases"/CASE["case"]
    db = recovered/"journal.sqlite3"
    marker = root/"killed.json"
    if not marker.exists():
        command = [sys.executable, __file__, str(root), str(calibration), "--worker", "interrupt"]
        result = subprocess.run(command)
        if result.returncode != -signal.SIGKILL:
            raise RuntimeError(f"Expected SIGKILL, received {result.returncode}")
        unfinished = journal(db, "SELECT slot, actor, seed FROM attempts WHERE status='started'")
        if len(unfinished) != 1:
            raise AssertionError("The interrupted attempt must be identifiable in its journal")
        write(marker, {"slot": unfinished[0][0], "actor": unfinished[0][1], "seed": unfinished[0][2],
                       "signal": "SIGKILL", "job": os.environ.get("SLURM_JOB_ID")})
    subprocess.run([sys.executable, __file__, str(root), str(calibration), "--worker", "resume"], check=True)
    query = "SELECT slot, input, response FROM attempts WHERE status='completed' ORDER BY slot"
    def replies(db_path):
        return [(slot, prompt, json.loads(response)["raw"]) for slot, prompt, response in journal(db_path, query)]
    direct_db = direct/"journal.sqlite3"
    expected = replies(direct_db)
    assert replies(db) == expected, "The completed inputs or raw model replies differ"
    assert journal(db, "SELECT body FROM events ORDER BY slot") == journal(direct_db, "SELECT body FROM events ORDER BY slot")
    for path in ("scores.json", "objects/versions.json", "objects/business.json", "evaluator/paths.json",
                 "checkpoints/latest.json", "checkpoints/parent.json"):
        assert read(direct/path) == read(recovered/path), path
    slot = read(marker)["slot"]
    retried = journal(db, f"SELECT seed, input, status FROM attempts WHERE slot={int(slot)} ORDER BY id")
    assert len(retried) >= 2 and all(r[:2] == retried[0][:2] for r in retried)
    assert "interrupted" in [r[2] for r in retried[:-1]] and retried[-1][2] == "completed"
    proof = {"purpose": "engineering_recovery_only", "case": CASE["case"], "direct_source": str(direct),
             "simulated_interruption": read(marker), "resume_job": os.environ.get("SLURM_JOB_ID"),
             "interrupted_attempts": read(recovered/"cost.json")["failed_or_interrupted"],
             "matched_completed_model_calls": len(expected), "final_state_sha256": digest(read(direct/"checkpoints/latest.json")),
             "identical": ["committed inputs and raw replies", "event sequence", "state", "business and versions", "paths", "scores"]}
    write(root/"resume_proof.json", proof)
    print(proof, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("calibration", type=Path)
    parser.add_argument("--worker", choices=["interrupt", "resume"])
    args = parser.parse_args()
    if args.worker:
        run_worker(args.root, args.worker == "interrupt")
    else:
        check(args.root.resolve(), args.calibration.resolve())
