"""Persistent CPU-only incremental and final independent native audit."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/handoff32-2026-11-28"
SCRIPT=Path(__file__).with_name("audit_independent.py")
WATCHER_NAME="handoff-audit-watch"
GUARD_WRITERS={}
WARNING_QUEUE=queue.Queue(maxsize=64)
WARNING_LOCK=threading.Lock()
WARNING_LOGGER=None
WARNING_DROPPED=0


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix="."+path.name+"-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as stream:
            stream.write(json.dumps(data,sort_keys=True)+"\n");stream.flush();os.fsync(stream.fileno())
        os.replace(temp,path)
        directory=os.open(path.parent,os.O_RDONLY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        if os.path.exists(temp):os.unlink(temp)


def slurm_seconds(value):
    if value in (None,"UNLIMITED","NOT_SET","N/A","Unknown"):return None
    days,sep,clock=value.partition("-")
    if not sep:days,clock="0",days
    parts=[int(part) for part in clock.split(":")]
    if len(parts)==1:parts=[0,parts[0],0]
    elif len(parts)==2:parts=[0,*parts]
    if len(parts)!=3 or any(part<0 for part in parts):raise ValueError("Invalid Slurm duration")
    return int(days)*86400+parts[0]*3600+parts[1]*60+parts[2]


def registered_watcher(environ,once,records):
    """Never allow a local --once invocation to requeue its root allocation."""
    identity=environ.get("SLURM_JOB_ID","")
    if once or environ.get("SLURM_JOB_NAME")!=WATCHER_NAME or not re.fullmatch(r"\d+",identity):return None
    if not any(str(record.get("job"))==identity and record.get("mode")=="formal_incremental_and_final_watcher" for record in records):return None
    return identity


def memory_mib(value):
    match=re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([KMGT]?)",str(value))
    if not match:raise ValueError("Unrecognized registered/controller memory")
    return float(match[1])*{"K":1/1024,"":1,"M":1,"G":1024,"T":1024*1024}[match[2]]


def registered_contracts(identity,records):
    rows=[row for row in records if str(row.get("job"))==identity and row.get("mode")=="formal_incremental_and_final_watcher"]
    if len(rows)!=1:raise ValueError("Watcher must have one registered allocation")
    row=rows[0];contracts=row.get("controller_contracts",[]);resources=row["resources"]
    keys={"partition","qos","user_id","account","command","cpus","memory_mib","gpus"}
    if not 1<=len(contracts)<=2:raise ValueError("Missing or excessive watcher controller contracts")
    for contract in contracts:
        if set(contract)!=keys:raise ValueError("Incomplete watcher controller contract")
        if (contract["partition"],contract["qos"]) not in (("preempt","preempt_cpu_qos"),("brisket","brisket_qos")):
            raise ValueError("Unapproved CPU watcher queue")
        if (contract["cpus"]!=resources["cpus"] or contract["memory_mib"]!=memory_mib(resources["memory"]) or
                contract["gpus"]!=resources["gpus"] or contract["gpus"]!=0):raise ValueError("Watcher resource contract differs")
    return contracts


def controller_matches(fields,contract):
    if any(fields.get(key)!=contract[name] for key,name in (("Partition","partition"),("QOS","qos"),
            ("UserId","user_id"),("Account","account"),("Command","command"))):return False
    try:
        requested=dict(item.split("=",1) for item in fields.get("ReqTRES","").split(",") if "=" in item)
        allocated=dict(item.split("=",1) for item in fields.get("AllocTRES","").split(",") if "=" in item)
        return (int(fields.get("NumCPUs",-1))==contract["cpus"]==int(requested.get("cpu",-1)) and
                memory_mib(requested.get("mem","missing"))==contract["memory_mib"] and
                all(int(value)==0 for tres in (requested,allocated) for key,value in tres.items() if key.startswith("gres/gpu")))
    except (TypeError,ValueError):return False


def requeue_decision(identity,description,threshold=120,contracts=None):
    """Check controller identity and actual allocated time before any command."""
    fields=dict(part.split("=",1) for part in description.split() if "=" in part)
    valid=fields.get("JobId")==identity and fields.get("JobName")==WATCHER_NAME and fields.get("JobState")=="RUNNING"
    if not valid:return dict(command=None,reason="controller_identity_or_state_mismatch")
    if contracts is not None and not any(controller_matches(fields,contract) for contract in contracts):
        return dict(command=None,reason="controller_registration_mismatch")
    limit,runtime=slurm_seconds(fields.get("TimeLimit")),slurm_seconds(fields.get("RunTime"))
    if limit is None or runtime is None:return dict(command=None,reason="no_finite_controller_deadline")
    remaining=max(0,limit-runtime)
    return dict(command=["scontrol","requeue",identity] if remaining<=threshold else None,
                reason="before_deadline" if remaining<=threshold else "time_remaining",
                remaining_seconds=remaining,time_limit_seconds=limit,run_time_seconds=runtime,
                controller_job_id=fields["JobId"],controller_job_name=fields["JobName"],threshold_seconds=threshold)


def guard_warning(identity,phase,error):
    """Shared Slurm stderr is diagnostic only, never on the deadline path."""
    global WARNING_LOGGER,WARNING_DROPPED
    line=json.dumps(dict(kind="deadline_guard_warning",job=identity,observed_at=time.time(),phase=phase,error=str(error)))
    def drain():
        while True:
            message,stream=WARNING_QUEUE.get()
            try:print(message,file=stream,flush=True)
            except Exception:pass
            finally:WARNING_QUEUE.task_done()
    with WARNING_LOCK:
        if WARNING_LOGGER is None or not WARNING_LOGGER.is_alive():
            WARNING_LOGGER=threading.Thread(target=drain,name="handoff-audit-warning-log",daemon=True);WARNING_LOGGER.start()
        try:WARNING_QUEUE.put_nowait((line,sys.stderr))
        except queue.Full:WARNING_DROPPED+=1


def guard_status(path,value,identity):
    """A stalled shared mount must not stall or exhaust the deadline thread."""
    alive={name:thread for name,thread in GUARD_WRITERS.items() if thread.is_alive()}
    GUARD_WRITERS.clear();GUARD_WRITERS.update(alive)
    if str(path) in alive or len(alive)>=4:
        guard_warning(identity,"shared_copy_deferred","Previous shared writes remain blocked; phase receipts remain node-local when available")
        return False
    errors=[]
    def copy():
        try:write(path,value)
        except Exception as error:
            errors.append(error);guard_warning(identity,"status_or_result_write_failed",error)
    thread=threading.Thread(target=copy,daemon=True);GUARD_WRITERS[str(path)]=thread
    thread.start();thread.join(timeout=2)
    if thread.is_alive():guard_warning(identity,"shared_copy_pending","Bounded shared copy exceeded2seconds: "+str(path))
    return not thread.is_alive() and not errors


def guard_receipt(identity,token,phase,value):
    """Fsync the node-local phase before publishing a bounded shared copy."""
    name=identity+"-"+token+"-"+phase+".json"
    local=Path(tempfile.gettempdir())/("handoff-audit-deadline-"+str(os.getuid())+"-"+identity)/name
    shared=OUT/"audit/requeues"/name
    payload=dict(value,phase=phase,local_receipt=str(local),shared_receipt=str(shared))
    write(local,payload)  # Failure is fail-closed: no command without durable intent.
    published=guard_status(shared,payload,identity)
    guard_warning(identity,"deadline_receipt",dict(local=str(local),shared=str(shared),shared_published=published))
    return dict(local=str(local),shared=str(shared),shared_published=published)


def deadline_monitor(identity,stop,health=None,contracts=None):
    """Requeue this registered batch job before timeout, preserving dependencies."""
    if health is None:health={}
    health.update(enabled=True,job=identity,state="polling")
    while not stop.is_set():
        health.update(state="polling",last_poll=time.time())
        try:
            query=["scontrol","show","job",identity,"-o"]
            result=subprocess.run(query,capture_output=True,text=True,check=True,timeout=15)
            decision=requeue_decision(identity,result.stdout,contracts=contracts)
            health.update(last_successful_controller_query=time.time(),last_decision=decision["reason"])
            status=dict(job=identity,observed_at=time.time(),query=query,**decision)
            guard_status(OUT/"audit/deadline_guard_status.json",dict(status,health=dict(health)),identity)
            if decision["command"] and not stop.is_set():
                token=str(time.time_ns())
                intent=dict(status,phase="intent",restart_count=os.environ.get("SLURM_RESTART_COUNT","0"),
                            wrapper_source_sha256=health.get("wrapper_source_sha256"),audit_source_sha256=health.get("audit_source_sha256"),
                            source_digest_unavailable_during_setup=not health.get("audit_source_sha256"),
                            job_identity_preserved=True,scientific_execution_changed=False)
                receipt=guard_receipt(identity,token,"intent",intent)
                # Slurm may kill the job before this command returns. The durable
                # intent and the next allocation's restart count then remain.
                attempt=subprocess.run(decision["command"],capture_output=True,text=True,timeout=20)
                intent.update(phase="command_returned",returned_at=time.time(),returncode=attempt.returncode,
                              stdout=attempt.stdout[-4096:],stderr=attempt.stderr[-4096:])
                if attempt.returncode==0:
                    health.update(state="requeue_requested",requeue_command_returned_at=time.time(),receipt=receipt)
                try:
                    returned=guard_receipt(identity,token,"command_returned",intent)
                    health["result_receipt"]=returned
                except Exception as error:
                    guard_warning(identity,"result_receipt_write_failed_after_command",error)
                if attempt.returncode==0:
                    return
        except Exception as error:
            health.update(last_error=str(error),last_error_at=time.time())
            guard_warning(identity,"query_intent_or_requeue_error",error)
            guard_status(OUT/"audit/deadline_guard_status.json",dict(job=identity,observed_at=time.time(),error=str(error),
                         phase="query_or_requeue_error",retry_seconds=20,health=dict(health)),identity)
        stop.wait(20)
    health.update(state="stopped",stopped_at=time.time())


def dispatch_audit(command,log,lock_path,summary_path):
    """Serialize local/scheduled runs without changing Slurm eligibility.

    A busy caller returns immediately. Passing the descriptor to the auditor
    keeps the lock alive if the dispatcher dies before its child finishes;
    process exit releases it without a stale PID file.
    """
    with lock_path.open("a+b") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return None
        with log.open("w") as stream:
            subprocess.run(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                           check=True,pass_fds=(lock.fileno(),))
        return json.loads(summary_path.read_bytes())


def run_watcher(args,monitor=None,health=None):
    original=sha(SCRIPT)
    if health is not None:health.update(audit_source_sha256=original,wrapper_source_sha256=sha(Path(__file__)))
    manifest=json.loads((OUT/"manifest.json").read_bytes())
    cases={case["id"] for case in manifest["cases"]};previous=-1;last_audit=0
    logs=OUT/"audit"/"logs";logs.mkdir(parents=True,exist_ok=True)
    status_path=OUT/"audit"/("serial-status-"+str(os.getpid())+".json" if args.once else "watcher_status.json")
    while True:
        if monitor and not monitor.is_alive() and health.get("state")!="requeue_requested":
            raise RuntimeError("Deadline guard exited unexpectedly; no successful audit job exit allowed")
        if sha(SCRIPT)!=original:raise RuntimeError("Independent audit source changed; restart watcher explicitly with preserved provenance")
        completed={path.parent.name for path in (OUT/"main").glob("*/DONE.json")} & cases
        final=len(completed)==len(cases)
        status=dict(job=os.environ.get("SLURM_JOB_ID"),observed_at=time.time(),completed=len(completed),expected=len(cases),
                    last_audited_count=previous,source_sha256=original,workers=args.workers,final=final,
                    deadline_guard=dict(health or {"enabled":False},thread_alive=monitor.is_alive() if monitor else False,
                                        queued_warnings=WARNING_QUEUE.qsize(),dropped_warnings=WARNING_DROPPED,
                                        warning_writer_alive=WARNING_LOGGER.is_alive() if WARNING_LOGGER else False))
        write(status_path,status)
        due=final or args.once or (len(completed)>=10 and (len(completed)-previous>=60 or time.time()-last_audit>=600))
        if due and (final or args.once or len(completed)>previous):
            command=[sys.executable,str(SCRIPT),"formal","--workers",str(args.workers)]
            if not final:command.extend(["--available-only","--trust-cached-markers"])
            log=logs/("watch-audit-"+str(time.time_ns())+"-"+uuid.uuid4().hex[:8]+".out")
            print(json.dumps(dict(command=command,completed=len(completed),final=final,log=str(log))),flush=True)
            summary=dispatch_audit(command,log,OUT/"audit/dispatcher.lock",OUT/"audit/formal/summary.json")
            if summary is None:
                print(json.dumps(dict(audit_skipped="dispatcher_busy",once=args.once)),flush=True)
                if args.once:return
                time.sleep(15)
                continue
            previous=summary["audited_cases"];last_audit=time.time()
            print(json.dumps(dict(audited=previous,complete=summary["complete"],passed=summary["passed"],missing=summary["missing"],errors=len(summary["errors"]),
                                  corrected_primary_labels=len(summary["primary_label_corrections"]))),flush=True)
            if final:
                if not summary["passed"] or not summary["final_raw_hash_revalidation"]:raise RuntimeError("Final independent gate did not pass")
                write(status_path,dict(status,finished=time.time(),passed=True,last_audited_count=previous))
                return
        if args.once:return
        time.sleep(90)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--workers",type=int,default=4);parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    records=json.loads((OUT/"audit/jobs.json").read_bytes()) if (OUT/"audit/jobs.json").exists() else []
    identity=registered_watcher(os.environ,args.once,records)
    contracts=registered_contracts(identity,records) if identity else None
    stop=threading.Event();monitor=None;health=dict(enabled=False)
    if identity:
        monitor=threading.Thread(target=deadline_monitor,args=(identity,stop,health,contracts),daemon=True);monitor.start()
    try:run_watcher(args,monitor,health)
    finally:
        stop.set()
        if monitor:monitor.join(timeout=20)


if __name__=="__main__":main()
