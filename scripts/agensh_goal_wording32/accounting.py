"""Read-only allocation and recovery-journal accounting for supplementary C.

Allocated GPU time is not GPU utilization. Download, calibration, pilot,
formal inference and the audit/analysis reservation are separate categories.
Preempted allocation attempts are included, even if their scientific payload
had already been written before the scheduler requeued the job.
"""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit as a

TERMINAL = {"COMPLETED", "PREEMPTED", "FAILED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL", "CANCELLED", "BOOT_FAIL", "DEADLINE", "REVOKED"}


def timestamp(value):
    if value in ("Unknown", "None", "", "N/A"):
        return None
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()


def collect():
    freeze, manifest = a.frozen_inputs()
    submissions = a.read(a.OUT / "jobs.json")
    stages = {row["job"]: row.get("mode", row.get("stage")) for row in submissions}
    for path in (a.OUT / "analysis_jobs").glob("*.start.json"):
        record = a.read(path)
        stages[str(record["job"])] = "audit_analysis_reservation"
    env = {**os.environ, "TZ": "UTC", "SLURM_TIME_FORMAT": "standard"}
    command = ["sacct", "-X", "--duplicates", "--array", "--parsable2", "--noheader", "--jobs", ",".join(stages), "--format",
               "JobIDRaw,JobID%45,State%35,ElapsedRaw,AllocTRES%200,Restarts,Submit,Start,End,NodeList%60,ExitCode"]
    raw = subprocess.check_output(command, text=True, env=env)
    allocations, identities = [], {}
    for line in raw.splitlines():
        fields = line.split("|")
        a.same(len(fields), 11, "allocation columns")
        physical, job, state, elapsed, tres, restart, submit, start, end, nodes, code = fields
        identity = physical, job, submit, start, end, restart
        if identity in identities:
            a.same(identities[identity], line, "identical duplicate allocation rows")
            continue
        identities[identity] = line
        parent = job.split("_")[0]
        a.check(parent in stages, "registered allocation")
        resources = dict(item.split("=", 1) for item in tres.split(",") if item)
        gpus = int(resources.get("gres/gpu", "0"))
        allocations.append(dict(physical_job=physical, job=job, parent=parent, stage=stages[parent], state=state.split()[0],
                                elapsed_seconds=int(elapsed), gpu_count=gpus, gpu_hours=int(elapsed)*gpus/3600,
                                restarts=int(restart), submit=submit, start=start, end=end, nodes=nodes, exit_code=code,
                                allocated_tres=resources))
    by_physical = defaultdict(list)
    for row in allocations:
        if timestamp(row["start"]) is not None:
            by_physical[row["physical_job"]].append(row)
    for physical, rows in by_physical.items():
        rows.sort(key=lambda row: timestamp(row["start"]))
        for previous, current in zip(rows, rows[1:]):
            a.check(timestamp(previous["end"]) is not None and timestamp(previous["end"]) <= timestamp(current["start"]),
                    "non-overlapping attempts of one physical job")
    queue_command = ["squeue", "--noheader", "--array", "--user", str(os.getuid()), "--format", "%i|%T|%M|%R"]
    queue_all = subprocess.check_output(queue_command, text=True, env=env)
    queue = [line for line in queue_all.splitlines() if line.partition("|")[0].partition("_")[0] in stages]
    cleanup = []
    for line in queue:
        job, state, elapsed, reason = line.split("|", 3)
        item = dict(job=job, state=state, elapsed=elapsed, reason=reason)
        matching = [row for row in allocations if row["job"] == job]
        if state == "COMPLETING" and matching:
            latest = max(matching, key=lambda row: timestamp(row["start"]) or 0)
            control = ["scontrol", "show", "job", latest["physical_job"]]
            item["scontrol_command"] = control
            item["scontrol_output"] = subprocess.check_output(control, text=True, env=env)
            item["sacct_terminal_success"] = latest["state"] == "COMPLETED" and latest["exit_code"] == "0:0"
            item["unmeasured_post_End_seconds_at_snapshot"] = max(0, time.time() - timestamp(latest["end"])) if timestamp(latest["end"]) else None
        cleanup.append(item)
    expected_paths = {f"calibration/{model}/recovery.sqlite" for model in a.MODELS}
    expected_paths |= {f"pilot/{model}/recovery.sqlite" for model in ("qwen", "qwen8")}
    expected_paths |= {f"shards/{i}/recovery.sqlite" for i in range(28)}
    observed_paths = {str(path.relative_to(a.OUT)) for path in a.OUT.glob("**/recovery.sqlite")}
    a.same(observed_paths, expected_paths, "all expected recovery databases")
    databases = []
    for relative in sorted(expected_paths):
        path = a.OUT / relative
        before = a.file_hash(path)
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            integrity = [row[0] for row in db.execute("PRAGMA quick_check")]
            answers = db.execute("SELECT COUNT(*) FROM answers").fetchone()[0]
        a.same(integrity, ["ok"], "read-only recovery integrity")
        a.same(a.file_hash(path), before, "unchanged recovery database")
        databases.append(dict(path=relative, sha256=before, answers=answers, integrity=integrity))
    finishes = []
    for path in a.OUT.glob("**/*.finish"):
        if "superseded" not in path.parts:
            record = a.read(path)
            record["path"] = str(path.relative_to(a.OUT))
            finishes.append(record)
    totals = Counter()
    for row in allocations:
        totals[row["stage"]] += row["gpu_hours"]
    marker_complete = all(a.artifact(a.OUT / "shards" / str(i), freeze) is not None for i in range(28))
    audit = a.read(a.OUT / "formal_audit.json")
    summary = a.read(a.OUT / "analysis/summary.json")
    scientific = marker_complete and audit["complete"] and audit["passed"] and summary["complete"]
    result = dict(schema=1, created_utc=datetime.now(timezone.utc).isoformat(), freeze_sha256=freeze,
                  source_sha256=a.file_hash(Path(__file__)), submissions=submissions,
                  job_stages=stages, sacct_command=command, squeue_command=queue_command,
                  allocation_rows=allocations, gpu_hours_by_stage=dict(totals),
                  formal_inference_gpu_hours=totals["formal_replay"] + totals["formal_teams"],
                  calibration_gpu_hours=totals["calibrate"], pilot_gpu_hours=totals["pilot"],
                  checkpoint_acquisition_gpu_hours=totals["model_acquisition"],
                  auxiliary_reserved_gpu_hours=totals["audit_analysis_reservation"],
                  all_recorded_allocated_gpu_hours=sum(totals.values()),
                  preempted_allocation_attempts=sum(row["state"] == "PREEMPTED" for row in allocations),
                  allocation_attempts=len(allocations), logical_jobs=len({row["job"] for row in allocations}),
                  successful_attempt_inferred=sum(record.get("inferred", 0) for record in finishes),
                  successful_attempt_replayed=sum(record.get("replayed", 0) for record in finishes),
                  peak_successful_attempt_gpu_gib=max(record.get("peak_gpu_gib", 0) for record in finishes),
                  recovery_databases=len(databases), recovery_rows=sum(record["answers"] for record in databases),
                  recovery_integrity=databases, recovery_integrity_passed=True, scientific_payload_complete=scientific,
                  sacct_allocations_terminal=all(row["state"] in TERMINAL for row in allocations),
                  sacct_allocation_attempts_terminal=all(row["state"] in TERMINAL for row in allocations),
                  resource_release_confirmed=not queue, current_queue=cleanup,
                  preliminary_acquisition_provenance=a.read(a.OUT / "model_acquisition_provenance.json") if (a.OUT / "model_acquisition_provenance.json").exists() else None,
                  notes=["ElapsedRaw times allocated GPU count, not hardware utilization.",
                         "A PREEMPTED attempt and its resumed allocation are both charged; completed markers prevent resampling.",
                         "Audit/analysis reserves a GPU to satisfy the QoS minimum but performs no model inference.",
                         "Model SHA validation and initial calibration/pilot audit used the existing CPU workspace allocation, with no additional GPU reservation; its CPU cost is outside these GPU-hour totals.",
                         "If COMPLETING persists after recorded End, the sacct totals do not measure that later controller reservation; see raw snapshot.",
                         "Precal-v1 was superseded before any inference or calibration allocation, as its archived reason records."])
    a.write(a.OUT / "accounting.json", result)
    (a.OUT / "accounting_sacct.txt").write_text(raw)
    (a.OUT / "accounting_squeue.txt").write_text("\n".join(queue) + ("\n" if queue else ""))
    history_path = a.OUT / "accounting_controller_history.json"
    history = a.read(history_path) if history_path.exists() else []
    history.append(dict(created_utc=result["created_utc"], queue=cleanup, resource_release_confirmed=not queue))
    a.write(history_path, history)
    print({key: result[key] for key in ("scientific_payload_complete", "gpu_hours_by_stage", "preempted_allocation_attempts", "recovery_databases", "resource_release_confirmed")})


if __name__ == "__main__":
    collect()
