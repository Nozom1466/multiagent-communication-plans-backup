"""Durably advance the native cooperative cohorts when their real calibration and stage gates pass."""
import fcntl
import json
import math
import os
import subprocess
import sys
import time

from design import HERE, MODELS, OUT, ROOT, read, write
from accounting import collect


def run(args):
    return subprocess.check_output(args,cwd=ROOT,text=True).strip()


def endpoint_status(verified):
    probes=set(os.environ.get("NATIVE_ENDPOINT_PROBES","").split(","))-{""}
    probes.update(p.stem.partition("_")[0] for p in (OUT/"model_calibration/slurm").glob("*.out")
                  if p.stem.partition("_")[0].isdigit())
    status={m:("verified" if verified[m] else "awaiting_allocation") for m in MODELS}
    if not probes:return status
    rows=run(["sacct","-D","-X","--array","-nP","-j",",".join(sorted(probes)),
              "-o","JobID%40,State%32,Submit,Start,ExitCode"])
    for line in sorted(rows.splitlines(),key=lambda l:l.split("|")[2:4]):
        job,state,_,_,code=line.split("|")
        i=job.partition("_")[2]
        if i.isdigit() and int(i)<len(MODELS) and not verified[MODELS[int(i)]]:
            status[MODELS[int(i)]]=f"{job} {state} {code}"
    return status


ACTIVE_STATES = {"PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED", "REQUEUED"}
INFRA_INTERRUPTS = {"TIMEOUT", "NODE_FAIL", "BOOT_FAIL", "PREEMPTED"}


def terminal_states(allocations, job):
    newest = {}
    for row in allocations:
        if row["job"].partition("_")[0] != job:
            continue
        prev = newest.get(row["job"])
        if prev is None or (row["submit"], row["restarts"]) >= (prev["submit"], prev["restarts"]):
            newest[row["job"]] = row
    return {row["state"] for row in newest.values()}


def recovery_action(states):
    normalized = {value.split()[0] for value in states}
    if not normalized or normalized & ACTIVE_STATES:
        return "wait"
    if normalized & INFRA_INTERRUPTS and normalized <= INFRA_INTERRUPTS | {"COMPLETED"}:
        return "retry"
    return "inspect"


def replaced_dependency(job, pure_job, allocations):
    lines = (OUT/"jobs.tsv").read_text().splitlines()
    registered = next((s.split("\t")[3] for s in reversed(lines) if s.split("\t")[0] == job), None)
    if not registered or registered == "none":
        return False
    interrupted = terminal_states(allocations, registered)
    return recovery_action(interrupted) == "retry" and (registered != pure_job or pure_job is None)


def dependency_cancelled(job, states):
    # Explicit user cancellations remain final. Slurm normally reports dependency termination as CANCELLED by 0.
    if states and all(v == "CANCELLED by 0" for v in states):
        return True
    if not states or not all(v.split()[0] == "CANCELLED" for v in states):
        return False
    data = run(["sacct", "-X", "--array", "-nP", "-j", job, "-o", "State%60,Reason%60"])
    rows = [row.split("|") for row in data.splitlines()]
    return bool(rows) and all(reason == "DependencyNeverSatisfied" for _, reason in rows)


def journal(stage, previous, new, count, states):
    path = OUT/"recovery.json"
    entries = read(path) if path.exists() else []
    entries.append(dict(at=time.time(), stage=stage, previous=previous, submitted=new,
                        accepted_before=count, slurm_states=sorted(states)))
    write(path, entries)


def adjust_resumed_windows(state):
    """Use committed checkpoints to shorten pending, previously preempted shard windows."""
    live = {line.split("|")[0] for line in state["live_jobs"] if "|PENDING|" in line}
    interrupted = sorted({r["job"] for r in state["allocations"]
                          if r["state"].split()[0] == "PREEMPTED" and r["stage"] in ("pure", "mixed")})
    resumed = [job for job in interrupted if job in live]
    if not resumed:
        return
    from work import completed
    budget = read(OUT/"allocation_plan.json")
    reg = read(OUT/"manifest.json")
    source = read(OUT/"freeze.json")["source"]
    journal_path = OUT/"resume_windows.json"
    rows = read(journal_path) if journal_path.exists() else []
    for job in resumed:
        base, _, index = job.partition("_")
        if not index.isdigit():
            continue
        stage = state["jobs"][base]
        cases = [c for c in reg["cases"] if c["shard"] == int(index)]
        missing = sum(not completed(OUT/"main"/c["id"], source, deep=False) for c in cases)
        spec = budget[stage]
        if missing == len(cases) or any(r["job"] == job and r["remaining"] == missing for r in rows):
            continue
        durations = list(spec["measured_seconds"])
        for case in cases:
            folder = OUT/"main"/case["id"]
            if (folder/"DONE.json").is_file():
                marker = read(folder/"DONE.json")
                result = read(folder/marker["attempt"]/"outcome.json")
                durations.append(result["elapsed"] + 2)
        expected = spec["boot_seconds"] + 1.3 * max(durations) * missing + 30
        minutes = min(12, 1 + math.ceil(expected/60)) if missing else 1
        if minutes >= 12:
            continue
        details = run(["scontrol", "show", "job", "-o", job])
        fields = dict(tok.split("=", 1) for tok in details.split() if "=" in tok)
        if fields.get("JobState") != "PENDING":
            continue
        hh, mm, ss = [int(n) for n in fields["TimeMin"].split(":")]
        if 3600*hh + 60*mm + ss <= 60 * minutes:
            continue
        if missing != sum(not completed(OUT/"main"/c["id"], source) for c in cases):
            raise ValueError(f"Checkpoint hash mismatch while evaluating {job}")
        proc = subprocess.run(["scontrol", "update", "JobId="+job, f"TimeMin=00:{minutes:02d}:00"],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            # The scheduler may launch the job between the two queries.
            continue
        rows.append(dict(at=time.time(), job=job, remaining=missing, total=len(cases), minimum=minutes,
                         previous=fields["TimeMin"], ceiling=fields["TimeLimit"]))
        write(journal_path, rows)


def verify_pure_gate_and_release(state):
    """After all 96 formal outputs verify, release only an existing native mixed dependency."""
    if state["complete"].get("pure",0) != 96:
        return
    from design import immutable, canonical, sha
    from work import completed, check_historical_fields, fingerprint
    freeze_file = OUT/"freeze.json"
    frozen = sha(freeze_file)
    certificate = OUT/"pure_stage_gate.json"
    if not certificate.is_file():
        source, _ = fingerprint()
        reg = read(OUT/"manifest.json")
        pure = [c for c in reg["cases"] if c["stage"] == "pure"]
        if len(pure) != 96 or len({c["id"] for c in pure}) != 96:
            raise ValueError("Invalid 96-case cooperative pure roster")
        hashes = {}
        for c in pure:
            folder = OUT/"main"/c["id"]
            if not completed(folder,source,deep=True):
                raise ValueError("Unverified native pure case "+c["id"])
            marker = read(folder/"DONE.json")
            trace = folder/marker["attempt"]
            if read(trace/"outcome.json")["caseSpec"] != c or read(trace/"audit.json")["workers"] != 32:
                raise ValueError("Native pure worker or manifest mismatch "+c["id"])
            check_historical_fields(c,trace,reg)
            hashes[c["id"]] = sha(folder/"DONE.json")
        evidence = dict(freeze=frozen, source=source, cases=hashes, confirmed=96, missing=[], at=time.time())
        immutable(certificate, canonical(evidence)+b"\n")
    else:
        evidence = read(certificate)
        if evidence["freeze"] != frozen or evidence["confirmed"] != 96 or evidence["missing"]:
            raise ValueError("Pure stage certificate does not match current freeze")
    pure_jobs = {job for job, stage in state["jobs"].items() if stage == "pure"}
    mixed_jobs = {job for job, stage in state["jobs"].items() if stage == "mixed"}
    release_file = OUT/"pure_stage_release.json"
    records = read(release_file) if release_file.is_file() else {}
    for line in state["live_jobs"]:
        job, slurm_state, reason = line.split("|",2)
        if job.partition("_")[0] not in mixed_jobs or slurm_state != "PENDING" or "Dependency" not in reason:
            continue
        if job in records:
            continue
        before = run(["scontrol","show","job","-o",job])
        fields = dict(t.split("=",1) for t in before.split() if "=" in t)
        dep = fields.get("Dependency", "")
        awaiting = set()
        for pure_job in pure_jobs:
            awaiting.update([f"afterok:{pure_job}_*(unfulfilled)",f"afterok:{pure_job}(unfulfilled)"])
        if fields.get("JobState") != "PENDING" or dep not in awaiting:
            continue
        # The source, 576 evidence-file hashes, and all 96 scientific signatures are recorded on disk first.
        proc = subprocess.run(["scontrol","update","JobId="+job,"Dependency="],capture_output=True,text=True)
        if proc.returncode:
            raise RuntimeError(f"Scheduler declined scientific-stage release for {job}: {proc.stderr}")
        after = run(["scontrol","show","job","-o",job])
        fields_after = dict(t.split("=",1) for t in after.split() if "=" in t)
        if fields_after.get("Dependency", "(null)") not in ("(null)", "None"):
            raise RuntimeError(f"Dependency still present after releasing {job}")
        records[job] = dict(at=time.time(), previous=dep, after=fields_after.get("Dependency"),
                            certificate=sha(certificate), freeze=frozen)
        write(release_file,records)


def progress():
    state=collect()
    latest={}
    jobs=state["jobs"]
    for job_id,stage in jobs.items():latest[stage]=job_id
    queue_jobs={s.split("|",1)[0].split("_",1)[0] for s in state["live_jobs"]}
    per_model={m:(OUT/"model_calibration"/m/"verified.json").is_file() for m in MODELS}
    if not all(per_model.values()) or state["complete"].get("pilot",0)!=4:
        pilot_job=latest.get("pilot")
        states=[a["state"].split()[0] for a in state["allocations"] if a["stage"]=="pilot" and a["job"]==pilot_job]
        per_endpoint=endpoint_status(per_model)
        status="awaiting_calibration"
        if any(any(s in val for s in ("FAILED","OUT_OF_MEMORY","TIMEOUT","NODE_FAIL")) for val in per_endpoint.values()):
            status="inspect_endpoint_failure"
        count=state["complete"].get("pilot",0)
        if count<4 and pilot_job and pilot_job not in queue_jobs:
            terminal=terminal_states(state["allocations"],pilot_job)
            action=recovery_action(terminal)
            if action=="retry":
                next_job=run(["bash",str(HERE/"submit.sh"),"pilot"])
                journal("pilot",pilot_job,next_job,count,terminal)
                pilot_job=next_job
                status="retrying_interrupted_pilot"
            elif action=="inspect":
                status="inspect_pilot_failure"
        return dict(status=status,pilot=state["complete"].get("pilot",0),endpoints=per_endpoint,
                    pilot_job=pilot_job,pilot_slurm_states=states,pure_submitted=False,mixed_submitted=False)
    if not (OUT/"freeze.json").exists():
        run([sys.executable,str(HERE/"work.py"),"freeze"])
    adjust_resumed_windows(state)
    verify_pure_gate_and_release(state)
    status=dict(status="formal",job_ids=jobs,complete=state["complete"],live=sorted(queue_jobs))
    for stage,required in (("pure",96),("mixed",264)):
        if state["complete"].get(stage)==required:continue
        last=latest.get(stage)
        if last and last in queue_jobs:continue
        terminal=set()
        if last:
            # Only Slurm-confirmed infrastructure interruptions may automatically re-enter the missing-case runner.
            terminal=terminal_states(state["allocations"],last)
            action=recovery_action(terminal)
            if stage=="mixed" and action=="inspect":
                pure_target=latest.get("pure") if state["complete"].get("pure",0)<96 else None
                if replaced_dependency(last,pure_target,state["allocations"]) and dependency_cancelled(last,terminal):
                    action="retry"
            if action=="wait":return status
            if action=="inspect":
                status.update(status="inspect_failed_attempt",stage=stage,states=sorted(terminal))
                return status
        cmd=["bash",str(HERE/"submit.sh"),stage]
        if stage=="mixed" and state["complete"].get("pure",0)<96:
            if "pure" not in latest:return status
            cmd.append(latest["pure"])
        job=run(cmd)
        if job:
            if last and job!=last:
                journal(stage,last,job,state["complete"].get(stage,0),terminal)
            latest[stage]=job; status.setdefault("submitted",{})[stage]=job
    if state["complete"].get("pure")==96 and state["complete"].get("mixed")==264 and not queue_jobs:
        deep=collect(deep=True)
        assert deep["complete"]=={"pilot":4,"pure":96,"mixed":264}
        status.update(status="complete",gpu_hours=deep["gpu_hours"])
    return status


if __name__=="__main__":
    with (OUT/"controller.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prior=None
        while True:
            try:
                state=progress()
            except Exception as e:
                state=dict(status="inspect_controller_error",error=f"{type(e).__name__}: {e}")
            now=time.time()
            if state!=prior:
                print(time.strftime("%Y-%m-%dT%H:%M:%S"),json.dumps(state,sort_keys=True),flush=True)
                prior=state
            write(OUT/"controller.json",dict(observed_unix=now,pid=os.getpid(),**state))
            if state["status"]=="complete":break
            time.sleep(35)
