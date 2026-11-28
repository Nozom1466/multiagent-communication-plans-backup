"""Freeze native scientific inputs, generate balanced assignments, and verify historical role parity."""
import collections
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT/"results/agensh/native32"
PROGRAM = OUT/"program"
HIST = ROOT/"results/agensh/scale32"
BASE = HIST/"program"
PRIMARY = ROOT/"results/agensh/main/manifest.json"
UPSTREAM = ROOT.parent/"Agensh-upstream"
REGISTRY = ROOT/"scripts/agensh_phase2/MODELS.json"
COHORTS = ROOT/"experiments/agensh/phase2/manifest.json"
MODELS = ("qwen", "phi", "granite", "smol")
NODE = str(Path.home()/".nvm/versions/node/v22.23.1/bin/node")


def read(p): return json.loads(p.read_bytes())


def canonical(obj): return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_name("."+path.name+"-"+uuid.uuid4().hex)
    with tmp.open("xb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)


def write(path, obj): atomic(path,canonical(obj)+b"\n")


def immutable(path, data):
    if path.exists():
        if path.read_bytes()!=data:raise ValueError(f"Frozen file changed: {path}")
    else:atomic(path, data)


def verify_base():
    for parent in (PRIMARY, HIST/"manifest.json"):
        data=read(parent)
        for name, expected in data["sources"].items():
            if sha(ROOT/name)!=expected:raise ValueError(f"Historical source mismatch: {name}")
    primary=read(PRIMARY)
    if subprocess.check_output(["git","-C",str(UPSTREAM),"rev-parse","HEAD"],text=True).strip()!=primary["agensh"]:
        raise ValueError("Wrong Agensh checkout")
    subprocess.run(["git","-C",str(UPSTREAM),"diff","--quiet","HEAD"],check=True)
    for name,h in primary["compiled_agensh"].items():
        if sha(UPSTREAM/name)!=h:raise ValueError(f"Wrong compiled Agensh: {name}")


def build():
    verify_base()
    PROGRAM.mkdir(parents=True,exist_ok=True)
    for name in ("domain.mjs","scale.mjs"):
        immutable(PROGRAM/name,(BASE/name).read_bytes())
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        sub=Path(t)
        shutil.copyfile(BASE/"episode.mjs",sub/"episode.mjs")
        subprocess.run(["patch","--quiet","--batch","--fuzz=0","-p0","-i",str(HERE/"routing.patch")],cwd=sub,check=True)
        immutable(PROGRAM/"episode.mjs",(sub/"episode.mjs").read_bytes())
    subprocess.run([NODE,"--check",str(PROGRAM/"episode.mjs")],check=True)


def describe(cases):
    # Both programs import the frozen scientific module; the archived native prompts are an independent check.
    js="""import fs from 'node:fs';import {operationsTeam,commonPrompt} from './scale.mjs';
let res={};for (const c of JSON.parse(fs.readFileSync(0,'utf8'))){
const k=c.world+'/'+c.seed; if(res[k])continue;
const w=JSON.parse(fs.readFileSync(process.env.WORLDS+'/'+c.world+'.json'));
const t=operationsTeam(w,c);res[k]={focal:t.focal,resolvers:t.resolvers,common:commonPrompt,
workers:Object.fromEntries(t.roles.map(r=>[r,{job:t.jobOf[r],assignment:t.assignment(r),tools:t.menu(r)}]))};}
console.log(JSON.stringify(res));"""
    out=subprocess.run([NODE,"--input-type=module","-e",js],cwd=PROGRAM,text=True,
                      input=json.dumps(cases),capture_output=True,check=True,
                      env=dict(os.environ,WORLDS=str(ROOT/"configs/shared_workspace/worlds")))
    return json.loads(out.stdout)


def reference(world,seed,mode):
    pair=f"{world}-s{seed}-private-full-h1-standard"
    return dict(world=world,seed=seed,family="private",regime="full",held=True,lag=False,profile="standard",
                size=32,mode=mode,pair=pair,historical_case=pair+"-n32")


def roster(case, names, focal, subset, focal_model, populations):
    pool=[m for m in subset for _ in range(populations[m])]
    pool.remove(focal_model)
    # Reuse the prior study's per-subset seat quotas and owner model. Native role handles are independent.
    random.Random("native32/seats/"+case["id"]).shuffle(pool)
    nonowners=sorted(set(names)-{focal})
    assert len(nonowners)==len(pool)==31
    return {**dict(zip(nonowners,pool)),focal:focal_model}


def initialize():
    build()
    historical=read(HIST/"manifest.json")
    historical_cases=[c for c in historical["cases"] if c["family"]=="private" and c["regime"]=="full" and c["size"]==32]
    assert len(historical_cases)==24
    pilots=[reference(w,seed,"pilot") for w,seed in (("TR1-w00",7041),("WS1-w00",7043))]
    science=describe(historical_cases+pilots)
    signatures={}
    for c in historical_cases:
        k=f"{c['world']}/{c['seed']}"
        home=HIST/"main"/c["id"]; mark=read(home/"DONE.json"); old=home/mark["attempt"]
        fixture=ROOT/"configs/shared_workspace/worlds"/(c["world"]+".json")
        if sha(fixture)!=mark["files"]["fixture.json"] or sha(old/"events.jsonl")!=mark["files"]["events.jsonl"]:
            raise ValueError("Historical fixture or trace changed")
        with (old/"events.jsonl").open() as file:
            setup=json.loads(file.readline());inp=json.loads(file.readline())
        assert setup["kind"]=="setup" and inp["kind"]=="input"
        ref=dict(focal=setup["focal"],resolvers=setup["resolvers"],common=inp["messages"][0]["content"],
                 workers={r:{n:v[n] for n in ("job","assignment","tools")} for r,v in setup["workers"].items()})
        assert science[k]==ref,k
        signatures[k]=dict(reference=c["id"],sha256=hashlib.sha256(canonical(ref)).hexdigest(),
                           fixture_sha256=sha(fixture),source_trace_sha256=mark["files"]["events.jsonl"])
    originals=[c for c in read(COHORTS)["cases"] if c["arm"]=="cooperative"]
    subsets=[s for k in range(1,5) for s in itertools.combinations(MODELS,k)]
    rows=[]
    for j,ss in enumerate(subsets):
        grp=[c for c in originals if tuple(c["models"])==ss]; assert len(grp)==24
        for i,src in enumerate(grp):
            c=reference(src["world"],src["seed"],"main")
            k=f"{c['world']}/{c['seed']}"; desc=science[k]
            c.update(models=list(ss),id=c["historical_case"]+"-"+"-".join(ss),stage="pure" if len(ss)==1 else "mixed",
                     shard=j*2+i//12,designated_model=src["designated_model"],focal=desc["focal"])
            c["model_by_role"]=roster(c,desc["workers"],desc["focal"],ss,c["designated_model"],collections.Counter(src["model_by_agent"]))
            rows.append(c)
    cal=[]
    for ss in (("qwen",),MODELS):
        for i,base in enumerate(pilots):
            c=base.copy();k=f"{c['world']}/{c['seed']}"; desc=science[k]
            c.update(models=list(ss),id="pilot-"+c["historical_case"]+"-"+"-".join(ss),stage="pilot",shard=0,
                     focal=desc["focal"],designated_model=ss[i%len(ss)],historical_case=None)
            c["model_by_role"]=roster(c,desc["workers"],desc["focal"],ss,c["designated_model"],{m:32//len(ss) for m in ss})
            cal.append(c)
    assert len(rows)==len({c["id"] for c in rows})==360 and len({c['shard'] for c in rows})==30
    for ss in subsets:
        g=[c for c in rows if tuple(c["models"])==ss]
        assert len(g)==len({(c["world"],c["seed"]) for c in g})==24
        assert set(collections.Counter(c["designated_model"] for c in g).values())=={24//len(ss)}
        assert {sum(list(c["model_by_role"].values()).count(m) for c in g) for m in ss}=={24*32//len(ss)}
    spec=dict(cases=rows,pilot_cases=cal,science=signatures,upstream=historical["upstream"],models=list(MODELS),
              runtime=dict(gpu="4 x L40S",endpoints=list(MODELS),seats=32,steps_per_worker=14,episode_seconds=150,
                           temperature=0.4,top_p=0.9,max_tokens=160,simultaneous_episodes=1))
    immutable(OUT/"manifest.json",canonical(spec)+b"\n")
    print("native cooperative manifest",sha(OUT/"manifest.json"),len(rows),len(cal),len(signatures),flush=True)


if __name__=="__main__": initialize()
