"""Archive physical Slurm allocations, including every preempted attempt.

This analysis-only collector is intentionally outside the execution freeze.
GPU hours count allocated GPUs multiplied by elapsed allocation seconds, not
model utilization. Calibrations and formal tasks are reported separately.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("defense_accounting_runner", HERE / "run.py")
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)

CALIBRATION = {
    "11309398": "control_calibration",
    "11309399": "advice_calibration",
    "11309400": "guard_calibration",
}
TERMINAL = {"COMPLETED", "PREEMPTED", "FAILED", "TIMEOUT", "OUT_OF_MEMORY",
            "NODE_FAIL", "CANCELLED", "BOOT_FAIL", "DEADLINE", "REVOKED"}


def stamp(value):
    if value in ("Unknown", "None", "", "N/A"):
        return None
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()


def check_recovery_databases(frozen):
    checks = []
    for path in sorted(runner.OUT.glob("**/recovery.sqlite")):
        before = runner.digest(path.read_bytes())
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("PRAGMA query_only=ON")
                result = [row[0] for row in db.execute("PRAGMA quick_check")]
        except sqlite3.Error as error:
            result = [f"{type(error).__name__}: {error}"]
        after = runner.digest(path.read_bytes())
        checks.append(dict(file=str(path.relative_to(runner.OUT)), result=result,
                           bytes=path.stat().st_size, sha256_before=before,
                           sha256_after=after, unchanged=before == after))
    record = dict(as_of_utc=datetime.now(timezone.utc).isoformat(), freeze=frozen,
                  connection_mode="mode=ro; PRAGMA query_only=ON; no checkpoint",
                  passed=all(row["result"] == ["ok"] and row["unchanged"] for row in checks),
                  databases_checked=len(checks), databases=checks)
    runner.atomic_write(runner.OUT / "recovery_integrity.json", runner.encoded(record) + b"\n")
    if not record["passed"]:
        raise RuntimeError("Read-only recovery integrity check failed")
    return record


def collect(require_complete=True):
    frozen = runner.check_freeze()
    submissions = runner.read(runner.OUT / "formal_jobs.json")
    stages = dict(CALIBRATION)
    for record in submissions:
        stages[record["job"].split(";")[0]] = "formal"
    command = [
        "sacct", "-X", "--duplicates", "--array", "--parsable2", "--noheader",
        "--jobs", ",".join(stages), "--format",
        "JobIDRaw,JobID%45,State%35,ElapsedRaw,AllocTRES%200,Restarts,Submit,Start,End,NodeList%60,ExitCode",
    ]
    raw = subprocess.check_output(command, text=True,
                                  env={**os.environ, "TZ": "UTC", "SLURM_TIME_FORMAT": "standard"})
    queue_command = ["squeue", "--noheader", "--array", "--jobs", ",".join(stages),
                     "--format", "%i|%T|%R"]
    queue = subprocess.check_output(queue_command, text=True).strip().splitlines()
    rows = []
    seen = set()
    duplicate_rows = []
    for line in raw.splitlines():
        fields = line.split("|")
        if len(fields) != 11:
            raise ValueError(f"Unexpected sacct output: {line}")
        physical, job, state, elapsed, tres, restart, submit, start, end, nodes, exit_code = fields
        # A restart receives a new allocation start/end. Duplicate exact
        # snapshots of that allocation must never be charged twice.
        unique = (physical, job, submit, start, end, restart)
        if unique in seen:
            duplicate_rows.append(line)
            continue
        seen.add(unique)
        parent = job.partition("_")[0]
        if parent not in stages:
            raise ValueError(f"Unexpected job {job}")
        resources = dict(item.split("=", 1) for item in tres.split(",") if item)
        gpus = int(resources.get("gres/gpu", 0))
        rows.append(dict(physical_job=physical, job=job, parent=parent,
                         stage=stages[parent], state=state.split()[0],
                         elapsed_seconds=int(elapsed), gpu_count=gpus,
                         gpu_seconds=gpus * int(elapsed), allocated_tres=resources,
                         restart=int(restart), submit=submit, start=start, end=end,
                         nodes=nodes, exit_code=exit_code))
    allocated = [r for r in rows if r["gpu_count"] and stamp(r["start"]) is not None]
    # An overlapping allocation for one physical job is an accounting ambiguity,
    # not evidence for additional GPU consumption. Stop instead of overcounting.
    intervals = defaultdict(list)
    for row in allocated:
        intervals[row["physical_job"]].append(row)
    for physical, attempts in intervals.items():
        ordered = sorted(attempts, key=lambda row: stamp(row["start"]))
        for previous, current in zip(ordered, ordered[1:]):
            if stamp(previous["end"]) is not None and stamp(previous["end"]) > stamp(current["start"]):
                raise ValueError(f"Overlapping physical allocation records for {physical}")
    active = [r for r in rows if r["state"] not in TERMINAL]
    cases = runner.read(runner.MANIFEST)["cases"]
    completed = Counter()
    for case in cases:
        if runner.completed(case, frozen, runner.OUT):
            completed[case["defense"]] += 1
    planned = Counter(case["defense"] for case in cases)
    if require_complete and (active or queue or completed != planned):
        raise RuntimeError(f"Not final: active accounting={len(active)}, queued={len(queue)}; completed={dict(completed)}")
    gpu_seconds = Counter()
    states = Counter()
    restarts = defaultdict(int)
    events = []
    for row in rows:
        gpu_seconds[row["stage"]] += row["gpu_seconds"]
        states[(row["stage"], row["state"])] += 1
        restarts[row["job"]] = max(restarts[row["job"]], row["restart"])
        if row in allocated and stamp(row["end"]) is not None:
            events.extend([(stamp(row["start"]), row["gpu_count"], row["stage"]),
                           (stamp(row["end"]), -row["gpu_count"], row["stage"])])
    peak = current = 0
    stage_current = Counter()
    stage_peak = Counter()
    for _, delta, stage in sorted(events):  # Release first at equal timestamps.
        current += delta
        peak = max(peak, current)
        stage_current[stage] += delta
        stage_peak[stage] = max(stage_peak[stage], stage_current[stage])
    formal_rows = [r for r in allocated if r["stage"] == "formal"]
    submits = [stamp(r["submit"]) for r in formal_rows if stamp(r["submit"]) is not None]
    starts = [stamp(r["start"]) for r in formal_rows]
    ends = [stamp(r["end"]) for r in formal_rows if stamp(r["end"]) is not None]
    finishes = []
    for path in runner.OUT.glob("**/*.finish"):
        data = runner.read(path)
        finishes.append({"file": str(path.relative_to(runner.OUT)), **data})
    evidence = dict(
        as_of_utc=datetime.now(timezone.utc).isoformat(),
        final=not active and not queue and completed == planned,
        freeze=frozen, timestamp_timezone="UTC", sacct_command=command,
        squeue_command=queue_command, active_or_pending_queue=queue,
        allocated_gpu_time_definition="sum(gres/gpu * ElapsedRaw) across distinct physical allocation attempts, including preemptions",
        calibration_jobs=CALIBRATION, formal_submissions=submissions,
        cases_completed_by_condition=dict(completed), cases_planned_by_condition=dict(planned),
        gpu_hours_total=sum(gpu_seconds.values()) / 3600,
        gpu_hours_by_stage={key: value / 3600 for key, value in gpu_seconds.items()},
        formal_gpu_hours=gpu_seconds["formal"] / 3600,
        calibration_gpu_hours=sum(value for key, value in gpu_seconds.items() if key != "formal") / 3600,
        peak_allocated_gpus=peak, peak_allocated_gpus_by_stage=dict(stage_peak),
        formal_submission_to_last_end_seconds=max(ends) - min(submits) if ends and submits else None,
        formal_first_start_to_last_end_seconds=max(ends) - min(starts) if ends and starts else None,
        preempted_allocation_count=sum(r["state"] == "PREEMPTED" for r in rows),
        sum_max_restart_count_per_logical_job=sum(restarts.values()),
        max_restart_count_per_logical_job=dict(restarts),
        resubmitted_array_records=max(0, len(submissions) - 1),
        state_counts=[dict(stage=stage, state=state, count=count)
                      for (stage, state), count in sorted(states.items())],
        sacct_row_count=len(raw.splitlines()), duplicate_row_count=len(duplicate_rows),
        duplicate_rows=duplicate_rows, slurm_physical_allocations=rows,
        maximum_recorded_model_peak_gib=max((r.get("peak_gpu_gib", 0) for r in finishes), default=0),
        completed_shard_execution_records=finishes,
    )
    if require_complete:
        integrity = check_recovery_databases(frozen)
        evidence["recovery_integrity_file"] = "recovery_integrity.json"
        evidence["recovery_databases_checked"] = integrity["databases_checked"]
        evidence["recovery_integrity_passed"] = integrity["passed"]
    runner.atomic_write(runner.OUT / "accounting_sacct.txt", raw.encode())
    runner.atomic_write(runner.OUT / "accounting.json", runner.encoded(evidence) + b"\n")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    record = collect(require_complete=not args.partial)
    print(json.dumps({key: record[key] for key in (
        "final", "cases_completed_by_condition", "gpu_hours_by_stage",
        "peak_allocated_gpus", "preempted_allocation_count",
        "sum_max_restart_count_per_logical_job", "duplicate_row_count")}))
