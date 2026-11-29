"""Durable, conservative Slurm recovery for the registered A arrays only.

This is infrastructure supervision, outside the immutable scientific runtime.
No outcomes determine retries: completed cases are retained by the frozen runner.
"""
import argparse
import fcntl
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
import uuid

from common import OUT, ROOT, read, sha, write
from run import completed, fingerprint
import operations_recovery as recovery

FREEZE = "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"
ARRAYS = {"11317074": 4, "11317075": 3, "11317076": 1, "11317077": 2}
SAFE_RETRY = {"TIMEOUT", "NODE_FAIL", "PREEMPTED"}
TERMINAL = SAFE_RETRY | {"COMPLETED", "CANCELLED", "FAILED", "OUT_OF_MEMORY", "BOOT_FAIL", "DEADLINE", "REVOKED"}
FIELDS = ("JobID", "JobIDRaw", "State", "ExitCode", "Start", "End", "Submit", "NodeList")
POLL_SECONDS = 120
MAX_RETRIES = 3
HOME = OUT / "operations"
MUTATION = threading.Lock()


def command(argv):
    result = subprocess.run(argv, text=True, capture_output=True, timeout=45)
    return dict(at=time.time(), command=argv, returncode=result.returncode,
                stdout=result.stdout, stderr=result.stderr)


def checked(argv):
    record = command(argv)
    if record["returncode"]:
        raise RuntimeError(str(record))
    return record


def fields(text):
    return dict(re.findall(r"(?:^|\s)([A-Za-z][A-Za-z0-9_:/]*)=([^\s]+)", text))


def seconds_left(value):
    if value in {"UNLIMITED", "N/A", "NOT_SET", "INVALID"}:
        return None
    days, clock = (value.split("-", 1) if "-" in value else ("0", value))
    parts = [int(item) for item in clock.split(":")]
    if len(parts) == 2:
        hours, minutes, seconds = 0, *parts
    elif len(parts) == 3:
        hours, minutes, seconds = parts
    else:
        raise ValueError("Unexpected Slurm time-left value")
    return int(days) * 86400 + hours * 3600 + minutes * 60 + seconds


def registered():
    if sha(OUT / "freeze.json") != FREEZE:
        raise ValueError("Unexpected A freeze")
    freeze = read(OUT / "freeze.json")
    source, files = fingerprint()
    if source != freeze["source"] or files != freeze["files"]:
        raise ValueError("Scientific source differs from immutable freeze")
    ledger = read(OUT / "formal_jobs.json")
    if {str(row["job"]): row["K"] for row in ledger} != ARRAYS or len(ledger) != 4:
        raise ValueError("Formal array allowlist changed")
    cases = read(OUT / "manifest.json")["cases"]
    targets = {}
    for row in ledger:
        if row["freeze"] != FREEZE or row["cpus"] != 16 or row["memory_gib"] != 160:
            raise ValueError("Registered resources or freeze differ")
        for shard in row["shards"]:
            group = [case for case in cases if case["shard"] == shard]
            if len(group) != 60 or any(len(case["models"]) != row["K"] for case in group):
                raise ValueError("Shard composition differs")
            logical = f'{row["job"]}_{shard}'
            targets[logical] = dict(array=str(row["job"]), original_array=str(row["job"]), logical_job=logical,
                registered_command=row["command"], original_command=row["command"], shard=shard, K=row["K"], cases=group)
    if len(targets) != 60 or sum(len(row["cases"]) for row in targets.values()) != 3600:
        raise ValueError("Incomplete formal manifest coverage")
    for row in recovery.ledger():
        original = targets.get(row["logical_job"])
        if (original is None or row["original_array"] != original["array"] or row["shard"] != original["shard"]
                or row["K"] != original["K"] or row["freeze"] != FREEZE or row["source"] != source
                or type(row.get("initial_hold", False)) is not bool
                or row["command"] != recovery.template(original["original_command"], row["shard"], row["nonce"],
                                                       initial_hold=row.get("initial_hold", False))
                or not re.fullmatch(r"\d+", row["job"])):
            raise ValueError("Recovery ledger differs from the original immutable logical shard")
        physical = f'{row["job"]}_{row["shard"]}'
        if physical in targets:
            raise ValueError("Duplicate recovery physical job")
        targets[physical] = dict(original, array=row["job"], registered_command=row["command"])
    return targets, source


def identity(control, target=None, own_job=None, own_registration=None):
    info = fields(control)
    if info.get("UserId", "").split("(")[-1].rstrip(")") != str(os.getuid()):
        raise ValueError("Foreign Slurm owner")
    if info.get("Account") != "cx" or info.get("WorkDir") != str(ROOT):
        raise ValueError("Unexpected Slurm account or working directory")
    if own_job is not None:
        if own_registration is None or str(own_registration.get("job")) != str(own_job):
            raise ValueError("Self-requeue requires the exact registered auxiliary job")
        resources = own_registration.get("resources", {})
        placement = resources.get("partition"), resources.get("qos")
        if (placement not in {("preempt", "preempt_cpu_qos"), ("brisket", "brisket_qos")}
                or resources.get("cpus") != 1 or resources.get("memory_gib") != 4 or resources.get("gpus") != 0):
            raise ValueError("Unexpected registered auxiliary resources")
        requested = dict(item.split("=", 1) for item in info.get("ReqTRES", "").split(",") if "=" in item)
        if (info.get("JobId") != str(own_job) or info.get("JobName") != "handoff-ops-watch"
                or info.get("JobState") != "RUNNING"
                or (info.get("Partition"), info.get("QOS")) != placement
                or requested.get("cpu") != "1" or requested.get("mem") not in {"4G", "4096M"}
                or info.get("CPUs/Task") != "1"
                or any(key.startswith("gres/gpu") and value != "0" for key, value in requested.items())
                or info.get("Command") != str(ROOT / "scripts/agensh_handoff32/operations_worker.sh")):
            raise ValueError("Refusing self-requeue outside the registered operations job")
        return info
    if target is None:
        raise ValueError("An explicit allowlisted target is required")
    if (info.get("Partition") != "preempt"
            or info.get("ArrayJobId") != target["array"] or info.get("ArrayTaskId") != str(target["shard"])
            or info.get("JobName") != f'handoff32-k{target["K"]}' or info.get("QOS") != "preempt_qos"
            or info.get("Command") != str(ROOT / "scripts/agensh_handoff32/worker.sh")
            or info.get("CPUs/Task") != "16" or info.get("MinMemoryNode") not in {None, "160G"}):
        raise ValueError("Formal Slurm identity differs from the registered shard")
    gres = info.get("TresPerNode", "").lower()
    if gres != f'gres/gpu:l40s:{target["K"]}':
        raise ValueError("Formal GPU type or count differs")
    # Slurm may display MinMemoryTRES instead of MinMemoryNode; ReqTRES always
    # contains the full host request and avoids confusing mem-per-GPU metadata.
    tres = dict(item.split("=", 1) for item in info.get("ReqTRES", "").split(",") if "=" in item)
    if tres.get("cpu") != "16" or tres.get("mem") not in {"160G", "163840M"}:
        raise ValueError("Formal host request differs")
    return info


def parse_allocations(text, targets):
    rows = []
    for line in text.splitlines():
        values = line.split("|")
        if len(values) == len(FIELDS) + 1 and not values[-1]:
            values.pop()
        if len(values) != len(FIELDS):
            raise ValueError("Unexpected sacct record")
        row = dict(zip(FIELDS, values))
        if row["JobID"] not in targets:  # unallocated array placeholders
            if "_[" in row["JobID"] and row["JobID"].split("_", 1)[0] in {job.split("_", 1)[0] for job in targets}:
                continue
            raise ValueError("Unregistered sacct job")
        row["state"] = row["State"].split()[0].rstrip("+")
        rows.append(row)
    return rows


def retry_decision(state, queued, missing, previous_attempts, same_failure_seen_at, now):
    if not missing:
        return "completed_cases_retained"
    if queued:
        return "already_queued_or_running"
    if state not in SAFE_RETRY:
        return "manual_diagnosis_required"
    if previous_attempts >= MAX_RETRIES:
        return "retry_limit_manual_diagnosis"
    delay = min(1800, 120 * (2 ** previous_attempts))
    if now - same_failure_seen_at < delay:
        return "infrastructure_backoff"
    return "requeue_incomplete_infrastructure_failure"


def case_evidence(target, source, deep=False):
    done, missing = {}, []
    for case in target["cases"]:
        home = OUT / "main" / case["id"]
        valid = completed(home, source, FREEZE, deep=deep)
        if (home / "DONE.json").exists() and not valid:
            raise ValueError("Invalid existing marker: " + case["id"])
        if valid:
            done[case["id"]] = sha(home / "DONE.json")
        else:
            missing.append(case["id"])
    return dict(completed_markers=done, missing_cases=missing)


def snapshot(targets):
    ids = ",".join(sorted({job.split("_", 1)[0] for job in targets}))
    queue = checked(["squeue", "-r", "-h", "-j", ids, "-o", "%i|%T|%M|%R"])
    queued = {}
    for line in queue["stdout"].splitlines():
        job, state, elapsed, location = line.split("|", 3)
        if job not in targets:
            raise ValueError("Unregistered queue entry")
        queued[job] = dict(state=state, elapsed=elapsed, location=location)
    receipt = checked(["sacct", "--duplicates", "-X", "-n", "-P", "-j", ids, "-o", ",".join(FIELDS)])
    allocations = parse_allocations(receipt["stdout"], targets)
    return dict(at=time.time(), queue_receipt=queue, sacct_receipt=receipt, queued=queued, allocations=allocations)


def self_deadline(job, own_registration):
    control = checked(["scontrol", "show", "job", str(job), "--oneliner"])
    identity(control["stdout"], own_job=job, own_registration=own_registration)
    left = checked(["squeue", "-h", "-j", str(job), "-o", "%L"])
    seconds = seconds_left(left["stdout"].strip())
    if seconds is not None and seconds <= 300:
        acquired = MUTATION.acquire(timeout=1)
        if not acquired and seconds > 120:
            return False
        try:
            return deadline_requeue(job, control, left, seconds, acquired)
        finally:
            if acquired:
                MUTATION.release()
    return False


def deadline_requeue(job, control, left, seconds, acquired):
    record = dict(at=time.time(), reason="operations_watcher_before_walltime", controller=control,
                  remaining_seconds=seconds, time_left_receipt=left,
                  mutation_lock_acquired=acquired, command=["scontrol", "requeue", str(job)])
    token = str(time.time_ns())

    def persist(data, phase):
        # Separate immutable phase files prevent an asynchronously delayed intent
        # copy from overwriting a command result. Local bytes are fsynced first.
        path = HOME / "self_requeues" / f'{token}-{phase}.json'
        local = Path(tempfile.gettempdir()) / f'handoff-operations-{os.getuid()}-{job}' / path.name
        write(local, dict(data, phase=phase))
        copier = threading.Thread(target=write, args=(path, dict(data, phase=phase)), daemon=True)
        copier.start(); copier.join(timeout=2)
        print(dict(deadline_receipt_local=str(local), deadline_receipt_shared=str(path), shared_copy_pending=copier.is_alive()), flush=True)

    persist(record, "intent")
    record["requeue_receipt"] = command(record["command"])
    persist(record, "result")
    if record["requeue_receipt"]["returncode"]:
        raise RuntimeError("Operations self-requeue failed")
    return True


def deadline_guard(job, stop, own_registration):
    """Independent of source verification, hashes and all scheduler-error sleeps."""
    while not stop.is_set():
        try:
            if self_deadline(job, own_registration):
                stop.set()
                return
        except Exception as error:
            print(dict(deadline_guard_error=repr(error), at=time.time()), flush=True)
        stop.wait(20)


def auxiliary_health():
    """Report dependency failures; never remove prerequisites or add a writer."""
    rows = [row for row in read(OUT / "audit/jobs.json")
            if row.get("mode") == "formal_incremental_and_final_watcher" and re.fullmatch(r"\d+", str(row.get("job", "")))]
    rows += read(OUT / "analysis_jobs.json")
    ids = ",".join(str(row["job"]) for row in rows)
    queue = checked(["squeue", "-h", "-j", ids, "-o", "%i|%T|%R"])
    history = checked(["sacct", "--duplicates", "-X", "-n", "-P", "-j", ids,
                       "-o", "JobID,State,ExitCode,Submit,Start,End"])
    active, alerts = {}, []
    for line in queue["stdout"].splitlines():
        job, state, reason = line.split("|", 2)
        active[job] = dict(state=state, reason=reason)
        if "DependencyNeverSatisfied" in reason:
            alerts.append(dict(job=job, reason=reason, action="Requires explicit gate-aware dependency repair; never blindly remove prerequisites"))
    latest = {}
    for line in history["stdout"].splitlines():
        values = line.split("|")
        if len(values) == 7 and not values[-1]: values.pop()
        if len(values) != 6: raise ValueError("Unexpected auxiliary accounting record")
        job, state, code, submit, start, end = values
        item = dict(job=job, state=state.split()[0].rstrip("+"), code=code, submit=submit, start=start, end=end)
        if job not in latest or (submit, start, end) > (latest[job]["submit"], latest[job]["start"], latest[job]["end"]):
            latest[job] = item
    for job, item in latest.items():
        if job not in active and item["state"] in TERMINAL - {"COMPLETED"}:
            alerts.append(dict(item, action="Registered auxiliary terminal failure; diagnose and coordinate a successor before dependency repair"))
    audit_path = OUT / "audit/formal/summary.json"
    stats_path = OUT / "analysis/independent_statistics.json"
    audit = read(audit_path) if audit_path.exists() else {}
    stats = read(stats_path) if stats_path.exists() else {}
    full = bool(audit.get("complete") and audit.get("passed") and audit.get("audited_cases") == 3600
                and audit.get("final_raw_hash_revalidation") and stats.get("passed") and stats.get("complete")
                and stats.get("formal_episodes") == 3600)
    return dict(queue_receipt=queue, accounting_receipt=history, latest=latest, alerts=alerts,
                independent_gates_complete=full, resource_release_confirmed=not active,
                finished=full and not active and not alerts)


def attempt_history(state, logical_job):
    """Durable nonce intents reserve retries even if the state update was lost."""
    aborted = {"aborted_new_queue_entry", "aborted_changed_controller"}
    records, unresolved = {}, []
    for action in state["actions"]:
        if action.get("logical_job", action["job"]) != logical_job:
            continue
        path = OUT / action["receipt"]
        receipt = read(path) if path.exists() else {}
        if receipt.get("status") not in aborted:
            records[str(path)] = action
    known_nonces = {row["nonce"] for row in recovery.ledger()}
    for path in (HOME / "submission_intents").glob("*.json"):
        intent = read(path)
        if intent["logical_job"] != logical_job or intent.get("status") in aborted:
            continue
        records[str(path)] = dict(job=intent["parent_physical_job"], logical_job=logical_job,
                                  signature=intent["signature"], kind="submit", receipt=str(path.relative_to(OUT)))
        if intent["nonce"] not in known_nonces:
            unresolved.append(dict(nonce=intent["nonce"], status=intent.get("status"), receipt=str(path.relative_to(OUT))))
    return list(records.values()), unresolved


def enforce_pending_exclusions(targets, queued, mutate):
    policy = recovery.exclusion_policy()
    rows = []
    for job, state in queued.items():
        if state["state"] != "PENDING":
            continue
        before = command(["scontrol", "show", "job", job, "--oneliner"])
        if before["returncode"]:
            continue  # A scheduler transition is rechecked next cycle.
        info = identity(before["stdout"], target=targets[job])
        if info.get("JobState") != "PENDING" or set(policy["nodes"]).issubset(recovery.expanded_exclusions(info, command)):
            continue
        exclusions = sorted(set(policy["nodes"]) | recovery.expanded_exclusions(info, command))
        row = dict(job=job, at=time.time(), before=before, policy=policy,
                   command=["scontrol", "update", "JobId=" + job, "ExcNodeList=" + ",".join(exclusions)])
        rows.append(row)
        if not mutate:
            row["dry_run"] = True
            continue
        path = HOME / "node_exclusions" / f'pending-{time.time_ns()}.json'
        write(path, row)
        row["receipt"] = command(row["command"])
        row["after"] = command(["scontrol", "show", "job", job, "--oneliner"])
        row["confirmed"] = (not row["after"]["returncode"] and set(policy["nodes"]).issubset(
            recovery.expanded_exclusions(fields(row["after"]["stdout"]), command)))
        row["limitation"] = "Slurm rejects running-job exclusions; an automatic preempt/reschedule may beat the polling interval"
        write(path, row)
    return rows


def release_case_gate(target, source, targets):
    proof = case_evidence(target, source, deep=True)
    current_source, files = fingerprint()
    if current_source != source or files != read(OUT / "freeze.json")["files"]:
        raise ValueError("Scientific source changed before held recovery release")
    physical = {job for job, row in targets.items() if row["logical_job"] == target["logical_job"]}
    own = f'{target["array"]}_{target["shard"]}'
    reply = checked(["squeue", "-r", "-h", "-j", ",".join(sorted(physical)), "-o", "%i|%T"])
    others = [line for line in reply["stdout"].splitlines() if line.split("|", 1)[0] != own]
    return dict(proof, source=source, release_queue_receipt=reply, other_physical_queue=others,
                release_permitted=not others)


def cycle(targets, source, mutate=False, placement_alerts=None):
    now = time.time()
    state_path = HOME / "recovery_state.json"
    state = read(state_path) if state_path.exists() else dict(failures={}, actions=[])
    snap = snapshot(targets)
    placement_updates = enforce_pending_exclusions(targets, snap["queued"], mutate)
    logical = {target.get("logical_job", job): target for job, target in targets.items()}
    evidence = {key: case_evidence(target, source) for key, target in logical.items()}
    complete = sum(len(item["completed_markers"]) for item in evidence.values())
    alerts, actions = list(placement_alerts or []), []
    for key, logical_target in logical.items():
        physical = {job for job, target in targets.items() if target.get("logical_job", job) == key}
        rows = [row for row in snap["allocations"] if row["JobID"] in physical]
        if not evidence[key]["missing_cases"] or physical.intersection(snap["queued"]):
            continue
        if not rows or physical.difference(row["JobID"] for row in rows):
            alerts.append(dict(logical_job=key, decision="missing_accounting_identity_manual_diagnosis"))
            continue
        latest = max(rows, key=lambda row: (row["Submit"], row["Start"], row["End"]))
        job = latest["JobID"]
        target = targets[job]
        signature = "|".join(latest[key] for key in ("JobID", "Start", "End", "State", "ExitCode"))
        failure = state["failures"].setdefault(signature, dict(first_observed=now, allocation=latest))
        previous, unresolved = attempt_history(state, key)
        if unresolved:
            alerts.append(dict(job=job, logical_job=key, decision="unresolved_submission_intent_no_mutation",
                               unresolved=unresolved, reserved_attempts=len(previous)))
            continue
        decision = retry_decision(latest["state"], False, evidence[key]["missing_cases"], len(previous), failure["first_observed"], now)
        report = dict(job=job, logical_job=key, decision=decision, allocation=latest, missing=len(evidence[key]["missing_cases"]), previous_retry_commands=len(previous))
        if decision != "requeue_incomplete_infrastructure_failure":
            alerts.append(report)
            continue
        if any(item["signature"] == signature for item in previous):
            alerts.append(dict(report, decision="same_allocation_already_requeued_manual_if_not_visible"))
            continue
        if not mutate:
            actions.append(dict(report, dry_run=True))
            continue
        control = command(["scontrol", "show", "job", job, "--oneliner"])
        aged = bool(control["returncode"])
        full_proof = None
        if aged:
            if not re.search(r"not found|invalid job id", control["stdout"] + control["stderr"], re.IGNORECASE):
                alerts.append(dict(report, decision="controller_error_not_proven_aged", controller=control))
                continue
            full_proof = checked(["sacct", "--duplicates", "-X", "-n", "-P", "-j", job, "-o", ",".join(recovery.FIELDS)])
            full_rows = [row for row in recovery.parse(full_proof["stdout"]) if row["JobID"] == job
                         and row["Start"] == latest["Start"] and row["End"] == latest["End"]]
            if len(full_rows) != 1:
                alerts.append(dict(report, decision="ambiguous_full_accounting_identity", proof=full_proof))
                continue
            recovery.validate(full_rows[0], target)
        else:
            try:
                info = identity(control["stdout"], target=target)
            except ValueError as error:
                alerts.append(dict(report, decision="controller_identity_mismatch_manual_diagnosis", error=str(error), controller=control))
                continue
            if info.get("JobState") not in SAFE_RETRY:
                alerts.append(dict(report, decision="controller_changed_no_mutation", controller=control))
                continue
        # Complete raw hashes before asking the frozen runner to resume; malformed
        # or mismatched existing evidence is a diagnosis, never a rerun criterion.
        proof = case_evidence(target, source, deep=True)
        if not proof["missing_cases"]:
            continue
        source_now, files_now = fingerprint()
        freeze = read(OUT / "freeze.json")
        if source_now != source or files_now != freeze["files"]:
            raise ValueError("Scientific source changed before mutation")
        # Re-check queue immediately before mutation to avoid fighting automatic
        # Slurm preemption recovery. The persistent watcher lock covers duplicates.
        recheck = checked(["squeue", "-r", "-h", "-j", ",".join(sorted(physical)), "-o", "%i|%T"])
        if recheck["stdout"].strip():
            alerts.append(dict(report, decision="automatic_requeue_won_race", queue_receipt=recheck))
            continue
        action = dict(at=time.time(), job=job, logical_job=key, signature=signature, reason=latest["state"], controller=control,
                      proof=proof, queue_recheck=recheck, freeze=FREEZE, source=source,
                      policy="Frozen recover skips valid completed cases and preserves every incomplete attempt")
        if aged:
            nonce = uuid.uuid4().hex
            placement = recovery.exclusion_policy()
            action.update(prepared_at=time.time(), status="prepared", nonce=nonce, original_array=target["original_array"],
                          shard=target["shard"], K=target["K"], parent_physical_job=job, accounting_identity=full_proof,
                          initial_hold=True, scheduling_exclusions=placement["nodes"], exclusion_policy_sha256=placement["policy_sha256"],
                          command=recovery.template(target["original_command"], target["shard"], nonce, initial_hold=True))
            action_path = HOME / "submission_intents" / (nonce + ".json")
        else:
            action_path = HOME / "requeues" / f'{time.time_ns()}-{job}.json'
        write(action_path, action)
        # Intent is durable before the external mutation. A crash here requires
        # manual inspection, rather than silently issuing the same command twice.
        state["actions"].append(dict(job=job, logical_job=key, signature=signature, at=action["at"],
                                     kind="submit" if aged else "requeue", receipt=str(action_path.relative_to(OUT))))
        write(state_path, state)
        # Both locks cover the final recheck and command; Slurm itself offers no
        # conditional-requeue primitive, so a tiny controller race remains.
        lock_path = HOME / "logical_locks" / key
        lock_path.parent.mkdir(exist_ok=True)
        with lock_path.open("a+b") as shard_lock, MUTATION:
            fcntl.flock(shard_lock, fcntl.LOCK_EX)
            final_queue = checked(["squeue", "-r", "-h", "-j", ",".join(sorted(physical)), "-o", "%i|%T"])
            action["final_queue"] = final_queue
            if final_queue["stdout"].strip():
                action["status"] = "aborted_new_queue_entry"
                write(action_path, action)
                alerts.append(dict(report, decision="automatic_requeue_won_final_race"))
                continue
            if not aged:
                final_control = checked(["scontrol", "show", "job", job, "--oneliner"])
                action["final_controller"] = final_control
                if identity(final_control["stdout"], target=target).get("JobState") not in SAFE_RETRY:
                    action["status"] = "aborted_changed_controller"
                    write(action_path, action)
                    continue
            action["status"] = "submission_unknown" if aged else "requeue_command_started"
            write(action_path, action)
            try:
                receipt = command(action["command"] if aged else ["scontrol", "requeue", job])
            except subprocess.TimeoutExpired as error:
                action["command_timeout"] = repr(error)
                write(action_path, action)
                alerts.append(dict(report, decision="uncertain_external_mutation_no_blind_retry"))
                continue
            action["submission_receipt" if aged else "requeue_receipt"] = receipt
            write(action_path, action)
            if aged:
                action["reconciliation"] = recovery.reconcile(action, command)
                action["status"] = action["reconciliation"]["status"]
        write(action_path, action)
        actions.append(dict(report, receipt=str(action_path.relative_to(OUT)), returncode=receipt["returncode"]))
    write(state_path, state)
    active = {job: info for job, info in snap["queued"].items() if info["state"] != "COMPLETING"}
    report = dict(at=now, complete_cases=complete, expected_cases=3600, completed_shards=sum(not row["missing_cases"] for row in evidence.values()),
                  queue=snap["queued"], alerts=alerts, actions=actions, mutation_enabled=mutate,
                  scheduling_exclusion_updates=placement_updates,
                  payload_complete=complete == 3600 and not active,
                  resource_release_confirmed=not snap["queued"], freeze=FREEZE,
                  scientific_outcomes_not_consulted=True)
    write(HOME / "snapshots" / f'{int(now)}.json', dict(report, scheduler=snap))
    write(HOME / "status.json", report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Read-only one-cycle diagnostic; never requeue")
    args = parser.parse_args()
    job = os.environ.get("SLURM_JOB_ID")
    stop = threading.Event()
    if not args.once:
        if not job or not re.fullmatch(r"\d+", job):
            raise ValueError("Mutation requires the explicitly registered Slurm operations watcher")
    HOME.mkdir(exist_ok=True)
    if not args.once:
        ledger = read(OUT / "operations_jobs.json")
        selected = [row for row in ledger if str(row.get("job")) == job]
        if len(selected) != 1 or selected[0].get("freeze") != FREEZE:
            raise ValueError("Operations watcher job is not registered")
        identity(checked(["scontrol", "show", "job", job, "--oneliner"])["stdout"], own_job=job, own_registration=selected[0])
    source_files = {name: sha(Path(__file__).with_name(name)) for name in ("operations_watch.py", "operations_worker.sh", "operations_recovery.py")}
    if not args.once and selected[0].get("source_sha256") != source_files:
        raise ValueError("Operations source differs from the submitted registration")
    if not args.once:
        # Cache the validated registration in memory: deadline protection must
        # not depend on another potentially blocked shared-filesystem read.
        threading.Thread(target=deadline_guard, args=(job, stop, selected[0]), daemon=True).start()
    with (HOME / "dispatcher.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Operations dispatcher already active", flush=True)
            return
        if not (OUT / "formal_recovery_jobs.json").exists():
            write(OUT / "formal_recovery_jobs.json", [])
        scheduler_failures = 0
        while not stop.is_set():
            if any(sha(Path(__file__).with_name(name)) != digest for name, digest in source_files.items()):
                raise ValueError("Operations source changed while watcher was running")
            try:
                for path in (HOME / "submission_intents").glob("*.json"):
                    intent = read(path)
                    if intent.get("status") in {"prepared", "submission_unknown", "uncertain_submission_manual_diagnosis"}:
                        intent["reconciliation"] = recovery.reconcile(intent, command)
                        intent["status"] = intent["reconciliation"]["status"]
                        write(path, intent)
                targets, source = registered()
                placement_alerts = []
                if not args.once:
                    for path in (HOME / "submission_intents").glob("*.json"):
                        intent = read(path)
                        if not intent.get("initial_hold"):
                            continue
                        rows = [row for row in recovery.ledger() if row["nonce"] == intent["nonce"]]
                        if not rows:
                            continue  # Unknown sbatch reply remains reserved, never resubmitted.
                        physical = f'{rows[0]["job"]}_{rows[0]["shard"]}'
                        with MUTATION:
                            result = recovery.advance_held(intent, targets[physical], command, identity,
                                lambda target: release_case_gate(target, source, targets))
                        if result.get("alert"):
                            placement_alerts.append(dict(job=physical, logical_job=intent["logical_job"], decision=result["status"]))
                report = cycle(targets, source, mutate=not args.once, placement_alerts=placement_alerts)
                health = auxiliary_health()
                write(HOME / "auxiliary_health.json", dict(at=time.time(), **health))
                scheduler_failures = 0
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                scheduler_failures += 1
                write(HOME / "scheduler_errors" / f'{time.time_ns()}.json', dict(at=time.time(), job=job,
                      consecutive_failures=scheduler_failures, error=str(error), mutations_not_repeated=True))
                if args.once:
                    raise
                # Transient scheduler outages do not silently kill the only
                # operations monitor. Independent deadline protection continues.
                stop.wait(min(1800, POLL_SECONDS * (2 ** min(scheduler_failures - 1, 4))))
                continue
            print({key: report[key] for key in ("complete_cases", "completed_shards", "alerts", "actions", "payload_complete")}, flush=True)
            if (report["payload_complete"] and health["finished"]) or args.once:
                stop.set()
                return
            stop.wait(POLL_SECONDS)


if __name__ == "__main__":
    main()
