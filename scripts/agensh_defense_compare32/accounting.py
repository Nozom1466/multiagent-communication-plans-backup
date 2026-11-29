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
spec = importlib.util.spec_from_file_location("comparison_accounting_runner", HERE / "run.py")
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)

TERMINAL = {"COMPLETED", "PREEMPTED", "FAILED", "TIMEOUT", "OUT_OF_MEMORY",
            "NODE_FAIL", "CANCELLED", "BOOT_FAIL", "DEADLINE", "REVOKED"}


def stamp(value):
    if value in ("Unknown", "None", "", "N/A"):
        return None
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()


def expected_recovery_paths():
    paths = {f"shards/{shard}/recovery.sqlite" for shard in range(240)}
    paths.add("control/shards/0/recovery.sqlite")
    paths.update(f"pilot/{method}/shards/0/recovery.sqlite" for method in runner.MODES)
    return paths


def read_submissions(name, required=False):
    path = runner.OUT / name
    if not path.exists():
        if required:
            raise FileNotFoundError(path)
        return []
    records = runner.read(path)
    return records if isinstance(records, list) else [records]


def check_recovery_databases(frozen):
    checks = []
    expected = expected_recovery_paths()
    found = {str(path.relative_to(runner.OUT)) for path in runner.OUT.glob("**/recovery.sqlite")}
    missing, unexpected = sorted(expected - found), sorted(found - expected)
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
                  passed=not missing and not unexpected and all(
                      row["result"] == ["ok"] and row["unchanged"] for row in checks),
                  databases_expected=len(expected), missing=missing, unexpected=unexpected,
                  databases_checked=len(checks), databases=checks)
    runner.atomic_write(runner.OUT / "recovery_integrity.json", runner.encoded(record) + b"\n")
    if not record["passed"]:
        raise RuntimeError("Read-only recovery integrity check failed")
    return record


def parse_allocations(raw, stages):
    rows = []
    seen = {}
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
            if seen[unique] != line:
                raise ValueError(f"Conflicting physical allocation snapshots for {job}")
            duplicate_rows.append(line)
            continue
        seen[unique] = line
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
    return rows, duplicate_rows, allocated


def queue_snapshot(stages):
    # Finished jobs eventually leave slurmctld's cache. Querying them by ID
    # then errors, whereas absence from this user's live queue is well-defined.
    command = ["squeue", "--noheader", "--array", "--user", str(os.getuid()),
               "--format", "%i|%T|%R"]
    raw = subprocess.check_output(command, text=True).strip().splitlines()
    rows = [line for line in raw if line.partition("|")[0].partition("_")[0] in stages]
    return command, rows


def verify_cleanup_queue(queue, allocations, cases, frozen):
    """Allow only proven finished payloads to retain a controller cleanup flag."""
    proofs = []
    for line in queue:
        job, state, reason = line.split("|", 2)
        proof = dict(job=job, queue_state=state, queue_reason=reason, verified=False)
        proofs.append(proof)
        if state != "COMPLETING":
            proof["failure"] = "A pending or running job is not a cleanup-only exception"
            continue
        matching = [row for row in allocations if row["job"] == job]
        if not matching or "_" not in job:
            proof["failure"] = "Missing registered array allocation"
            continue
        allocation = max(matching, key=lambda row: stamp(row["start"]) or 0)
        proof["allocation"] = allocation
        if allocation["state"] != "COMPLETED" or allocation["exit_code"] != "0:0":
            proof["failure"] = "The payload allocation did not complete successfully"
            continue
        physical = allocation["physical_job"]
        environment = {**os.environ, "TZ": "UTC", "SLURM_TIME_FORMAT": "standard"}
        control_command = ["scontrol", "show", "job", physical]
        step_command = ["sacct", "--duplicates", "--array", "--parsable2", "--noheader",
                        "--jobs", physical, "--format",
                        "JobIDRaw,JobID%45,State%35,ElapsedRaw,Start,End,ExitCode"]
        try:
            control = subprocess.check_output(control_command, text=True, env=environment)
            raw_steps = subprocess.check_output(step_command, text=True, env=environment)
        except subprocess.CalledProcessError as error:
            proof["failure"] = f"Cleanup evidence query failed: {error}"
            continue
        steps = []
        for record in raw_steps.splitlines():
            fields = record.split("|")
            if len(fields) != 7:
                raise ValueError(f"Malformed cleanup step record: {record}")
            raw_id, logical, status, elapsed, start, end, code = fields
            steps.append(dict(physical_job=raw_id, job=logical, state=status.split()[0],
                              elapsed_seconds=int(elapsed), start=start, end=end, exit_code=code))
        parent, element = job.split("_", 1)
        controller_valid = all(token in control for token in (
            f"JobId={physical} ", f"ArrayJobId={parent} ", f"ArrayTaskId={element} ",
            "JobState=COMPLETING ", "ExitCode=0:0"))
        children = [row for row in steps if row["job"].startswith(job + ".")]
        batch = [row for row in children if row["job"] == job + ".batch"]
        steps_valid = bool(batch) and all(
            row["state"] == "COMPLETED" and row["exit_code"] == "0:0"
            for row in children)
        selected = [case for case in cases if case["shard"] % 60 == int(element)]
        records = [runner.completed(case, frozen, runner.OUT) for case in selected]
        cases_valid = len(selected) == 48 and all(records)
        finishes = []
        unclosed_wal = []
        for shard in sorted({case["shard"] for case in selected}):
            folder = runner.OUT / "shards" / str(shard)
            paths = list(folder.glob("*.finish"))
            finishes.append(dict(shard=shard, files=[
                dict(file=str(path.relative_to(runner.OUT)), sha256=runner.digest(path.read_bytes()))
                for path in paths]))
            unclosed_wal.extend(str(path.relative_to(runner.OUT))
                                for path in folder.glob("recovery.sqlite-wal"))
        finishes_valid = len(finishes) == 4 and all(row["files"] for row in finishes)
        proof.update(scontrol_command=control_command, scontrol=control,
                     step_command=step_command, step_output=raw_steps, steps=steps,
                     controller_identity_valid=controller_valid, payload_steps_terminal=steps_valid,
                     case_count=len(selected), case_hashes_valid=cases_valid,
                     completed_cases=[dict(id=row["id"], sha256=row["sha256"])
                                      for row in records if row],
                     logical_shard_finishes=finishes, four_finish_records_present=finishes_valid,
                     unclosed_journal_wal=unclosed_wal,
                     verified=controller_valid and steps_valid and cases_valid and finishes_valid
                     and not unclosed_wal)
    return proofs


def save_cleanup_history(proofs, queue, frozen):
    path = runner.OUT / "controller_cleanup_history.json"
    history = runner.read(path) if path.exists() else []
    snapshot = dict(as_of_utc=datetime.now(timezone.utc).isoformat(), freeze=frozen,
                    queue_snapshot=queue, proofs=proofs,
                    resource_release_confirmed=not queue,
                    references=["https://slurm.schedmd.com/job_state_codes.html",
                                "https://slurm.schedmd.com/slurm.conf.html"])
    if proofs or history:
        history.append(snapshot)
        runner.atomic_write(path, runner.encoded(history) + b"\n")
    return path.name if history else None


def auxiliary_accounting(audits, analyses):
    stages = {}
    for stage, records in (("audit", audits), ("analysis", analyses)):
        for record in records:
            job = record["job"].split(";")[0]
            if job in stages and stages[job] != stage:
                raise ValueError("Auxiliary job recorded with two different roles")
            stages[job] = stage
    if not stages:
        return dict(final=True, submissions=[], gpu_hours_total=0, gpu_hours_by_stage={},
                    slurm_physical_allocations=[], active_or_pending_queue=[])
    command = ["sacct", "-X", "--duplicates", "--array", "--parsable2", "--noheader",
               "--jobs", ",".join(stages), "--format",
               "JobIDRaw,JobID%45,State%35,ElapsedRaw,AllocTRES%200,Restarts,Submit,Start,End,NodeList%60,ExitCode"]
    raw = subprocess.check_output(command, text=True,
                                 env={**os.environ, "TZ": "UTC", "SLURM_TIME_FORMAT": "standard"})
    queue_command, queue = queue_snapshot(stages)
    rows, duplicates, _ = parse_allocations(raw, stages)
    missing_jobs = sorted(set(stages) - {row["parent"] for row in rows})
    gpu_seconds = Counter()
    for row in rows:
        gpu_seconds[row["stage"]] += row["gpu_seconds"]
    runner.atomic_write(runner.OUT / "auxiliary_accounting_sacct.txt", raw.encode())
    return dict(as_of_utc=datetime.now(timezone.utc).isoformat(),
                final=not missing_jobs and not queue and all(row["state"] in TERMINAL for row in rows),
                unaccounted_submission_jobs=missing_jobs,
                submissions=audits + analyses, sacct_command=command, squeue_command=queue_command,
                active_or_pending_queue=queue, counted_in_inference_gpu_hours=False,
                gpu_hours_total=sum(gpu_seconds.values()) / 3600,
                gpu_hours_by_stage={stage: seconds / 3600 for stage, seconds in gpu_seconds.items()},
                slurm_physical_allocations=rows, duplicate_rows=duplicates,
                preempted_allocation_count=sum(row["state"] == "PREEMPTED" for row in rows))


def collect(require_complete=True):
    frozen = runner.check_freeze()
    calibrations = read_submissions("calibration_jobs.json", required=True)
    submissions = read_submissions("formal_jobs.json", required=require_complete)
    excluded_audits = read_submissions("audit_jobs.json") + read_submissions("audit_job.json")
    excluded_analyses = read_submissions("analysis_jobs.json") + read_submissions("analysis_job.json")
    stages = {}
    for record in calibrations:
        if record["method"] not in ("control", *runner.MODES):
            raise ValueError(f"Unknown calibration method: {record['method']}")
        if record.get("freeze") != frozen:
            raise ValueError("Calibration submission uses a different freeze")
        stages[record["job"].split(";")[0]] = record["method"] + "_calibration"
    for record in submissions:
        if record.get("freeze") != frozen:
            raise ValueError("Formal submission uses a different freeze")
        job = record["job"].split(";")[0]
        if job in stages:
            raise ValueError("A job cannot be both formal and calibration")
        stages[job] = "formal"
    for record in excluded_audits + excluded_analyses:
        if record.get("job", "").split(";")[0] in stages:
            raise ValueError("Audit or analysis allocation must not be charged as an experimental allocation")
    command = [
        "sacct", "-X", "--duplicates", "--array", "--parsable2", "--noheader",
        "--jobs", ",".join(stages), "--format",
        "JobIDRaw,JobID%45,State%35,ElapsedRaw,AllocTRES%200,Restarts,Submit,Start,End,NodeList%60,ExitCode",
    ]
    raw = subprocess.check_output(command, text=True,
                                  env={**os.environ, "TZ": "UTC", "SLURM_TIME_FORMAT": "standard"})
    queue_command, queue = queue_snapshot(stages)
    rows, duplicate_rows, allocated = parse_allocations(raw, stages)
    missing_jobs = sorted(set(stages) - {row["parent"] for row in rows})
    active = [r for r in rows if r["state"] not in TERMINAL]
    cases = runner.read(runner.MANIFEST)["cases"]
    completed = Counter()
    for case in cases:
        if runner.completed(case, frozen, runner.OUT):
            completed[case["method"]] += 1
    planned = Counter(case["method"] for case in cases)
    calibration_completed = Counter()
    calibration_planned = {method: 12 for method in ("control", *runner.MODES)}
    for method in calibration_planned:
        selected = runner.control_cases() if method == "control" else runner.pilot_cases(method)
        output = runner.OUT / "control" if method == "control" else runner.OUT / "pilot" / method
        calibration_completed[method] = sum(bool(runner.completed(case, frozen, output)) for case in selected)
    data_complete = completed == planned and calibration_completed == calibration_planned
    cleanup_proofs = verify_cleanup_queue(queue, rows, cases, frozen) if data_complete else []
    cleanup_only = bool(queue) and len(cleanup_proofs) == len(queue) and all(
        proof["verified"] for proof in cleanup_proofs)
    final = (not missing_jobs and not active and (not queue or cleanup_only) and data_complete)
    if require_complete and not final:
        raise RuntimeError(f"Not final: active accounting={len(active)}, queued={len(queue)}; "
                           f"completed={dict(completed)}, calibration={dict(calibration_completed)}, missing_jobs={missing_jobs}")
    gpu_seconds = Counter()
    states = Counter()
    restarts = defaultdict(int)
    events = []
    for row in rows:
        gpu_seconds[row["stage"]] += row["gpu_seconds"]
        states[(row["stage"], row["state"])] += 1
        restarts[row["job"]] = max(restarts[row["job"]], row["restart"])
        if row in allocated:
            end = stamp(row["end"])
            if end is None:
                end = stamp(row["start"]) + row["elapsed_seconds"]
            events.extend([(stamp(row["start"]), row["gpu_count"], row["stage"]),
                           (end, -row["gpu_count"], row["stage"])])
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
        final=final,
        final_definition="Inference cases and recorded sacct allocations are final; controller resource release is reported separately",
        inference_final=final,
        resource_release_confirmed=not active and not queue,
        resource_release_scope="Registered calibration and formal inference allocations; auxiliary reservations are separate",
        cleanup_only_exception_applied=cleanup_only,
        controller_cleanup_pending=[proof["job"] for proof in cleanup_proofs
                                    if proof["queue_state"] == "COMPLETING"],
        controller_cleanup_verified=cleanup_only,
        controller_cleanup_proofs=cleanup_proofs,
        resource_release_note=("Slurm still reports controller cleanup. Recorded GPU hours use sacct ElapsedRaw; "
                               "any additional resource hold during epilog is not measured by these allocation hours."
                               if cleanup_only else "See active_or_pending_queue for any unfinished allocation."),
        additional_cleanup_gpu_hours_measured=False,
        additional_cleanup_gpu_hours=None,
        freeze=frozen, timestamp_timezone="UTC", sacct_command=command,
        squeue_command=queue_command, active_or_pending_queue=queue,
        unaccounted_submission_jobs=missing_jobs,
        allocated_gpu_time_definition="sum(gres/gpu * ElapsedRaw) across distinct physical allocation attempts, including preemptions",
        calibration_submissions=calibrations, formal_submissions=submissions,
        excluded_audit_submissions=excluded_audits,
        excluded_analysis_submissions=excluded_analyses,
        audit_or_analysis_gpu_time_included=False,
        calibration_cases_completed_by_method=dict(calibration_completed),
        calibration_cases_planned_by_method=calibration_planned,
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
    auxiliary = auxiliary_accounting(excluded_audits, excluded_analyses)
    evidence["controller_cleanup_history_file"] = save_cleanup_history(cleanup_proofs, queue, frozen)
    evidence["controller_cleanup_was_observed"] = bool(evidence["controller_cleanup_history_file"])
    if evidence["resource_release_confirmed"] and evidence["controller_cleanup_was_observed"]:
        evidence["resource_release_note"] = (
            "Controller cleanup is now resolved. Any resource hold during the earlier epilog is unmeasured; "
            "the reported GPU hours remain the sacct allocation totals.")
    runner.atomic_write(runner.OUT / "auxiliary_accounting.json", runner.encoded(auxiliary) + b"\n")
    evidence["auxiliary_accounting_file"] = "auxiliary_accounting.json"
    evidence["auxiliary_gpu_hours_by_stage"] = auxiliary["gpu_hours_by_stage"]
    evidence["auxiliary_accounting_final"] = auxiliary["final"]
    runner.atomic_write(runner.OUT / "accounting_sacct.txt", raw.encode())
    runner.atomic_write(runner.OUT / "accounting.json", runner.encoded(evidence) + b"\n")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    record = collect(require_complete=not args.partial)
    print(json.dumps({key: record[key] for key in (
        "final", "inference_final", "resource_release_confirmed", "controller_cleanup_pending",
        "cases_completed_by_condition", "gpu_hours_by_stage",
        "peak_allocated_gpus", "preempted_allocation_count",
        "sum_max_restart_count_per_logical_job", "duplicate_row_count")}))
