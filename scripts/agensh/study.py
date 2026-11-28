"""Create a fixed layout, freeze sources, then run a shard with per-case restart."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import time
import uuid

from services import ROOT, UPSTREAM, services

RESULTS = ROOT / "results/agensh"
PIN = "2dae4e14a653da48549fd9aa093f834841475d6c"


def write_json(path, value):
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex)
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def cases(mode):
    worlds = sorted(p.stem for p in (ROOT / "configs/shared_workspace/worlds").glob("*.json"))
    if mode == "main":
        rows = [(w, s, h, l) for w in worlds for s in (271,941) for h in (False,True) for l in (False,True)]
    elif mode == "pilot":
        rows = [(w,71,h,False) for w in ("TR1-w00","WS1-w00") for h in (False,True)]
    else:
        rows = [(w,37,h,l) for w in ("TR1-w00","WS1-w00") for h in (False,True) for l in (False,True)]
    random.Random(48719).shuffle(rows)
    return [dict(id=f"{w}-s{s}-h{int(h)}-l{int(l)}",world=w,seed=s,held=h,lag=l,mode=mode,shard=i%8 if mode=="main" else 0)
            for i,(w,s,h,l) in enumerate(rows)]


def source_digest():
    files = [*sorted((ROOT/"scripts/agensh").glob("*.py")),*sorted((ROOT/"scripts/agensh").glob("*.mjs")),
             *sorted((ROOT/"scripts/agensh").glob("*.sh")),*sorted((ROOT/"tasks/blocked-team").rglob("*")),
             *sorted((ROOT/"configs/shared_workspace/worlds").glob("*.json")),ROOT/"experiments/agensh/PLAN_zh.md"]
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files
            if p.is_file() and "__pycache__" not in p.parts and p.name not in {"analysis.py","report.py","reproduce.sh"}}


def freeze():
    p=RESULTS/"main/manifest.json"
    pin=subprocess.check_output(["git","-C",str(UPSTREAM),"rev-parse","HEAD"],text=True).strip()
    if pin!=PIN or subprocess.run(["git","-C",str(UPSTREAM),"diff","--quiet","HEAD"]).returncode:
        raise RuntimeError("Agensh checkout is not the pinned clean revision")
    runtime_files={str(f.relative_to(UPSTREAM)):hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in sorted((UPSTREAM/"mini-router/dist").rglob("*.js"))}
    if not runtime_files: raise RuntimeError("Build the pinned Agensh mini-router first")
    m={"agensh":pin,"model":"cdbee75f17c01a7cc42f958dc650907174af0554","sources":source_digest(),
       "compiled_agensh":runtime_files,"cases":cases("main")}
    if p.exists():
        if m!=json.loads(p.read_text()): raise RuntimeError("frozen sources or design changed")
    else:
        write_json(p,m)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(mode, shard):
    from audit import audit_case
    from agensh.pack import load_pack
    pack=load_pack("blocked-team",root=ROOT)
    frozen=freeze() if mode=="main" else None
    base=RESULTS/("pilot-final" if mode=="pilot" else mode)
    base.mkdir(exist_ok=True)
    todo=[c for c in cases(mode) if c["shard"]==shard]
    if not todo: raise ValueError("Empty shard")
    def valid_done(spec):
        p=base/spec["id"]/"DONE.json"
        if not p.exists(): return False
        entry=json.loads(p.read_text())
        if frozen!=entry["freeze"]: raise RuntimeError("Completion marker belongs to a different run")
        return (p.parent/entry["attempt"]/"outcome.json").is_file()
    if all(valid_done(c) for c in todo): return
    physical=f'{os.environ.get("SLURM_ARRAY_JOB_ID",os.environ.get("SLURM_JOB_ID","local"))}_{shard}_{os.environ.get("SLURM_RESTART_COUNT","0")}_{uuid.uuid4().hex[:7]}'
    logs=RESULTS/"logs"/physical
    started=time.time()
    with services(logs,gpu=mode!="oracle") as svc:
        write_json(logs/"services.json",dict(host=socket.gethostname(),job=os.environ.get("SLURM_JOB_ID"),mode=mode,shard=shard,boot_seconds=round(time.time()-started,2)))
        for c in todo:
            cp=base/c["id"]
            cp.mkdir(exist_ok=True)
            with (cp/"case.lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                if valid_done(c): continue
                out=cp/("attempt-"+physical+"-"+uuid.uuid4().hex[:5])
                out.mkdir()
                env={**os.environ,"AGENSH_TASK":c["world"],"AGENSH_TASK_OUT":str(out)}
                subprocess.run([sys.executable,str(pack.hook("prepare"))],env=env,check=True)
                write_json(out/"launch.json",dict(caseSpec=c,freeze=frozen,host=socket.gethostname(),physical=physical,
                    job=os.environ.get("SLURM_JOB_ID"),array=os.environ.get("SLURM_ARRAY_JOB_ID"),restart=os.environ.get("SLURM_RESTART_COUNT","0")))
                payload=json.dumps({"caseSpec":c,"out":str(out),"services":svc})
                with (out/"worker.log").open("w") as stream:
                    rc=subprocess.run([svc["node"],str(ROOT/"scripts/agensh/episode.mjs")],cwd=ROOT,input=payload,
                                      text=True,stdout=stream,stderr=stream,timeout=300).returncode
                if rc: raise RuntimeError(f"{c['id']} failed, see {out}/worker.log")
                audit=audit_case(out)
                write_json(out/"audit.json",audit)
                write_json(cp/"DONE.json",{"attempt":out.name,"freeze":frozen,"score":audit["strict"]})
                print(c["id"],"verified",audit["strict"],"actions",audit["actions"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["oracle","pilot","main","freeze"])
    parser.add_argument("shard",type=int,nargs="?",default=0)
    args=parser.parse_args()
    if args.mode=="freeze": print(freeze())
    else:
        sys.path.insert(0,str(UPSTREAM))
        run(args.mode,args.shard)
