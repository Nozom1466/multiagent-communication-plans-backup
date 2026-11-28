"""Run the preregistered dependency variant under the original service stack."""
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
from make_variant import BASE,HERE,OUT,PROGRAM,ROOT

sys.path.insert(0,str(BASE))
from services import services,UPSTREAM
from study import write_json
sys.path.insert(0,str(UPSTREAM))
from agensh.pack import load_pack

REGIMES=("full","no_dm","no_channel","no_board","no_card","no_inbound")
def schedule(mode):
    worlds=sorted(p.stem for p in (ROOT/"configs/shared_workspace/worlds").glob("*.json"))
    if mode!="main": worlds=["TR1-w00","WS1-w00"]
    regimes=(REGIMES if mode!="pilot" else ("full","no_inbound"))
    seeds={"main":[617,1223],"pilot":[91],"check":[53]}[mode]
    rows=[(w,s,r) for w in worlds for s in seeds for r in regimes]
    random.Random(77481).shuffle(rows)
    return [dict(id=f"{w}-s{s}-{r}",world=w,seed=s,held=True,lag=False,regime=r,mode=mode,shard=i%8 if mode=="main" else 0)
            for i,(w,s,r) in enumerate(rows)]


def freeze():
    p=OUT/"manifest.json"
    files=[HERE/"run.py",HERE/"verify.py",HERE/"dependency.patch",HERE/"make_variant.py",HERE/"worker.sh",
           ROOT/"experiments/agensh/dependency/PLAN_zh.md",PROGRAM/"domain.mjs",PROGRAM/"episode.mjs",PROGRAM/"audit.py",
           ROOT/"results/agensh/main/manifest.json"]
    sources={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    parent=json.loads((ROOT/"results/agensh/main/manifest.json").read_text())
    for name,expected in parent["sources"].items(): assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected
    m=dict(cases=schedule("main"),sources=sources)
    if p.exists():
        if m!=json.loads(p.read_text()):raise RuntimeError("Supplemental freeze mismatch")
    else:
        from verify import audit
        for mode in ("check","pilot"):
            for case in schedule(mode):
                folder=OUT/(mode+"-final")/case["id"]
                marker=json.loads((folder/"DONE.json").read_text())
                audit(folder/marker["attempt"])
        write_json(p,m)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(mode,shard):
    from verify import audit
    pack=load_pack("blocked-team",ROOT)
    frozen=freeze() if mode=="main" else None
    tasks=[c for c in schedule(mode) if c["shard"]==shard]
    assert tasks
    base=OUT/(mode if mode=="main" else mode+"-final");base.mkdir(exist_ok=True)
    def complete(c):
        p=base/c["id"]/"DONE.json"
        if not p.exists():return False
        mark=json.loads(p.read_text());assert mark["freeze"]==frozen
        return (p.parent/mark["attempt"]/"audit.json").is_file()
    if all(complete(c) for c in tasks):return
    tag=f"{os.environ.get('SLURM_ARRAY_JOB_ID',os.environ.get('SLURM_JOB_ID','local'))}_{shard}_{os.environ.get('SLURM_RESTART_COUNT','0')}_{uuid.uuid4().hex[:6]}"
    logs=OUT/"logs"/tag
    boot=time.monotonic()
    with services(logs,gpu=mode!="check") as svc:
        write_json(logs/"services.json",dict(boot_seconds=time.monotonic()-boot,host=socket.gethostname(),mode=mode))
        for c in tasks:
            home=base/c["id"];home.mkdir(exist_ok=True)
            with (home/"case.lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                if complete(c):continue
                attempt=home/("attempt-"+tag+"-"+uuid.uuid4().hex[:5]);attempt.mkdir()
                write_json(attempt/"launch.json",dict(caseSpec=c,freeze=frozen,job=os.environ.get("SLURM_JOB_ID"),host=socket.gethostname(),physical=tag))
                env={**os.environ,"AGENSH_TASK":c["world"],"AGENSH_TASK_OUT":str(attempt)}
                subprocess.run([sys.executable,str(pack.hook("prepare"))],env=env,check=True)
                with (attempt/"worker.log").open("w") as f:
                    subprocess.run([svc["node"],str(PROGRAM/"episode.mjs")],input=json.dumps(dict(out=str(attempt),caseSpec=c,services=svc)),
                                cwd=ROOT,text=True,stdout=f,stderr=f,timeout=300,check=True)
                result=audit(attempt);write_json(attempt/"audit.json",result)
                write_json(home/"DONE.json",dict(freeze=frozen,attempt=attempt.name))
                print(c["id"],"verified",result["recovered"],result["strict"],flush=True)


if __name__=="__main__":
    op=sys.argv[1]
    if op=="freeze": print(freeze())
    else:run(op,int(sys.argv[2]) if len(sys.argv)>2 else 0)
