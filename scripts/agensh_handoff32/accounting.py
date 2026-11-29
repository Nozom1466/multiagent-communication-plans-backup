"""Read-only allocation accounting, including requeues and controller cleanup."""
import argparse
from collections import Counter
import datetime
import json
import re
import subprocess
import time

from common import OUT, read, sha, write

FIELDS = ("JobIDRaw", "JobID", "State", "ElapsedRaw", "AllocTRES", "Start", "End", "Submit", "ExitCode", "NodeList")
TERMINAL = {"COMPLETED", "PREEMPTED", "CANCELLED", "FAILED", "TIMEOUT", "NODE_FAIL", "OUT_OF_MEMORY", "BOOT_FAIL", "DEADLINE", "REVOKED"}


def job_records():
    rows = []
    audit_path = "audit/jobs.json" if (OUT / "audit/jobs.json").exists() else "audit_jobs.json"
    for filename, category in (("calibration_jobs.json", "calibration"), ("formal_jobs.json", "formal"),
                               ("formal_recovery_jobs.json", "formal"),
                               (audit_path, "auxiliary_audit"), ("analysis_jobs.json", "auxiliary_analysis"),
                               ("operations_jobs.json", "auxiliary_operations")):
        path = OUT / filename
        if not path.exists():
            continue
        data = read(path)
        if not isinstance(data, list):
            raise ValueError("Job registry must be a list: " + filename)
        for row in data:
            if row.get("job") is not None:
                rows.append(dict(row, category=category))
    ids = [str(row["job"]) for row in rows if re.fullmatch(r"\d+(?:_\d+)?", str(row["job"]))]
    if len(ids) != len(set(ids)):
        raise ValueError("A physical submission is registered in multiple accounting categories")
    return rows


def resources(tres):
    entries = {}
    for item in tres.split(","):
        if "=" in item:
            key, value = item.split("=", 1)
            entries[key] = value
    if "gres/gpu" in entries:
        gpus = int(entries["gres/gpu"])
    else:
        gpus = sum(int(value) for key, value in entries.items() if key.startswith("gres/gpu:"))
    return dict(gpus=gpus, cpus=int(entries.get("cpu", 0)), memory=entries.get("mem"))


def parse_sacct(text):
    result = []
    for line in text.splitlines():
        if not line.strip():
            continue
        values = line.split("|")
        if len(values) == len(FIELDS) + 1 and values[-1] == "":
            values.pop()
        if len(values) != len(FIELDS):
            raise ValueError("Unexpected sacct field count")
        record = dict(zip(FIELDS, values))
        record["elapsed_seconds"] = int(record["ElapsedRaw"] or 0)
        record["state_code"] = record["State"].split()[0].rstrip("+")
        record.update(resources(record["AllocTRES"]))
        record["recorded_GPUh"] = record["elapsed_seconds"] * record["gpus"] / 3600
        record["recorded_CPUh"] = record["elapsed_seconds"] * record["cpus"] / 3600
        result.append(record)
    return result


def submission_for(job, registry):
    parent = job.split("_", 1)[0].split(".", 1)[0]
    candidates = [row for row in registry if str(row["job"]) == parent]
    if len(candidates) != 1:
        raise ValueError("Unregistered allocation " + job)
    return candidates[0]


def recovery_registration(registry, out=OUT):
    """Do not silently omit a lost submission receipt or an observed allocation."""
    formal = {str(row["job"]) for row in registry if row["category"] == "formal"}
    calibration = {str(row["job"]) for row in registry if row["category"] == "calibration"}
    path = out / "formal_recovery_jobs.json"
    recovered = read(path) if path.exists() else []
    nonces = {row["nonce"] for row in recovered}
    unresolved = []
    for path in (out / "operations/submission_intents").glob("*.json"):
        intent = read(path)
        if intent.get("status") not in {"aborted_new_queue_entry", "aborted_changed_controller"} and intent["nonce"] not in nonces:
            unresolved.append(dict(path=str(path.relative_to(out)), logical_job=intent["logical_job"], nonce=intent["nonce"], status=intent.get("status")))
    unknown = []
    for path in (out / "logs").glob("*/execution.json"):
        launch = read(path)
        identifier = str(launch.get("array_job") or launch.get("job"))
        allowed = formal if launch["mode"] == "main" else calibration
        if identifier not in allowed:
            unknown.append(dict(path=str(path.relative_to(out)), mode=launch["mode"], submission=identifier,
                                physical_job=launch.get("job"), shard=launch["shard"]))
    manual = manual_exception_registration(registry, out)
    return dict(complete=not unresolved and not unknown and manual["complete"], unresolved_submission_intents=unresolved,
                unregistered_execution_submissions=unknown,
                manual_cleanup_exception=manual,
                rule="Every observed inference launch belongs to an original/calibration/recovery registry; unresolved submission intents forbid final accounting")


def independent_terminal_proof(state, out=OUT):
    """A failed read-only monitor stays failed; a separately reviewed proof may close its gate."""
    path = out / "operations/manual_infra_repairs/CG35-terminal-proof.json"
    if not path.exists():
        return dict(complete=False, errors=["Independent terminal proof is absent"])
    errors = []
    try:
        proof = read(path)
        if (proof.get("complete") is not True or proof.get("passed") is not True
                or proof.get("readonly") is not True or proof.get("inference_mutations") != 0):
            raise ValueError("Terminal proof is not a completed read-only pass")
        for key in ("logical_job", "physical_job", "successor", "monitor_job"):
            if str(proof.get(key)) != str(state.get(key)):
                raise ValueError("Terminal proof identity differs: " + key)
        checks = proof["checks"]
        expected = dict(deep_valid_cases=60, cached_cases_unchanged=54, partial_files_unchanged=4,
                        partial_bytes_unchanged=1117935, old_job_absent=True,
                        ops_restored=True, failed_monitor_preserved=True)
        if any(checks.get(key) != value for key, value in expected.items()):
            raise ValueError("Terminal proof lacks full cache, partial, absence or restoration checks")
        bindings = proof["bindings"]
        required = dict(transaction="operations/manual_infra_repairs/CG35-bounded-exception.json",
                        baseline="operations/resume_proofs/K2-35-before-1795953523.json",
                        recovery_registry="formal_recovery_jobs.json", operations_registry="operations_jobs.json",
                        monitor_status="operations/manual35-monitor/status.json",
                        monitor_log="slurm/manual35-monitor-11322759.out",
                        independent_audit="audit/formal/summary.json",
                        independent_statistics="analysis/independent_statistics.json",
                        accepted_auditor="audit/accepted_auditor.json")
        for key, expected_path in required.items():
            if bindings.get(key, {}).get("path") != expected_path:
                raise ValueError("Terminal proof binding path differs: " + key)
        for record in [proof["source"], *bindings.values()]:
            target = out / record["path"]
            if not target.resolve().is_relative_to(out.resolve()) or sha(target) != record["sha256"]:
                raise ValueError("Terminal proof source/evidence hash changed")
        review_path = out / "operations/manual_infra_repairs/CG35-terminal-proof-review.json"
        review = read(review_path)
        if (review.get("passed") is not True or review.get("proof_sha256") != sha(path)
                or review.get("proof_source_sha256") != proof["source"]["sha256"]):
            raise ValueError("Terminal proof has no matching independent review")
        failed = proof["failed_monitor_accounting"]
        if (str(failed.get("job")) != "11322759" or failed.get("state") != "FAILED"
                or failed.get("exit_code") != "1:0" or failed.get("gpus") != 0
                or failed.get("cpus") != 1 or failed.get("elapsed_seconds") != 494):
            raise ValueError("Original failed CPU monitor cost is not preserved")
        audit = read(out / required["independent_audit"])
        stats = read(out / required["independent_statistics"])
        accepted = read(out / required["accepted_auditor"])
        accepted_sha = sha(out / required["accepted_auditor"])
        source = accepted["accepted_audit_source_sha256"]
        if accepted.get("regressions_passed") is not True or accepted.get("release_blocked"):
            raise ValueError("Accepted auditor pointer is blocked or lacks passed regressions")
        if (audit.get("complete") is not True or audit.get("passed") is not True
                or audit.get("audited_cases") != 3600 or audit.get("expected_cases") != 3600
                or audit.get("missing") != 0 or audit.get("regression_tests_passed") is not True
                or audit.get("workers_ended") != 115200
                or audit.get("final_raw_hash_revalidation") is not True or audit.get("errors")
                or audit.get("audit_source_sha256") != source):
            raise ValueError("Full accepted 3600-case audit is not complete")
        if (stats.get("complete") is not True or stats.get("passed") is not True
                or stats.get("formal_episodes") != 3600
                or stats.get("accepted_auditor_pointer_sha256") != accepted_sha
                or stats.get("accepted_audit_source_sha256") != source
                or stats.get("independent_audit_sha256") != sha(out / required["independent_audit"])):
            raise ValueError("Independent full-study statistics are not bound to the final audit")
    except (KeyError, TypeError, ValueError, OSError) as exc:
        errors.append(str(exc))
    return dict(complete=not errors, errors=errors, proof_sha256=sha(path),
                disposition="Failed monitor retained; separate reviewed terminal proof closes completion only",
                failed_monitor_still_failed=True, auxiliary_resource_release_checked_separately=True)


def manual_exception_registration(registry, out=OUT):
    """An unknown auxiliary acknowledgement must not vanish from final costs."""
    path = out / "operations/manual_infra_repairs/CG35-bounded-exception.json"
    if not path.exists():
        return dict(used=False, complete=True)
    state = read(path)
    errors = []
    commands = state.get("commands", {})
    if not commands:
        return dict(used=True, complete=True, disposition="preflight_only_no_external_mutation", transaction_sha256=sha(path))
    if not any(name in commands for name in ("cancel_old", "submit_successor", "submit_monitor")):
        complete = bool(state.get("ops_resume_confirmed") and not state.get("ops_resume_alert"))
        return dict(used=True, complete=complete, disposition="maintenance_only_no_inference_mutation",
                    transaction_sha256=sha(path), errors=[] if complete else ["Owned operations hold remains unresolved"])
    if (state.get("logical_job") != "11317077_35" or state.get("physical_job") != "11319006"
            or state.get("ops_job") != "11319148"):
        errors.append("Manual exception identity differs")
    if state.get("phase") != "successor_released_under_read_only_monitor":
        errors.append("Manual exception release is unresolved")
    if not state.get("ops_resume_confirmed") or state.get("ops_resume_alert"):
        errors.append("Owned operations watcher resume is unresolved")
    if state.get("monitor_release_unresolved"):
        errors.append("Read-only monitor release is unresolved")
    recovery_path = out / "formal_recovery_jobs.json"
    recovered = read(recovery_path) if recovery_path.exists() else []
    matches = [row for row in recovered if row.get("nonce") == state.get("nonce")]
    if (len(matches) != 1 or matches[0].get("logical_job") != "11317077_35"
            or str(matches[0].get("job")) + "_35" != state.get("successor")):
        errors.append("Exact successor nonce/registry is unresolved")
    monitor = str(state.get("monitor_job", ""))
    rows = [row for row in registry if str(row.get("job")) == monitor and row.get("category") == "auxiliary_operations"]
    digest = state.get("helper_sha256", "")
    source = out / "operations/source" / digest / "handoff35_cleanup_exception.py"
    if not source.is_file() or sha(source) != digest:
        errors.append("Executed manual helper source is not archived with matching bytes")
    if (len(rows) != 1 or rows[0].get("mode") != "read_only_manual_cleanup_exception_monitor"
            or rows[0].get("gpus") != 0 or rows[0].get("source_sha256") != {"helper": digest}):
        errors.append("Read-only CPU monitor acknowledgement/registration is unresolved")
    status_path = out / "operations/manual35-monitor/status.json"
    status = read(status_path) if status_path.exists() else {}
    monitor_complete = not (str(status.get("job")) != monitor or status.get("completed") != 60 or status.get("expected") != 60
            or status.get("complete") is not True or status.get("alerts") or status.get("readonly") is not True
            or status.get("inference_mutations") != 0 or status.get("helper_sha256") != digest)
    terminal = None
    if not monitor_complete:
        terminal = independent_terminal_proof(state, out)
        if not terminal["complete"]:
            errors.append("Read-only monitor has not certified all60 deeply valid cases; independent terminal proof is incomplete")
    return dict(used=True, complete=not errors, errors=errors, transaction_sha256=sha(path),
                helper_sha256=digest, successor=state.get("successor"), monitor_job=monitor,
                monitor_status_sha256=sha(status_path) if status_path.exists() else None,
                monitor_completed=monitor_complete, independent_terminal_proof=terminal,
                auxiliary_resource_release_checked_separately=True)


def collect(final=False):
    records = job_records()
    registered = [row for row in records if re.fullmatch(r"\d+(?:_\d+)?", str(row["job"]))]
    existing_sessions = [row for row in records if row not in registered]
    registration = recovery_registration(registered)
    write(OUT / "accounting/recovery_registration.json", registration)
    if final and not registration["complete"]:
        raise ValueError("Final accounting refuses unresolved submissions, unregistered raw launch arrays, or an unresolved manual cleanup exception; inspect accounting/recovery_registration.json")
    if not registered:
        raise ValueError("No registered A jobs")
    ids = ",".join(str(row["job"]) for row in registered)
    command = ["sacct", "--duplicates", "-X", "-n", "-P", "-j", ids, "-o", ",".join(FIELDS)]
    raw = subprocess.check_output(command, text=True)
    queue_text = subprocess.check_output(["squeue", "-h", "-j", ids, "-o", "%i|%T|%M|%R"], text=True)
    now = time.time()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S")
    snapshot = OUT / "accounting/snapshots" / (stamp + ".json")
    write(snapshot, dict(at=now, command=command, sacct=raw, queue=queue_text))
    queue = []
    for line in queue_text.splitlines():
        job, state, elapsed, location = line.split("|", 3)
        queue.append(dict(job=job, state=state, elapsed=elapsed, location=location,
                          category=submission_for(job, registered)["category"]))
    history_path = OUT / "accounting/controller_cleanup_history.json"
    history = read(history_path) if history_path.exists() else {}
    for item in queue:
        if item["state"] != "COMPLETING":
            continue
        key = item["job"]
        record = history.setdefault(key, dict(first_observed=now, category=item["category"], location=item["location"], observations=[]))
        record["last_observed"] = now
        record["observations"].append(dict(at=now, snapshot=str(snapshot.relative_to(OUT))))
        record["resource_release_confirmed"] = False
    active_ids = {item["job"] for item in queue}
    for job, record in history.items():
        if job not in active_ids and not record.get("resource_release_confirmed"):
            record["resource_release_confirmed"] = True
            record["first_absent_from_queue"] = now
    write(history_path, history)
    allocations = []
    for row in parse_sacct(raw):
        registered_job = submission_for(row["JobID"], registered)
        row["category"] = registered_job["category"]
        row["submission"] = str(registered_job["job"])
        # Pending array placeholders have no resource allocation; retain them as
        # scheduler evidence, but their zero allocation contributes zero hours.
        row["allocated"] = row["Start"] not in {"", "Unknown", "None", "N/A"} and bool(row["cpus"] or row["gpus"])
        allocations.append(row)
    unique = {}
    for row in allocations:
        key = row["JobIDRaw"], row["Start"], row["Submit"]
        if key in unique and row != unique[key]:
            raise ValueError("Contradictory allocation rows in one sacct snapshot")
        unique[key] = row
    allocations = list(unique.values())
    by_category = {}
    for category in ("calibration", "formal", "auxiliary_audit", "auxiliary_analysis", "auxiliary_operations"):
        rows = [row for row in allocations if row["category"] == category and row["allocated"]]
        by_category[category] = dict(allocations=len(rows), state_counts=dict(Counter(row["state_code"] for row in rows)),
            recorded_GPUh=sum(row["recorded_GPUh"] for row in rows), recorded_CPUh=sum(row["recorded_CPUh"] for row in rows),
            preempted_allocations=sum(row["state_code"] == "PREEMPTED" for row in rows))
    audited = OUT / "audit/formal/summary.json"
    scientific_complete = False
    if audited.exists():
        report = read(audited)
        scientific_complete = bool(report.get("complete") and report.get("passed") and report.get("audited_cases") == 3600 and not report.get("errors"))
    active_inference = [row for row in queue if row["category"] in {"calibration", "formal"}]
    actual_payload_active = [row for row in active_inference if row["state"] != "COMPLETING"]
    cleanup_proofs = []
    for row in active_inference:
        if row["state"] != "COMPLETING":
            continue
        step_command = ["sacct", "--duplicates", "-n", "-P", "-j", row["job"], "-o", "JobID,State,ExitCode"]
        steps = subprocess.check_output(step_command, text=True)
        batch_states = [fields[1].split()[0].rstrip("+") for fields in (line.split("|") for line in steps.splitlines())
                        if len(fields) >= 3 and fields[0].endswith(".batch")]
        terminal_batch = bool(batch_states) and all(state in TERMINAL for state in batch_states)
        raw_controller = subprocess.run(["scontrol", "show", "job", row["job"], "--oneliner"], text=True, capture_output=True)
        proof = dict(job=row["job"], all_registered_cases_independently_complete=scientific_complete,
                     batch_step_terminal=terminal_batch, sacct_steps=steps,
                     controller_returncode=raw_controller.returncode, controller=raw_controller.stdout,
                     controller_stderr=raw_controller.stderr, resource_release_confirmed=False)
        proof["payload_complete_cleanup_only"] = scientific_complete and terminal_batch
        cleanup_proofs.append(proof)
        if not proof["payload_complete_cleanup_only"]:
            actual_payload_active.append(row)
    if final and (not scientific_complete or actual_payload_active):
        raise ValueError("Final accounting requires all3600 independently accepted cases and no running/pending inference payload")
    summary = dict(at=now, requested_final=final, inference_payload_complete=scientific_complete and not actual_payload_active,
        recovery_registration_complete=registration["complete"], recovery_registration=registration,
        inference_resource_release_confirmed=not active_inference,
        controller_cleanup_pending=cleanup_proofs,
        auxiliary_resource_release_confirmed=not [row for row in queue if row["category"].startswith("auxiliary")],
        categories=by_category, inference_recorded_GPUh=sum(by_category[key]["recorded_GPUh"] for key in ("calibration", "formal")),
        queue=queue, allocation_records=len(allocations), registry=registered, existing_session_audits=existing_sessions,
        note="Recorded Slurm elapsed×allocated resources, retaining PREEMPTED attempts. Historical or current COMPLETING cleanup may hold resources beyond recorded elapsed; such unmeasured holds are not silently included in recordedGPUh. Auxiliary allocations are reported separately.",
        historical_cleanup_jobs=sorted(history), freeze_sha256=sha(OUT / "freeze.json"))
    write(OUT / "accounting/allocations.json", allocations)
    write(OUT / "accounting/summary.json", summary)
    print(json.dumps({key: summary[key] for key in ("inference_payload_complete", "inference_resource_release_confirmed", "inference_recorded_GPUh", "allocation_records")}), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--final", action="store_true")
    arguments = parser.parse_args()
    collect(arguments.final)
