"""Freeze the study and advance recoverable Slurm cohorts under the recorded allocation policy."""
import argparse
import csv
import fcntl
import os
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

from annotations import prepare as annotations
from summarize import collect
from shared_workspace.common import PROTOCOL, ROOT, digest, file_hash, read, write, write_text
from shared_workspace.design import PRIORITY, registry
from shared_workspace.messages import PROFILE
from shared_workspace.runner import source_id, utc

STAGES=("priority-A","priority-B","remaining-A","remaining-B")
FINISHED={"COMPLETED","PREEMPTED","CANCELLED","FAILED","TIMEOUT","OUT_OF_MEMORY","NODE_FAIL","BOOT_FAIL","DEADLINE","REVOKED"}
RECOVERABLE={"PREEMPTED","REVOKED","TIMEOUT","NODE_FAIL","BOOT_FAIL"}


def cmd(args):
    return subprocess.run([str(v) for v in args],text=True,capture_output=True,check=True).stdout.strip()


def prepare(root,projection):
    root.mkdir(parents=True,exist_ok=True)
    if (root/"study_plan.json").exists():
        raise ValueError("A frozen study plan already exists here")
    commit=cmd(["git","-C",ROOT,"rev-parse","HEAD"])
    est=read(projection)
    if not est["accounting_final"] or len(est["samples"])!=6:
        raise ValueError("Finalize the two-domain calibration first")
    configs=[read(projection.resolve().parent/"cases"/row["case"]/"effective_config.json") for row in est["samples"]]
    calibrated_hashes={c["code_hash"] for c in configs}
    if len(calibrated_hashes)!=1 or any(c["message_surface"]!=PROFILE or c["protocol_hash"]!=file_hash(PROTOCOL) for c in configs):
        raise ValueError("The two-domain calibration must use the exact study runtime, protocol and message profile")
    calibrated_hash=next(iter(calibrated_hashes))
    if calibrated_hash!=source_id():
        # The cost estimator runs after inference. Changes to any other module require new model calibration.
        old=projection.resolve().parent/"source"/"src"/"shared_workspace"
        old_files={p.name:file_hash(p) for p in old.glob("*.py")}
        new_files={p.name:file_hash(p) for p in (ROOT/"src/shared_workspace").glob("*.py")}
        if digest(old_files)!=calibrated_hash or set(old_files)!=set(new_files) or any(
                value!=new_files[k] for k,value in old_files.items() if k!="estimate.py"):
            raise ValueError("Calibration and study inference code differ")
    models=[c["backend"] for c in configs]
    if any(model!=models[0] for model in models):
        raise ValueError("Calibration records differ in their model or runtime")
    source=root/"source"
    source.mkdir(exist_ok=True)
    archive=root/"source.tar"
    cmd(["git","-C",ROOT,"archive","--format=tar","--output",archive,commit])
    cmd(["tar","-xf",archive,"-C",source])
    if any((source/p.relative_to(ROOT)).read_bytes()!=p.read_bytes() for p in [PROTOCOL,*(ROOT/"src/shared_workspace").glob("*.py")]):
        raise ValueError("The experiment runtime and protocol must match the chosen source commit")
    rows=registry()
    resources=read(PROTOCOL)["budgets"]["gpu_workers"]
    wall={k:max(resources["minimum_wall_minutes"],n) for k,n in est["standard"]["shard_wall_minutes"].items()}
    groups={s:[] for s in STAGES}
    for w in dict.fromkeys(c["world"] for c in rows):
        for stage in ("A","B"):
            key=f"{w}.{stage}"
            cohort=("priority-" if w in PRIORITY else "remaining-")+stage
            cases=[c for c in rows if c["world"]==w and c["study"][0]==stage]
            def is_primary(c):
                return c.get("outcome")=="pending" or c.get("route")=="none" or (c.get("content"),c.get("route"))==("incorrect","env")
            cases.sort(key=lambda c:not is_primary(c))
            spec={"shard":key,"world":w,"stage":stage,"cases":[c["case"] for c in cases],
                  "wall_minutes":wall[key]}
            write(root/"shards"/(key+".json"),spec)
            groups[cohort].append(key)
    plan={"git_commit":commit,"calibration_code_hash":calibrated_hash,"study_code_hash":source_id(),
          "registry_hash":digest(rows),"created_utc":utc(),"cohorts":groups,
          "model":"Qwen/Qwen3-4B-Instruct-2507","model_revision":"cdbee75f17c01a7cc42f958dc650907174af0554",
          "message_surface":PROFILE,"max_concurrent_gpus":resources["maximum_concurrent"],"same_gpu_type":resources["device"],
          "estimated_full_gpu_hours":est["standard"]["base_gpu_hours"],"caps":wall,
          "scheduler_retry_limit_per_shard":2,"pause_above_fraction_infrastructure_missing":0.05}
    write(root/"study_plan.json",plan)
    write(root/"backend.lock.json",models[0])
    write(root/"registry.json",rows)
    write(root/"queue.json",{})
    write(root/"basis_for_cost.json",est)
    annotations(root,root/"annotations")
    collect(root,root/"summary","pilot")
    return plan


def accounting(root_id):
    raw=cmd(["sacct","-X","--duplicates","-nP","-j",root_id,"-o","JobID%45,JobIDRaw,State%32,ElapsedRaw,AllocTRES"])
    result={}
    for row in csv.reader(raw.splitlines(),delimiter="|"):
        if len(row)!=5 or "_" not in row[0]:
            continue
        job,physical_id,state,sec,tres=row
        if not job.startswith(root_id+"_") or not job.split("_")[-1].isdigit():
            continue
        gres=dict(kv.split("=",1) for kv in tres.split(",") if "=" in kv)
        current=state.split()[0].rstrip("+")
        ended=result.get(job,{}).get("ended_seconds",0)
        if current in FINISHED:
            ended+=int(sec or 0)*int(gres.get("gres/gpu",0))
        result[job]={"state":current,"physical_id":physical_id,"ended_seconds":ended}
    return result


def live_tasks(job):
    try:
        lines=cmd(["squeue","--array","-h","-j",job,"-o","%F|%K|%T"])
    except subprocess.CalledProcessError as exc:
        if "invalid job id" in (exc.stderr or "").lower():
            return {}
        raise
    states={}
    for line in lines.splitlines():
        root,index,state=line.strip().split("|")
        if root==job and index.isdigit():
            states[f"{root}_{index}"]=state
    return states


def find_named_job(name,created):
    # Recover the narrow gap between successful scheduler submission and the local receipt.
    live=cmd(["squeue","-h","-u",os.environ["USER"],"-n",name,"-o","%F","--array"])
    ids={s for s in live.splitlines() if s.isdigit()}
    if not ids:
        since=datetime.fromisoformat(created).astimezone().strftime("%Y-%m-%dT00:00:00")
        past=cmd(["sacct","-X","-nP","-S",since,"-u",os.environ["USER"],"--name",name,"-o","JobID%50,JobName%60"])
        ids={row.split("|")[0].split("_")[0] for row in past.splitlines() if row.split("|")[-1]==name}
    if len(ids)>1:
        raise RuntimeError(f"Multiple scheduler jobs use receipt name {name}")
    return next(iter(ids),None)


def submit_once(receipt,args):
    if receipt.exists():
        data=read(receipt)
        if data.get("job"):
            return data["job"]
        match=find_named_job(data["name"],data["created_utc"])
        if match:
            write(receipt,{**data,"job":match})
            return match
        if not data.get("scheduler_error","").lower().startswith("sbatch: error: batch job submission failed:"):
            # A transport timeout can follow acceptance. Do not issue a second allocation blindly.
            raise RuntimeError(f"Unconfirmed scheduler submission in {receipt}")
    name="sw-"+digest([str(receipt.resolve())])[:16]
    data={"name":name,"created_utc":utc(),"arguments":[str(a) for a in args]}
    write(receipt,data)
    try:
        job=cmd(["sbatch","--parsable","--job-name="+name,*args]).split(";")[0]
    except subprocess.CalledProcessError as exc:
        # Explicit scheduler validation errors have no job; leave the error visible.
        write(receipt,{**data,"scheduler_error":exc.stderr})
        raise
    if not job.isdigit():
        raise RuntimeError("Unexpected scheduler job ID")
    write(receipt,{**data,"job":job})
    return job


def exported_status(root,case):
    p=root/"cases"/case/"run.json"
    return read(p)["execution_status"] if p.exists() else None


def snapshot(root,plan):
    attempts=Counter()
    actual=reserved=0
    queues,allocated_jobs={},{}
    outstanding=[]
    uncapped=read(root/"allocation_policy.json")["cap_seconds"] is None
    for p in sorted((root/"batches").glob("*/batch.json")):
        batch=read(p)
        rec=p.parent/"gpu-receipt.json"
        job=read(rec).get("job") if rec.exists() else None
        if not job:
            outstanding.append(p.parent)
            continue
        accounting_rows=accounting(job)
        needs_live=any(accounting_rows.get(f"{job}_{i}",{}).get("state") in ({None}|RECOVERABLE)
                       for i in range(len(batch["shards"])))
        live_states=live_tasks(job) if uncapped and needs_live else {}
        active=False
        for i,shard in enumerate(batch["shards"]):
            ident=f"{job}_{i}"
            r=accounting_rows.get(ident,{})
            state=live_states.get(ident,r.get("state","PENDING"))
            if not uncapped or (state in FINISHED and state not in RECOVERABLE):
                attempts[shard]+=1
            actual+=r.get("ended_seconds",0)
            if r.get("physical_id"):
                allocated_jobs[r["physical_id"]]=(ident,state)
            if state in FINISHED:
                status="collected" if state=="COMPLETED" else "scheduler_failed"
            else:
                active=True
                reserved+=batch["wall_minutes"]*60
                status="running" if state in {"RUNNING","COMPLETING"} else "queued"
            for cid in read(root/"shards"/(shard+".json"))["cases"]:
                prev=queues.get(cid)
                if not prev or prev["status"]!="complete":
                    saved=exported_status(root,cid)
                    result=status
                    if saved in {"complete","infrastructure_missing"}:
                        result=saved
                    elif state in FINISHED and attempts[shard]>=plan.get("scheduler_retry_limit_per_shard",2):
                        result="infrastructure_missing"
                    queues[cid]={"job":ident,"status":result,"scheduler_state":state}
        if active:
            outstanding.append(p.parent)
    for cid,row in queues.items():
        if row["status"]=="complete":
            real_job=read(root/"cases"/cid/"run.json").get("last_job")
            if real_job:
                row["job"],row["scheduler_state"]=allocated_jobs.get(real_job,(real_job,row["scheduler_state"]))
    return queues,attempts,actual,reserved,outstanding


def next_controller(root,batch_folder,gpu_job):
    # This CPU job costs no GPU time. Its own requeue and file lock make concurrent wakeups idempotent.
    return submit_once(batch_folder/"continuation.json",["--dependency=afterany:"+gpu_job,
                         "--output="+str(root/"logs"/"controller-%j.out"),root/"source/scripts/slurm/controller.sh",root])


def advance(root):
    root=root.resolve()
    policy=read(root/"allocation_policy.json")
    plan=read(root/"study_plan.json")
    cap=policy["cap_seconds"]
    if (cap is not None and cap<=0) or policy["scope"] not in {"priority","full"}:
        raise ValueError("Invalid authorization record")
    with (root/"controller.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        queues,attempts,actual,reserved,live=snapshot(root,plan)
        write(root/"queue.json",queues)
        annotations(root,root/"annotations")
        allocation={"accounted":actual,"reserved":reserved}
        summary=collect(root,root/"summary","pilot",queues,allocation)
        status={"updated_utc":utc(),"scope":policy["scope"],"cap_gpu_seconds":policy["cap_seconds"],
                "accounted_gpu_seconds":actual,"reserved_gpu_seconds":reserved,"counts":summary["status_counts"]}
        def finish(state,**extra):
            write(root/"controller_status.json",{**status,"state":state,**extra})
            print(state,extra,flush=True)
        def start(folder):
            batch=read(folder/"batch.json")
            spec=folder/"shards.list"
            write_text(spec,"".join(s+"\n" for s in batch["shards"]))
            arr=f"0-{len(batch['shards'])-1}%{min(plan['max_concurrent_gpus'],len(batch['shards']))}"
            job=submit_once(folder/"gpu-receipt.json",[
                "--requeue" if cap is None else "--no-requeue","--array="+arr,"--time="+str(batch["wall_minutes"]),"--open-mode=append",
                "--output="+str(root/"logs"/"%A_%a.out"),root/"source/scripts/slurm/gpu.sh",
                root/"source",root,"pilot",spec])
            callback=next_controller(root,folder,job)
            for index,key in enumerate(batch["shards"]):
                for cid in read(root/"shards"/(key+".json"))["cases"]:
                    if exported_status(root,cid)!="complete":
                        queues[cid]={"job":f"{job}_{index}","status":"queued"}
            write(root/"queue.json",queues)
            queued_summary=collect(root,root/"summary","pilot",queues,{"accounted":actual,"reserved":reserved+len(batch["shards"])*batch["wall_minutes"]*60})
            status["counts"]=queued_summary["status_counts"]
            finish("submitted",stage=batch["stage"],gpu_job=job,cpu_continuation=callback,
                   new_reservation_gpu_seconds=len(batch["shards"])*batch["wall_minutes"]*60)
        if live:
            folder=live[-1]
            if not (folder/"gpu-receipt.json").exists() or not read(folder/"gpu-receipt.json").get("job"):
                start(folder)
            else:
                job=read(folder/"gpu-receipt.json")["job"]
                follow=next_controller(root,folder,job)
                if os.getenv("SLURM_JOB_ID")==follow and not live_tasks(job):
                    raise RuntimeError("Waiting for the completed array's accounting records")
                finish("waiting",gpu_job=job,cpu_continuation=follow)
            return
        total=26 if policy["scope"]=="priority" else 156
        exhausted=set()
        retry_limit=plan.get("scheduler_retry_limit_per_shard",2)
        for cohort,shards in plan["cohorts"].items():
            for k in shards:
                for c in read(root/"shards"/(k+".json"))["cases"]:
                    if exported_status(root,c)=="infrastructure_missing" or (attempts[k]>=retry_limit and exported_status(root,c)!="complete"):
                        exhausted.add(c)
        if len(exhausted)/total > plan["pause_above_fraction_infrastructure_missing"]:
            finish("infrastructure_threshold",missing=sorted(exhausted))
            return
        for stage in STAGES:
            if policy["scope"]=="priority" and stage.startswith("remaining"):
                continue
            todo=[]
            for k in plan["cohorts"][stage]:
                ids=read(root/"shards"/(k+".json"))["cases"]
                if attempts[k]<retry_limit and any(exported_status(root,c)!="complete" and c not in exhausted for c in ids):
                    todo.append(k)
            if not todo:
                continue
            # Submit homogeneous wall limits. The reported hard reservation uses each array member's full time limit.
            minutes=plan["caps"][todo[0]]
            selected=[k for k in todo if plan["caps"][k]==minutes]
            if cap is not None:
                remaining=(cap-actual-reserved)//(60*minutes)
                if remaining<=0:
                    finish("budget_limit",next_stage=stage,remaining_seconds=cap-actual-reserved)
                    return
                selected=selected[:int(remaining)]
            folder=root/"batches"/f"{len(list((root/'batches').glob('*/batch.json'))):03d}-{stage}"
            write(folder/"batch.json",{"stage":stage,"shards":selected,"wall_minutes":minutes,"created_utc":utc()})
            start(folder)
            return
        from audit import audit_study
        audited=audit_study(root)
        write(root/"replay_audit.json",audited)
        finish("finished" if not exhausted else "finished_with_gaps",missing=sorted(exhausted),
               replayed=audited["verified_cases"],replayed_partial=audited["verified_partial_cases"])


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("operation",choices=["prepare","submit","advance","status"])
    ap.add_argument("root",type=Path)
    ap.add_argument("--projection",type=Path)
    limits=ap.add_mutually_exclusive_group()
    limits.add_argument("--cap-hours",type=float)
    limits.add_argument("--unlimited",action="store_true")
    ap.add_argument("--scope",choices=["priority","full"])
    a=ap.parse_args()
    root=a.root.resolve()
    if a.operation=="prepare":
        if not a.projection:
            ap.error("prepare requires --projection")
        print(prepare(root,a.projection)["git_commit"])
    elif a.operation=="submit":
        if not a.unlimited and not (a.cap_hours and a.cap_hours>0 and a.scope):
            ap.error("submit takes --unlimited or a positive --cap-hours and --scope")
        scope=a.scope or "full"
        cap=None if a.unlimited else int(a.cap_hours*3600)
        p=root/"allocation_policy.json"
        if p.exists():
            existing=read(p)
            if existing["cap_seconds"]!=cap or existing["scope"]!=scope:
                raise ValueError("Existing authorization differs")
        else:
            write(p,{"scope":scope,"cap_seconds":cap,"mode":"uncapped" if a.unlimited else "capped",
                     "approved_utc":utc(),"message_surface":PROFILE})
        (root/"logs").mkdir(exist_ok=True)
        advance(root)
    elif a.operation=="advance":
        advance(root)
    else:
        queues,attempts,actual,reserved,_=snapshot(root,read(root/"study_plan.json"))
        write(root/"queue.json",queues)
        print(collect(root,root/"summary","pilot",queues,{"accounted":actual,"reserved":reserved})["status_counts"],
              "gpu_seconds",actual,"reserved_seconds",reserved)
