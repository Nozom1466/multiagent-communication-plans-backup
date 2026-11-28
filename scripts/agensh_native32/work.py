"""Run one independent native team at a time over the same four prewarmed L40S endpoints."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

from design import BASE, COHORTS, HERE, HIST, MODELS, NODE, OUT, PRIMARY, PROGRAM, REGISTRY, ROOT, UPSTREAM, canonical, immutable, read, sha, verify_base, write

os.environ["AGENSH_SCALE_REPO"]=str(ROOT)
sys.path.insert(0,str(BASE))
sys.path.insert(0,str(UPSTREAM))
sys.path.insert(0,str(ROOT/"scripts/agensh_scale"))
# Native source-bundle hashes are checked on each launch. No external model-server configuration is accepted.
sys.path.insert(0,str(HERE))


def runtime_files():
    fixed=[OUT/"manifest.json",HERE/"design.py",HERE/"work.py",HERE/"worker.sh",HERE/"submit.sh",HERE/"routing.patch",
           HERE/"serving.py",HERE/"phi3_tools.jinja",HERE/"acceptance.py",HERE/"budget.py",REGISTRY,PRIMARY,HIST/"manifest.json",
           BASE/"services_scale.py",ROOT/"scripts/agensh_scale/verify.py",COHORTS]
    fixed += [PROGRAM/n for n in ("episode.mjs","scale.mjs","domain.mjs")]
    fixed += list(sorted((ROOT/"tasks/blocked-team").rglob("*.py")))+[ROOT/"tasks/blocked-team/pack.toml"]
    fixed += sorted((ROOT/"configs/shared_workspace/worlds").glob("*.json"))
    return {str(p.relative_to(ROOT)):sha(p) for p in fixed}


def fingerprint():
    files=runtime_files()
    return hashlib.sha256(canonical(files)).hexdigest(),files


def completed(home, expected, deep=True):
    f=home/"DONE.json"
    if not f.exists():return False
    marker=read(f)
    if marker["source"]!=expected:return False
    if home.parent.name=="main" and marker["freeze"]!=sha(OUT/"freeze.json"):return False
    src=home/marker["attempt"]
    return all((sha(src/name)==val if deep else (src/name).is_file()) for name,val in marker["files"].items())


def freeze():
    verify_base()
    key,files=fingerprint()
    all_cases=read(OUT/"manifest.json")
    evidence={}
    for c in all_cases["pilot_cases"]:
        home=OUT/"pilot"/c["id"]
        if not completed(home,key):raise RuntimeError(f"Independent-seed native pilot pending or stale: {c['id']}")
        done=read(home/"DONE.json")
        evidence[c["id"]]=sha(home/"DONE.json")
        audit=read(home/done["attempt"]/"audit.json")
        assert audit["workers"]==32 and audit["decisions"]>=32
    registry=read(REGISTRY)
    for alias in MODELS:
        f=OUT/"model_calibration"/alias/"verified.json"
        probe=read(f)
        if probe["alias"]!=alias or probe["server"]["revision"]!=registry[alias]["revision"] or probe["formal"] or probe["seat_count"]!=0:
            raise ValueError("Endpoint calibration does not match the frozen registry")
        if alias=="phi" and probe["adapter_sha256"]!=sha(HERE/"phi3_tools.jinja"):
            raise ValueError("Phi probe used another tool template")
        for name,meta in registry[alias]["files"].items():
            if (Path(registry[alias]["path"])/name).stat().st_size!=meta["bytes"]:
                raise ValueError(f"Local registry size mismatch: {alias}/{name}")
        evidence["model/"+alias]=sha(f)
    schema=OUT/"model_calibration/schema_audit.json"
    extracts=read(schema)["models"]
    if set(extracts)!=set(MODELS) or any(row["matches"]!=row["unique_ordered_menus"] or row["matches"]<=0 for row in extracts.values()):
        raise ValueError("Per-model schema coverage incomplete")
    evidence["model/tool_schemas"]=sha(schema)
    from budget import plan
    immutable(OUT/"allocation_plan.json",canonical(plan())+b"\n")
    stamp=canonical(dict(source=key,files=files,pilot_evidence=evidence))+b"\n"
    for name in files:
        immutable(OUT/"source"/name,(ROOT/name).read_bytes())
    immutable(OUT/"freeze.json",stamp)
    return hashlib.sha256(stamp).hexdigest()


def model_metrics(route):
    # Server-side queue residence is distinct from the request/response wait recorded by the actor.
    group = re.compile(r"^vllm:(request_(queue|inference|prefill|decode)_time_seconds_(sum|count)|e2e_request_latency_seconds_(sum|count)|request_success_total|prompt_tokens_total|generation_tokens_total)(?:\{[^}]*\})?\s+(\S+)")
    with urllib.request.urlopen(route["url"]+"/metrics",timeout=8) as response:
        text=response.read().decode()
    values={}
    for line in text.splitlines():
        hit=group.match(line)
        if hit:
            name,value=hit.group(1),float(hit.groups()[-1])
            values[name]=values.get(name,0)+value
    if not any("queue_time" in x for x in values):
        raise RuntimeError("Missing vLLM queue histogram")
    return values


def metrics(routes):
    with ThreadPoolExecutor(max_workers=4) as exc:
        fs={m:exc.submit(model_metrics,r) for m,r in routes.items()}
        return {m:f.result() for m,f in fs.items()}


def settled_metrics(routes, totals):
    # Metrics can be flushed after the last HTTP response. Wait before opening the next episode.
    until=time.monotonic()+30
    while True:
        data=metrics(routes)
        counts={m:v.get("request_queue_time_seconds_count",0) for m,v in data.items()}
        if counts==totals:
            return data
        if any(counts[m]>totals[m] for m in totals) or time.monotonic()>until:
            raise ValueError(f"vLLM request counters disagree: observed={counts} expected={totals}")
        time.sleep(0.5)


def check_historical_fields(case, path, registration):
    if case["mode"]!="main":
        return
    with (path/"events.jsonl").open() as file:
        setup=json.loads(file.readline()); inp=json.loads(file.readline())
    if setup["kind"]!="setup" or inp["kind"]!="input":
        raise ValueError("Missing native setup or first model input")
    src=dict(focal=setup["focal"],resolvers=setup["resolvers"],common=inp["messages"][0]["content"],
             workers={r:{k:w[k] for k in ("job","assignment","tools")} for r,w in setup["workers"].items()})
    target=registration["science"][f"{case['world']}/{case['seed']}"]
    if sha(path/"fixture.json")!=target["fixture_sha256"] or hashlib.sha256(canonical(src)).hexdigest()!=target["sha256"]:
        raise ValueError("Historical and live role, authority, tool schema or fixture mismatch")


def accept(home, dest, case, registration, source, frozen):
    from acceptance import audit
    check_historical_fields(case,dest,registration)
    outcome = read(dest/"outcome.json")
    if outcome["caseSpec"] != case:
        raise ValueError("Case manifest mismatch")
    metadata=audit(dest)
    write(dest/"audit.json",metadata)
    if not (dest/"serving_metrics.json").is_file():
        # A preemption between episode completion and the Prometheus snapshot cannot invalidate raw scientific outcomes.
        write(dest/"serving_metrics.json",dict(before=None,after=None,missing_reason="Process interrupted after complete native episode; HTTP event timings retained"))
    names=("events.jsonl","outcome.json","fixture.json","launch.json","audit.json","serving_metrics.json")
    digests={name:sha(dest/name) for name in names}
    if (home/"DONE.json").exists():
        if case["mode"]=="main":raise ValueError("Contradictory completion marker for frozen formal run")
        old=(home/"DONE.json").read_bytes()
        immutable(home/("prior-marker-"+hashlib.sha256(old).hexdigest()+".json"),old)
    write(home/"DONE.json",dict(id=case["id"],freeze=frozen,source=source,attempt=dest.name,files=digests,
          event_bytes=(dest/"events.jsonl").stat().st_size,finished=time.time()))
    print(case["id"],"verified",metadata["workers"],metadata["decisions"],metadata["strict"],flush=True)

def run_shard(mode,shard):
    from agensh.pack import load_pack
    from services_scale import services
    from serving import model_services
    source,files=fingerprint()
    if mode=="main":
        stamp=read(OUT/"freeze.json")
        assert stamp["source"]==source and stamp["files"]==files
        frozen=sha(OUT/"freeze.json")
    else:frozen=None
    reg=read(OUT/"manifest.json")
    cases=[c for c in reg["cases" if mode=="main" else "pilot_cases"] if c["shard"]==shard]
    assert len(cases)==(12 if mode=="main" else 4)
    work=OUT/mode
    work.mkdir(exist_ok=True,parents=True)
    shared=OUT/"shards"/(mode+"-"+str(shard));shared.mkdir(parents=True,exist_ok=True)
    with (shared/"lock").open("ab") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for c in cases:
            home=work/c["id"]
            if completed(home,source):continue
            for dest in sorted(home.glob("attempt-*")):
                if not (dest/"launch.json").is_file() or not (dest/"outcome.json").is_file():continue
                old=read(dest/"launch.json")
                if old["source"]==source and old["freeze"]==frozen:
                    accept(home,dest,c,reg,source,frozen);break
        missing=[c for c in cases if not completed(work/c["id"],source)]
        if not missing:return
        job=os.environ.get("SLURM_JOB_ID","local")
        attempt=job+"-"+uuid.uuid4().hex[:10]
        logs=OUT/"logs"/attempt
        logs.mkdir(parents=True,exist_ok=False)
        gpu=subprocess.check_output(["nvidia-smi","--query-gpu=name,uuid,memory.total,driver_version","--format=csv,noheader"],text=True).splitlines()
        if len(gpu)!=4 or not all(x.startswith("NVIDIA L40S,") for x in gpu):
            raise RuntimeError(f"Expected identical 4 x L40S allocation: {gpu}")
        launch=dict(tag=attempt,job=job,host=socket.gethostname(),start=time.time(),gpu=gpu,
                    restart_count=os.getenv("SLURM_RESTART_COUNT","0"),requested=MODELS,
                    cpu=len(os.sched_getaffinity(0)),cases=[c["id"] for c in missing],frozen=frozen,source=source)
        write(logs/"execution.json",launch)
        pack=load_pack("blocked-team",ROOT)
        with ExitStack() as stack:
            # The infrastructure stack runs the original MySQL/Mattermost/Agensh init; its built-in single Qwen process is disabled.
            routes=stack.enter_context(model_services(logs/"models",MODELS))
            svc=stack.enter_context(services(logs/"native",gpu=False))
            if set(routes)!=set(MODELS):raise RuntimeError("All four warmed endpoints required")
            write(logs/"ready.json",dict(start=launch["start"],ready=time.time(),models={k:r["model"] for k,r in routes.items()}))
            cumulative={m:1 for m in MODELS}
            pre=settled_metrics(routes,cumulative)
            for c in missing:
                home=work/c["id"];home.mkdir(exist_ok=True)
                if completed(home,source):continue
                dest=home/("attempt-"+attempt);dest.mkdir()
                write(dest/"launch.json",dict(caseSpec=c,freeze=frozen,source=source,physical=attempt,job=job,
                        host=launch["host"],fixed_allocation=gpu,all_prepared_endpoints={k:r["model"] for k,r in routes.items()},
                        warmup_hashes={k:sha(logs/"models"/(k+".warmup.json")) for k in MODELS},began=time.time()))
                subprocess.run([sys.executable,str(pack.hook("prepare"))],check=True,
                               env={**os.environ,"AGENSH_TASK":c["world"],"AGENSH_TASK_OUT":str(dest)})
                with (dest/"worker.log").open("w") as log:
                    subprocess.run([NODE,str(PROGRAM/"episode.mjs")],input=json.dumps(dict(out=str(dest),caseSpec=c,
                             services={**svc,"model_routes":routes})),cwd=ROOT,text=True,stdout=log,stderr=log,timeout=420,check=True)
                with (dest/"events.jsonl").open() as events:
                    for line in events:
                        row=json.loads(line)
                        if row["kind"]=="response":cumulative[row["model_key"]]+=1
                post=settled_metrics(routes,cumulative)
                write(dest/"serving_metrics.json",dict(before=pre,after=post))
                pre=post
                accept(home,dest,c,reg,source,frozen)
        write(logs/"completed.json",dict(finished=time.time(),episodes=len(missing)))


def pending(stage):
    source,_=fingerprint()
    cases=[c for c in read(OUT/"manifest.json")["cases"] if c["stage"]==stage]
    print(",".join(map(str,sorted({c["shard"] for c in cases if not completed(OUT/"main"/c["id"],source)}))))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    sp=p.add_subparsers(dest="cmd",required=True)
    action=sp.add_parser("worker");action.add_argument("mode",choices=("main","pilot"));action.add_argument("shard",type=int)
    action=sp.add_parser("pending");action.add_argument("stage",choices=("pure","mixed"))
    sp.add_parser("freeze")
    a=p.parse_args()
    if a.cmd=="worker":run_shard(a.mode,a.shard)
    elif a.cmd=="pending":pending(a.stage)
    else: print(freeze())
