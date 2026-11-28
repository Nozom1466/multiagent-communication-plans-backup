"""Schedule the native 32-seat verification-priority study, preserving per-episode receipts across preemption."""
import argparse
import csv
from datetime import datetime, timezone
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from resource_estimate import estimate


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = REPO / "results/agensh/review32"
BOARD_PYTHON = REPO / "results/agensh/runtime/board-env/bin/python"
STAGES = ("pilot", "pure", "mixed")
COUNTS = {"pilot": 4, "pure": 96, "mixed": 264}
SHARDS = {"pilot": [0], "pure": list(range(8)), "mixed": list(range(8,30))}
INFRA = {"PREEMPTED", "TIMEOUT", "NODE_FAIL", "BOOT_FAIL"}
ACTIVE = {"PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED", "REQUEUED"}


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as target:
        json.dump(data, target, sort_keys=True, separators=(",",":"))
        target.write("\n")
        target.flush()
        os.fsync(target.fileno())
    os.replace(target.name, path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args):
    proc = subprocess.run(args, cwd=REPO, text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError(f"{args[0]} {args[1:]} [{proc.returncode}] {(proc.stderr or proc.stdout)[-1600:]}")
    return proc.stdout.strip()


def work(*args):
    return run([str(BOARD_PYTHON), str(HERE/"work.py"), *map(str,args)])


def design(*args):
    return run([str(BOARD_PYTHON), str(HERE/"review_design.py"), *args])


def manifest():
    doc = read(OUT/"manifest.json")
    submitted = {"pilot":doc["pilot_cases"], **{
        stage:[c for c in doc["cases"] if c["stage"]==stage] for stage in ("pure","mixed")}}
    for stage, cases in submitted.items():
        if len(cases)!=COUNTS[stage] or len({c["id"] for c in cases})!=COUNTS[stage]:
            raise ValueError(f"Unregistered or duplicate {stage} cases")
        if sorted({c["shard"] for c in cases})!=SHARDS[stage]:
            raise ValueError(f"Unexpected {stage} shard assignment")
    return submitted


def case_dir(stage, case):
    return OUT/("pilot" if stage=="pilot" else "main")/case["id"]


def ledger():
    path = OUT/"schedule_state.json"
    return read(path) if path.exists() else {"schema":1, "jobs":[], "releases":{}}


def write_jobs(book):
    save(OUT/"schedule_state.json",book)
    path=OUT/"jobs.tsv"
    rows=[[str(e["id"]),e["stage"],",".join(map(str,e["shards"])),e["depends"] or "none"]
          for e in book["jobs"] if e.get("id")]
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",newline="") as f:
        csv.writer(f,delimiter="\t",lineterminator="\n").writerows(rows)
    tmp.replace(path)


def find_named(jobname, start):
    queue=run(["squeue","-h","-r","-u",getpass.getuser(),"-n",jobname,"-o","%F"])
    ids=set(queue.splitlines())-{""}
    if not ids:
        hist=run(["sacct","-X","-D","--array","-nP","-S",start,"--name="+jobname,"-o","JobID%48,JobName%72"])
        ids={r.split("|")[0].partition("_")[0] for r in hist.splitlines() if r.split("|")[-1]==jobname}
    if len(ids)>1 or any(not v.isdigit() for v in ids):
        raise RuntimeError(f"Ambiguous previous submission {jobname}: {ids}")
    return next(iter(ids),None)


def submit(book, stage, shards, dependency=None, gate=False):
    attempts=[e for e in book["jobs"] if e["stage"]==stage]
    if attempts and "id" not in attempts[-1]:
        item=attempts[-1]
    else:
        idx=len(attempts)+1
        name=f"rv32-{sha(OUT/'manifest.json')[:8]}-{stage}-{idx:02d}"
        item=dict(stage=stage,shards=list(shards),depends=dependency,held=gate,name=name,created=now(),
                  query_since=datetime.now().strftime("%Y-%m-%d"))
        book["jobs"].append(item)
        write_jobs(book)
    job=find_named(item["name"],item["query_since"])
    if not job:
        args=["sbatch","--parsable","--job-name="+item["name"],"--chdir="+str(REPO),"--time=45","--time-min=9",
              "--output="+str(OUT/"logs"/"slurm-%A-%a.out")]
        if stage!="pilot":
            args+=["--array="+",".join(map(str,item["shards"]))+"%6"]
        if item["held"]:
            args+=["--hold"]
        if item["depends"]:
            args+=["--dependency=afterany:"+item["depends"],"--kill-on-invalid-dep=no"]
        args += [str(HERE/"worker.sh"),"pilot" if stage=="pilot" else "main"]
        (OUT/"logs").mkdir(parents=True,exist_ok=True)
        job=run(args).split(";")[0]
        if not job.isdigit():
            raise RuntimeError(f"Unrecognized allocation receipt: {job}")
    item["id"]=job
    item["recorded"]=now()
    write_jobs(book)
    return job


def job_status(book):
    ids=[e["id"] for e in book["jobs"] if e.get("id")]
    if not ids:
        return [],[]
    batch=",".join(ids)
    # Query our user, then filter by registered IDs. Slurm rejects lists containing old purged job IDs.
    queue=run(["squeue","-h","-r","-u",getpass.getuser(),"-o","%F|%i|%T|%r|%E"])
    live=[l.split("|") for l in queue.splitlines() if l.split("|",1)[0] in ids]
    raw=run(["sacct","-X","-D","--array","-nP","-j",batch,"-o",
             "JobIDRaw,JobID%48,State%50,Restarts,Submit,Start,End,ElapsedRaw,AllocTRES%200,NodeList%80,ExitCode"])
    physical=[]
    stages={e["id"]:e["stage"] for e in book["jobs"] if e.get("id")}
    for l in raw.splitlines():
        rid,sub,state,restart,submitted,started,ended,secs,res,node,code=l.split("|")
        base=sub.partition("_")[0]
        resources=dict(t.split("=",1) for t in res.split(",") if "=" in t)
        gpus=int(resources.get("gres/gpu",0))
        if gpus and (gpus!=4 or resources.get("gres/gpu:l40s")!="4"):
            raise RuntimeError(f"Unexpected study hardware for {sub}: {res}")
        physical.append(dict(id=sub,raw=rid,stage=stages[base],state=state,restarts=int(restart),submit=submitted,
                             start=started,end=ended,wall_seconds=int(secs),gpu_seconds=int(secs)*gpus,
                             allocation=res,node=node,exit_code=code))
    return live,physical


def gate(stage, cases):
    path=OUT/f"{stage}_scheduler_certificate.json"
    marker_paths={c["id"]:case_dir(stage,c)/"DONE.json" for c in cases}
    if not all(p.is_file() for p in marker_paths.values()):
        return False
    paired_hashes={}
    if stage=="pilot":
        control=OUT.parent/"native32"
        for case_id, review_marker in marker_paths.items():
            control_marker=control/"pilot"/case_id/"DONE.json"
            if not control_marker.is_file():
                return False
            paired_hashes[case_id]={"cooperative":sha(control_marker),"review_first":sha(review_marker)}
    if path.exists():
        cert=read(path)
        valid=(cert["freeze"]==sha(OUT/"freeze.json") and cert["manifest"]==sha(OUT/"manifest.json")
               and cert["selected"]=={k:sha(p) for k,p in marker_paths.items()})
        if not valid:
            raise RuntimeError(f"Selected {stage} evidence changed")
        if stage!="pilot":
            return True
        if "calibration_pairs" in cert:
            if (cert["calibration_pairs"]!=paired_hashes or cert["control_freeze"]!=sha(control/"freeze.json")
                    or len(cert.get("common_runtime_sha256", ""))!=64):
                raise RuntimeError("The independently verified cross-arm pilot evidence changed")
            return True
    extra={}
    if stage=="pilot":
        work("verify","pilot")
        work("freeze")
        from analysis import MatchedRuntime, verify_pilots
        from review_design import digest
        runtime=MatchedRuntime("pilot")
        verify_pilots(runtime,read(OUT/"manifest.json"))
        profiles={digest(profile) for _,_,_,profile in runtime.allocations.values()}
        if len(profiles)!=1:
            raise RuntimeError("The eight pilot records do not share one execution profile")
        for arm,root in (("cooperative",control),("review_first",OUT)):
            frozen=read(root/"freeze.json")["pilot_evidence"]
            if any(pair[arm]!=frozen[case_id] for case_id,pair in paired_hashes.items()):
                raise RuntimeError(f"{arm} pilot markers changed during cross-arm verification")
        extra=dict(calibration_pairs=paired_hashes,common_runtime_sha256=profiles.pop(),
                   control_freeze=sha(control/"freeze.json"))
    else:
        for shard in SHARDS[stage]:
            work("verify","main",shard)
    if work("pending",stage):
        raise RuntimeError(f"{stage} still has unchecked cases")
    save(path,dict(time=now(),stage=stage,expected=COUNTS[stage],freeze=sha(OUT/"freeze.json"),
                   manifest=sha(OUT/"manifest.json"),selected={k:sha(p) for k,p in marker_paths.items()},**extra))
    return True


def slurm_fields(job):
    raw=run(["scontrol","show","job","-o",job])
    return dict(t.split("=",1) for t in raw.split() if "=" in t)


def release(book, item, rows, certificate):
    for _,job,state,reason,_ in rows:
        if state!="PENDING" or job in book["releases"]:
            continue
        details=slurm_fields(job)
        if details.get("JobState")!="PENDING":
            continue
        dep=details.get("Dependency","(null)")
        permitted={f"afterany:{item['depends']}{suffix}" for suffix in ("(unfulfilled)","_*(unfulfilled)","(fulfilled)","_*(fulfilled)")}
        if dep not in ("(null)","None") and dep not in permitted:
            raise RuntimeError(f"Unexpected scheduler dependency {job}: {dep}")
        if dep in permitted:
            run(["scontrol","update","JobId="+job,"Dependency="])
        if details.get("Reason")=="JobHeldUser":
            run(["scontrol","release",job])
        after=slurm_fields(job)
        if after.get("Dependency","(null)") not in ("(null)","None") or after.get("Reason")=="JobHeldUser":
            raise RuntimeError(f"Stage job is still held {job}")
        book["releases"][job]=dict(at=now(),previous_dependency=dep,before=details.get("Reason"),
                                    after=after.get("Reason"),certificate=sha(certificate))
        write_jobs(book)


def stage_states(physical, base):
    last={}
    for r in physical:
        if r["id"].partition("_")[0]!=base:continue
        p=last.get(r["id"])
        if p is None or (r["submit"],r["restarts"])>=(p["submit"],p["restarts"]):
            last[r["id"]]=r
    return {r["state"].split()[0] for r in last.values()}


def launch():
    design("initialize")
    work("preflight")
    manifest()
    book=ledger()
    for stage,prev in (("pilot",None),("pure","pilot"),("mixed","pure")):
        prior=next((e for e in reversed(book["jobs"]) if e["stage"]==stage and "id" in e),None)
        if prior is not None:
            continue
        dep=next((e["id"] for e in reversed(book["jobs"]) if e["stage"]==prev and "id" in e),None)
        submit(book,stage,SHARDS[stage],dep,gate=stage!="pilot")
    return {i["stage"]:i["id"] for i in book["jobs"]}


def tick():
    cases=manifest()
    book=ledger()
    live,phys=job_status(book)
    complete={stage:sum((case_dir(stage,c)/"DONE.json").is_file() for c in rows) for stage,rows in cases.items()}
    hours={s:sum(r["gpu_seconds"] for r in phys if r["stage"]==s)/3600 for s in STAGES}
    save(OUT/"accounting.json",dict(at=now(),complete=complete,gpu_hours=hours,physical=phys,live=live))
    certified={}
    for stage in STAGES:
        if complete[stage]!=COUNTS[stage] or not gate(stage,cases[stage]):
            break
        certified[stage]=True
    for stage,prev in (("pilot",None),("pure","pilot"),("mixed","pure")):
        items=[e for e in book["jobs"] if e["stage"]==stage]
        if not items or "id" not in items[-1]:
            raise RuntimeError(f"Missing job receipt for {stage}; run launch to reclaim the existing submission")
        item=items[-1];job=item["id"];active=[r for r in live if r[0]==job]
        if prev and not certified.get(prev):
            continue
        if item["held"] and active:
            release(book,item,active,OUT/f"{prev}_scheduler_certificate.json")
        if certified.get(stage) or active:
            continue
        terminal=stage_states(phys,job)
        if not terminal or terminal & ACTIVE:
            continue
        if terminal & INFRA and terminal <= INFRA | {"COMPLETED"}:
            raw=work("pending",stage)
            missing=[int(i) for i in raw.split(",") if i.strip()]
            if missing:
                submit(book,stage,missing)
        else:
            raise RuntimeError(f"Inspect {stage} attempt {job}: {sorted(terminal)}; scientific failures and user cancellations are retained")
    state=dict(state="running",complete=complete,certified=sorted(certified),gpu_hours=hours,live=len(live))
    if len(certified)==3 and not live:
        expected=sum(COUNTS.values())
        if sum(complete.values())!=expected:raise RuntimeError("Incomplete final cohort")
        state.update(state="complete")
    try:
        resource_file=OUT/"resource_estimate.json"
        pilot=read(OUT/"pilot_scheduler_certificate.json") if certified.get("pilot") else None
        snapshot=read(resource_file) if resource_file.exists() else {}
        if not snapshot or (pilot and snapshot.get("review_certified_at")!=pilot["time"]) or state["state"]=="complete":
            save(resource_file,estimate(OUT,pilot))
    except (OSError,ValueError,KeyError) as exc:
        state["resource_estimate_error"]=str(exc)
    return state


def main(mode):
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/("submission.lock" if mode=="launch" else "controller.lock")).open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        if mode=="launch":
            print(json.dumps(launch(),sort_keys=True));return
        while True:
            try:
                with (OUT/"submission.lock").open("a") as table:
                    fcntl.flock(table,fcntl.LOCK_EX)
                    state=tick()
            except Exception as exc:
                state=dict(state="requires_attention",error=f"{type(exc).__name__}: {exc}")
            save(OUT/"controller.json",dict(at=now(),pid=os.getpid(),**state))
            if mode=="once" or state["state"]=="complete":return
            time.sleep(35)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["launch","watch","once"])
    main(p.parse_args().mode)
