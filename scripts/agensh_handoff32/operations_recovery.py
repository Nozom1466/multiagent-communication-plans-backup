"""Exact registered-shard resubmission and durable uncertain-result reconciliation."""
import os
import re
import shlex
import subprocess
import time

from common import OUT, ROOT, read, write, sha

FIELDS = ("JobID", "UID", "JobName", "Account", "QOS", "Partition", "ReqTRES", "AllocTRES",
          "SubmitLine", "WorkDir", "State", "ExitCode", "Start", "End", "Submit", "Comment")


def parse(text):
    result = []
    for line in text.splitlines():
        values = line.split("|")
        if len(values) == len(FIELDS) + 1 and not values[-1]:
            values.pop()
        if len(values) != len(FIELDS):
            raise ValueError("Unexpected full accounting identity record")
        result.append(dict(zip(FIELDS, values)))
    return result


def template(original, shard, nonce, initial_hold=False):
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Unsafe recovery provenance token")
    result = []
    changed = set()
    for item in original:
        if item.startswith("--array="):
            result.append(f"--array={shard}%1"); changed.add("array")
        elif item.startswith("--output="):
            result.append(f"--output={OUT}/slurm/recovery-{nonce}-%A_%a.out"); changed.add("output")
        else:
            result.append(item)
    if changed != {"array", "output"} or result[0:2] != ["sbatch", "--parsable"]:
        raise ValueError("Unexpected immutable submission template")
    result.insert(2, "--comment=handoff32-recovery:" + nonce)
    if initial_hold:
        result.insert(2, "--hold")
    return result


def exclusion_policy():
    """Explicit operational placement approval; never a scientific parameter."""
    base = {"babel-p9-28", "babel-o5-24"}
    path = OUT / "operations/approved_scheduling_exclusions.json"
    if not path.exists():
        return dict(nodes=sorted(base), policy_sha256=None)
    policy = read(path)
    nodes = policy.get("nodes", [])
    if (policy.get("approved") is not True or policy.get("freeze") != sha(OUT / "freeze.json")
            or not isinstance(nodes, list) or len(nodes) != len(set(nodes))
            or not base.issubset(nodes) or not all(re.fullmatch(r"babel-[a-z0-9-]+", x) for x in nodes)):
        raise ValueError("Invalid explicitly approved scheduling exclusion policy")
    return dict(nodes=sorted(nodes), policy_sha256=sha(path))


def expanded_exclusions(info, command):
    expression = info.get("ExcNodeList", "")
    if expression in {"", "(null)"}:
        return set()
    if all(re.fullmatch(r"babel-[a-z0-9-]+", x) for x in expression.split(",")):
        return set(expression.split(","))
    reply = command(["scontrol", "show", "hostnames", expression])
    if reply["returncode"]:
        raise RuntimeError("Could not expand controller exclusion list")
    return set(reply["stdout"].split())


def validate(row, target, require_terminal=True):
    expected = target["registered_command"]
    if (row["JobID"] != f'{target["array"]}_{target["shard"]}' or row["UID"] != str(os.getuid())
            or row["JobName"] != f'handoff32-k{target["K"]}' or row["Account"] != "cx"
            or row["QOS"] != "preempt_qos" or row["Partition"] != "preempt" or row["WorkDir"] != str(ROOT)
            or shlex.split(row["SubmitLine"]) != expected):
        raise ValueError("Accounting identity or immutable submission command differs")
    tres = dict(item.split("=", 1) for item in row["ReqTRES"].split(",") if "=" in item)
    if (tres.get("cpu") != "16" or tres.get("mem") not in {"160G", "163840M"}
            or tres.get("gres/gpu") != str(target["K"]) or tres.get("gres/gpu:l40s") != str(target["K"])):
        raise ValueError("Accounting resource request differs")
    if require_terminal and row["State"].split()[0].rstrip("+") not in {"TIMEOUT", "NODE_FAIL", "PREEMPTED"}:
        raise ValueError("Only explicit infrastructure terminal states authorize recovery")
    expected_comment = next((item.split("=", 1)[1] for item in expected if item.startswith("--comment=")), "")
    if expected_comment and row["Comment"] and row["Comment"] != expected_comment:
        raise ValueError("Recovery nonce differs")
    return row


def ledger():
    path = OUT / "formal_recovery_jobs.json"
    return read(path) if path.exists() else []


def has_submit_nonce(row, nonce):
    """AccountingStoreFlags may omit Comment; SubmitLine retains exact argv."""
    try:
        return "--comment=handoff32-recovery:" + nonce in shlex.split(row["SubmitLine"])
    except ValueError:
        return False


def prove_held_singleton(intent, job, candidates, command):
    """Resolve a lost reply even while an initially-held array is unexpanded."""
    if intent.get("initial_hold") is not True:
        return False, None
    shard = intent["shard"]
    allowed = {str(job), f"{job}_[{shard}]", f"{job}_[{shard}%1]", f"{job}_{shard}"}
    if any(row["JobID"] not in allowed for row in candidates):
        return False, None
    target = dict(array=job, shard=shard, K=intent["K"], registered_command=intent["command"])
    for row in candidates:
        validate(dict(row, JobID=f"{job}_{shard}"), target, require_terminal=False)
    receipt = command(["scontrol", "show", "job", f"{job}_{shard}", "--oneliner"])
    if receipt["returncode"] and re.search(r"not found|invalid job id", receipt["stdout"] + receipt["stderr"], re.I):
        child_reply = receipt
        receipt = command(["scontrol", "show", "job", str(job), "--oneliner"])
        receipt["unexpanded_child_lookup"] = child_reply
    if receipt["returncode"]:
        return False, receipt
    info = dict(x.split("=", 1) for x in receipt["stdout"].split() if "=" in x)
    tres = dict(x.split("=", 1) for x in info.get("ReqTRES", "").split(",") if "=" in x)
    try:
        submit_line = receipt["stdout"].split("SubmitLine=", 1)[1].split(" WorkDir=", 1)[0].strip()
        command_matches = shlex.split(submit_line) == intent["command"]
    except (ValueError, IndexError):
        command_matches = False
    valid = (info.get("ArrayJobId") == str(job) and info.get("ArrayTaskId") in {str(shard), f"{shard}%1"}
        and info.get("JobState") == "PENDING" and info.get("Reason") == "JobHeldUser" and info.get("Priority") == "0"
        and info.get("UserId", "").split("(")[-1].rstrip(")") == str(os.getuid())
        and info.get("JobName") == f'handoff32-k{intent["K"]}' and info.get("Account") == "cx"
        and info.get("Partition") == "preempt" and info.get("QOS") == "preempt_qos"
        and info.get("WorkDir") == str(ROOT) and info.get("Command") == str(ROOT / "scripts/agensh_handoff32/worker.sh")
        and info.get("Comment") == "handoff32-recovery:" + intent["nonce"] and command_matches
        and tres.get("cpu") == "16" and tres.get("mem") in {"160G", "163840M"}
        and tres.get("gres/gpu") == str(intent["K"]) and tres.get("gres/gpu:l40s") == str(intent["K"]))
    return valid, receipt


def register(intent, job):
    if not re.fullmatch(r"\d+", str(job)):
        raise ValueError("Invalid acknowledged recovery job id")
    rows = ledger()
    matching = [row for row in rows if row["nonce"] == intent["nonce"]]
    if matching:
        if matching[0]["job"] != str(job):
            raise ValueError("One recovery nonce has multiple submissions")
        return matching[0]
    if any(row["job"] == str(job) for row in rows):
        raise ValueError("A recovery job has multiple logical registrations")
    record = {key: intent[key] for key in ("logical_job", "original_array", "shard", "K", "nonce", "command", "freeze", "source")}
    record.update(job=str(job), mode="main", stage="main", submitted_at=intent["prepared_at"],
                  parent_physical_job=intent["parent_physical_job"], gpus=intent["K"], cpus=16, memory_gib=160,
                  episodes=60, shards=[intent["shard"]],
                  intent=f'operations/submission_intents/{intent["nonce"]}.json',
                  note="Same registered logical cases; physical recovery allocation is not additional experimental coverage")
    if intent.get("initial_hold"):
        record.update(initial_hold=True, scheduling_exclusions=intent["scheduling_exclusions"],
                      exclusion_policy_sha256=intent.get("exclusion_policy_sha256"))
    rows.append(record)
    write(OUT / "formal_recovery_jobs.json", rows)
    return record


def reconcile(intent, command):
    """Recover an acknowledged/lost reply by unique comment; never resubmit here."""
    existing = [row for row in ledger() if row["nonce"] == intent["nonce"]]
    if existing:
        return dict(status="registered", job=existing[0]["job"])
    reply = intent.get("submission_receipt", {})
    acknowledged = reply.get("stdout", "").strip().split(";", 1)[0]
    if reply.get("returncode") == 0 and re.fullmatch(r"\d+", acknowledged):
        register(intent, acknowledged)
        return dict(status="reconciled_from_success_receipt", job=acknowledged)
    # Scope the durable database lookup to this user's submissions since intent.
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(intent["prepared_at"] - 60))
    receipt = command(["sacct", "--duplicates", "-X", "-n", "-P", "-u", str(os.getuid()),
                       "-S", since, "-o", ",".join(FIELDS)])
    if receipt["returncode"]:
        return dict(status="uncertain_submission_manual_diagnosis", lookup=receipt)
    try:
        candidates = [row for row in parse(receipt["stdout"]) if has_submit_nonce(row, intent["nonce"])]
    except ValueError as error:
        return dict(status="uncertain_submission_manual_diagnosis", reason="malformed_accounting_reply", error=str(error), lookup=receipt)
    jobs = {row["JobID"].split("_", 1)[0] for row in candidates}
    if len(jobs) != 1:
        return dict(status="uncertain_submission_manual_diagnosis", matching_jobs=sorted(jobs), lookup=receipt)
    job = jobs.pop()
    target = dict(array=job, shard=intent["shard"], K=intent["K"], registered_command=intent["command"])
    # A still-unexpanded singleton array/parent placeholder does not yet prove
    # the exact element identity. Defer it without stopping supervision.
    if any(row["JobID"] != f'{job}_{intent["shard"]}' for row in candidates):
        try:
            proven, controller = prove_held_singleton(intent, job, candidates, command)
        except ValueError as error:
            return dict(status="uncertain_submission_manual_diagnosis", reason="held_singleton_identity_unproven", error=str(error), lookup=receipt)
        if proven:
            register(intent, job)
            return dict(status="reconciled_held_singleton", job=job, lookup=receipt, controller=controller)
        return dict(status="uncertain_submission_manual_diagnosis", reason="accounting_element_not_expanded", lookup=receipt, controller=controller)
    try:
        for row in candidates:
            validate(row, target, require_terminal=False)
    except ValueError as error:
        return dict(status="uncertain_submission_manual_diagnosis", reason="accounting_identity_unproven", error=str(error), lookup=receipt)
    register(intent, job)
    return dict(status="reconciled_by_unique_comment", job=job, lookup=receipt)


def advance_held(intent, target, command, identity, case_gate):
    """Resume a registered, initially-held submission without another sbatch.

    Every external phase is preceded by a durable intent. A lost release reply
    is reconciled against the same controller job; the same job cannot become
    another experimental case. Administrative holds are never released here.
    """
    if not intent.get("initial_hold"):
        return dict(status="legacy_no_initial_hold")
    rows = [row for row in ledger() if row["nonce"] == intent["nonce"]]
    bound = ("logical_job", "original_array", "shard", "K", "command", "freeze", "source", "nonce",
             "initial_hold", "scheduling_exclusions")
    if (len(rows) != 1 or any(intent.get(key) != rows[0].get(key) for key in bound)
            or rows[0]["job"] != target["array"] or rows[0]["command"] != target["registered_command"]
            or any(rows[0][key] != target[key] for key in ("logical_job", "original_array", "shard", "K"))
            or rows[0].get("exclusion_policy_sha256") != intent.get("exclusion_policy_sha256")):
        return dict(status="held_intent_registration_mismatch", alert=True)
    path = OUT / "operations/submission_intents" / (intent["nonce"] + ".json")
    lifecycle = intent.setdefault("held_lifecycle", {})
    if lifecycle.get("phase") in {"release_confirmed", "terminal_after_release"}:
        return dict(status=lifecycle["phase"], job=target["array"])

    def persist():
        write(path, intent)

    def inspect():
        reply = command(["scontrol", "show", "job", f'{target["array"]}_{target["shard"]}', "--oneliner"])
        if reply["returncode"] and re.search(r"not found|invalid job id", reply["stdout"] + reply["stderr"], re.I):
            child_reply = reply
            reply = command(["scontrol", "show", "job", target["array"], "--oneliner"])
            reply["unexpanded_child_lookup"] = child_reply
        lifecycle["last_controller"] = reply
        persist()
        if reply["returncode"]:
            return None
        # The sole registered --array=N%1 can be shown as N%1 before expansion.
        # Preserve the complete original receipt, normalize only that exact token.
        text = re.sub(r'(?<!\S)ArrayTaskId=' + str(target["shard"]) + r'%1(?=\s|$)',
                      'ArrayTaskId=' + str(target["shard"]), reply["stdout"])
        try:
            info = identity(text, target=target)
        except ValueError as error:
            lifecycle["controller_identity_error"] = str(error)
            persist()
            return None
        if info.get("Comment") != "handoff32-recovery:" + intent["nonce"]:
            lifecycle["controller_identity_error"] = "Held controller nonce differs from registered submission"
            persist()
            return None
        return info

    info = inspect()
    if info is None:
        return dict(status="held_controller_unavailable", alert=True)
    required = set(exclusion_policy()["nodes"]) | set(intent["scheduling_exclusions"])
    state = info.get("JobState")
    held = state == "PENDING" and info.get("Priority") == "0" and info.get("Reason") == "JobHeldUser"
    if state == "PENDING" and info.get("Priority") == "0" and not held:
        return dict(status="nonuser_or_unknown_hold_manual_diagnosis", alert=True)
    if not held:
        if not lifecycle.get("release_attempts"):
            return dict(status="unexpected_unheld_before_registered_release", alert=True)
        if not required.issubset(expanded_exclusions(info, command)):
            return dict(status="release_observed_without_required_exclusions", alert=True)
        lifecycle.update(phase="release_confirmed" if state in {"PENDING", "RUNNING", "COMPLETING"} else "terminal_after_release",
                         confirmed_at=time.time(), confirmed_state=state)
        persist()
        return dict(status=lifecycle["phase"], job=target["array"])
    if not required.issubset(expanded_exclusions(info, command)):
        required |= expanded_exclusions(info, command)
        lifecycle.update(phase="exclusion_update_prepared", required_exclusions=sorted(required))
        persist()
        # This newly submitted array is proven to contain exactly one shard.
        # Address its parent so the command also works before element expansion.
        reply = command(["scontrol", "update", f'JobId={target["array"]}',
                         "ExcNodeList=" + ",".join(sorted(required))])
        lifecycle["exclusion_update_receipt"] = reply
        persist()
        info = inspect()
        if info is None or not required.issubset(expanded_exclusions(info, command)):
            return dict(status="held_exclusion_not_confirmed", alert=True)
    proof = case_gate(target)
    if not proof.get("release_permitted", True):
        lifecycle.update(phase="held_other_physical_allocation_present", completed_case_hash_proof=proof)
        persist()
        return dict(status="held_other_physical_allocation_present", alert=True)
    lifecycle.update(phase="registered_exclusions_verified", completed_case_hash_proof=proof)
    persist()
    # Recheck after potentially slow raw hashes, immediately before release.
    info = inspect()
    if (info is None or info.get("JobState") != "PENDING" or info.get("Priority") != "0"
            or info.get("Reason") != "JobHeldUser" or not required.issubset(expanded_exclusions(info, command))):
        return dict(status="held_state_changed_before_release", alert=True)
    attempts = lifecycle.setdefault("release_attempts", [])
    if len(attempts) >= 3:
        return dict(status="release_attempt_limit_manual_diagnosis", alert=True)
    attempt = dict(at=time.time(), command=["scontrol", "release", target["array"]],
                   controller_reconciled_held=True)
    attempts.append(attempt)
    lifecycle["phase"] = "release_intent_durable"
    persist()
    try:
        attempt["receipt"] = command(attempt["command"])
    except subprocess.TimeoutExpired as error:
        attempt["unknown_reply"] = str(error)
    persist()
    info = inspect()
    if info is None:
        return dict(status="release_response_or_controller_unknown", alert=True)
    if info.get("JobState") == "PENDING" and info.get("Priority") == "0":
        return dict(status="release_not_yet_observed_still_held", alert=True)
    if not required.issubset(expanded_exclusions(info, command)):
        return dict(status="release_observed_without_required_exclusions", alert=True)
    lifecycle.update(phase="release_confirmed", confirmed_at=time.time(), confirmed_state=info.get("JobState"))
    persist()
    return dict(status="release_confirmed", job=target["array"])
