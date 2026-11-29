"""Exact registered-shard resubmission and durable uncertain-result reconciliation."""
import os
import re
import shlex
import time

from common import OUT, ROOT, read, write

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


def template(original, shard, nonce):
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
    return result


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
        return dict(status="uncertain_submission_manual_diagnosis", reason="accounting_element_not_expanded", lookup=receipt)
    try:
        for row in candidates:
            validate(row, target, require_terminal=False)
    except ValueError as error:
        return dict(status="uncertain_submission_manual_diagnosis", reason="accounting_identity_unproven", error=str(error), lookup=receipt)
    register(intent, job)
    return dict(status="reconciled_by_unique_comment", job=job, lookup=receipt)
