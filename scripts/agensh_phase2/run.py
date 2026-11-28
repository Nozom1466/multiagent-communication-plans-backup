"""Materialize paired assignments and run immutable, restartable groups of episodes."""
from __future__ import annotations

import argparse
import collections
import fcntl
import gzip
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import random
import socket
import sqlite3
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOC = ROOT / "experiments/agensh/phase2"
OUT = ROOT / "results/agensh/phase2"
MANIFEST = DOC / "manifest.json"
MODELS = ("qwen", "phi", "granite", "smol")
SEEDS = (617, 1223)
ARMS = ("cooperative", "opposed")


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def integer_seed(*labels):
    return int.from_bytes(hashlib.sha256(encoded(labels)).digest()[:4], "big")


def atomic_write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name("." + path.name + "." + uuid.uuid4().hex)
    with tmp.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.replace(tmp, path)
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def read(path):
    return json.loads(path.read_bytes())


def manifest():
    world_paths = sorted((ROOT / "configs/shared_workspace/worlds").glob("*.json"))
    assert len(world_paths) == 12
    cells = list(itertools.product([p.stem for p in world_paths], SEEDS))
    cases = []
    shard = 0
    for n in range(1, len(MODELS)+1):
        for subset in itertools.combinations(MODELS, n):
            shuffled = cells.copy()
            random.Random(integer_seed("balance", subset)).shuffle(shuffled)
            for i, (world, seed) in enumerate(shuffled):
                pair = f"{world}-s{seed}-" + "-".join(subset)
                schedule = integer_seed("schedule", world, seed)
                slot = random.Random(integer_seed("index", world, seed)).randrange(32)
                designated_model = subset[i % n]
                # At n=3 the two surplus seats rotate; all models have equal total seats.
                sit = [subset[(i+j) % n] for j in range(32)]
                sit.remove(designated_model)
                random.Random(integer_seed("seats", pair)).shuffle(sit)
                sit.insert(slot, designated_model)
                order = list(ARMS)
                random.Random(integer_seed("arm-order", pair)).shuffle(order)
                for arm in order:
                    cases.append(dict(id=pair+"-"+arm, pair_id=pair, world=world,
                                      seed=seed, models=list(subset), arm=arm,
                                      designated=slot, designated_model=designated_model,
                                      model_by_agent=sit, schedule_seed=schedule,
                                      stage="pure" if n==1 else "mixed", shard=shard+i//6))
            shard += 4
    by_pair = collections.defaultdict(list)
    for case in cases:
        by_pair[case["pair_id"]].append(case)
        assert case["model_by_agent"][case["designated"]] == case["designated_model"]
        cnt = collections.Counter(case["model_by_agent"])
        assert max(cnt.values())-min(cnt.values()) <= 1
    assert len(cases)==720 and len(by_pair)==360 and len({c["id"] for c in cases})==720
    for pair in by_pair.values():
        assert {c["arm"] for c in pair} == set(ARMS)
        assert [{k:v for k,v in c.items() if k not in ("id", "arm")} for c in pair].count(
            {k:v for k,v in pair[0].items() if k not in ("id", "arm")}) == 2
    for subset in {tuple(c["models"]) for c in cases}:
        rows = [p[0] for p in by_pair.values() if tuple(p[0]["models"]) == subset]
        assert len(rows)==24
        assert set(collections.Counter(c["designated_model"] for c in rows).values()) == {24//len(subset)}
        assert len(set(collections.Counter(m for c in rows for m in c["model_by_agent"]).values()))==1
    return dict(schema_version=1, seeds=SEEDS, models=MODELS, cases=cases,
                worlds={p.stem:digest(p.read_bytes()) for p in world_paths})


def write_manifest():
    data = encoded(manifest()) + b"\n"
    if MANIFEST.exists() and MANIFEST.read_bytes()!=data:
        raise RuntimeError("Existing assignments differ from this design")
    if not MANIFEST.exists():
        atomic_write(MANIFEST, data)
    print(f"manifest {digest(data)} (720 cases; 60 shards)")


def check_calibration():
    registry = HERE/"MODELS.json"
    serving = read(OUT/"models/calibration.json")
    pilot = read(OUT/"models/pilot/summary.json")
    audit = read(OUT/"models/pilot/audit.json")
    if not audit["complete"] or audit["audited_cases"] != pilot["case_count"]:
        raise RuntimeError("Independent end-to-end pilot audit incomplete")
    for key, spec in read(registry).items():
        for name, info in spec["files"].items():
            if (Path(spec["path"])/name).stat().st_size != info["bytes"]:
                raise RuntimeError(f"Installed model file size mismatch: {key}/{name}")
    if serving["registry_sha256"] != digest(registry.read_bytes()) or set(serving["load_seconds"]) != set(MODELS):
        raise RuntimeError("GPU calibration used a different four-model registry")
    controls = serving["controls"]
    if {r["output"]["model"] for r in controls} != set(MODELS) or not serving["job"]:
        raise RuntimeError("Missing calibrated routing evidence")
    if pilot["sim_sha256"] != digest((HERE/"sim.py").read_bytes()) or not pilot["excluded_from_formal"]:
        raise RuntimeError("Pilot provenance does not match formal simulator")
    if set(pilot["model_requests"]) != set(MODELS) or min(pilot["model_requests"].values()) <= 0:
        raise RuntimeError("Missing four-model simulation requests")
    if pilot["matched_input_count"] <= 0 or pilot["discordant_input_count"] != 0:
        raise RuntimeError("Same-model paired inputs did not pass the fixed-batch inference audit")
    footprints = pilot["cases"]
    if len(footprints) != pilot["case_count"] or not pilot["job"] or pilot["seconds"] <= 0:
        raise RuntimeError("Incomplete pilot summary")
    if len({c["world"][:2] for c in footprints}) < 2 or {c["arm"] for c in footprints} != set(ARMS):
        raise RuntimeError("Missing a pilot domain or arm")
    formal_ids = {c["id"] for c in read(MANIFEST)["cases"]}
    for c in footprints:
        data = (OUT/"models/pilot"/c["trace"]).read_bytes()
        if digest(data) != c["trace_sha256"] or c["id"] in formal_ids or c["seed"] in SEEDS:
            raise RuntimeError(f"Pilot trace mismatch or formal case overlap: {c['id']}")
        trace = json.loads(gzip.decompress(data))
        if (trace["case"]["id"] != c["id"] or len(trace["decisions"]) != c["decisions"]
                or len({d["actor"] for d in trace["decisions"]}) != 32):
            raise RuntimeError(f"Incomplete pilot case: {c['id']}")


def resource_plan():
    serving = read(OUT/"models/calibration.json")
    pilot = read(OUT/"models/pilot/summary.json")
    cases = read(MANIFEST)["cases"]
    if pilot["case_count"] != 12:
        raise RuntimeError("Resource calibration requires one full 12-case shard")
    # The real four-model pilot measures all 12 clocks together; startup is separate.
    # These are a planning estimate and a scheduling reservation, not observed usage.
    seconds = pilot["seconds"]
    inputs = dict(pilot_seconds=seconds, load_seconds=serving["load_seconds"],
                  same_hardware="L40S", gpu_per_shard=1, pilot_case_count=pilot["case_count"])
    stages = {}
    for stage in ("pure", "mixed"):
        shards = {c["shard"]: c["models"] for c in cases if c["stage"] == stage}
        loads = [sum(serving["load_seconds"][k] for k in models) for models in shards.values()]
        minimum = 5 * math.ceil((seconds*1.6 + max(loads)*1.5 + 120) / 300)
        maximum = 5 * math.ceil((seconds*3 + max(loads)*2 + 300) / 300)
        stages[stage] = dict(shards=len(shards),calibration_extrapolated_gpu_hours=(seconds*len(shards)+sum(loads))/3600,
                             time_min_minutes=max(10, minimum), time_limit_minutes=max(15, maximum))
    return dict(inputs=inputs, stages=stages,
                estimate_scope="Pilot processing and checkpoint load; queue, cold start variability, and restarts excluded")


def freeze():
    write_manifest()
    check_calibration()
    fixed_paths = [MANIFEST, DOC/"GOAL_zh.md", HERE/"run.py", HERE/"worker.sh", HERE/"submit.sh",
                   HERE/"sim.py", HERE/"models.py", HERE/"MODELS.json", HERE/"calibrate.py",
                   OUT/"models/calibration.json", OUT/"models/pilot/summary.json", OUT/"models/pilot/audit.json"]
    fixed_paths.extend(sorted((ROOT/"configs/shared_workspace/worlds").glob("*.json")))
    sums = {str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in fixed_paths}
    lock = dict(files=sums, manifest_sha256=sums[str(MANIFEST.relative_to(ROOT))], policy="local models, greedy bounded action labels")
    content = encoded(lock)+b"\n"
    stamp = OUT/"freeze.json"
    if stamp.exists() and stamp.read_bytes()!=content:
        raise RuntimeError("Refusing to change frozen execution inputs in this output directory")
    for p in fixed_paths:
        target = OUT/"source"/p.relative_to(ROOT)
        if not target.exists():
            atomic_write(target, p.read_bytes())
        if digest(target.read_bytes())!=sums[str(p.relative_to(ROOT))]:
            raise RuntimeError(f"Archived source mismatch: {target}")
    if not stamp.exists():
        atomic_write(stamp, content)
    allocation = encoded(resource_plan()) + b"\n"
    path = OUT/"allocation_plan.json"
    if path.exists() and path.read_bytes() != allocation:
        raise RuntimeError("Existing resource estimate does not match frozen calibration")
    if not path.exists():
        atomic_write(path, allocation)
    print("freeze",digest(content))


def check_freeze():
    path=OUT/"freeze.json"
    content=path.read_bytes()
    for name, sha in json.loads(content)["files"].items():
        if digest((ROOT/name).read_bytes()) != sha:
            raise RuntimeError(f"Frozen input changed: {name}")
    return digest(content)


def load_done(case, frozen_sha):
    folder=OUT/"episodes"/case["id"]
    marker=folder/"done.json"
    if not marker.exists():
        return None
    record=read(marker)
    if record["id"]!=case["id"] or record["freeze"]!=frozen_sha:
        raise RuntimeError(f"Foreign completion record: {marker}")
    trace=folder/record["trace"]
    if trace.stat().st_size!=record["bytes"] or digest(trace.read_bytes())!=record["sha256"]:
        raise RuntimeError(f"Trace corrupt: {trace}")
    return record


class DecisionLog:
    """Replay only this episode's own completed inferences after an interruption."""
    def __init__(self, path, chooser, freeze_hash):
        self.db=sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.chooser=chooser
        self.frozen=freeze_hash
        self.hits=0
        self.inferred=0

    def choose_batch(self, requests):
        answers=[None]*len(requests)
        pending=[]
        keys=[]
        for i,req in enumerate(requests):
            if not req.get("case_id"):
                raise ValueError("case_id required for episode-scoped recovery")
            key=digest(encoded([self.frozen,req["case_id"],req.get("actor"),req.get("step"),
                                req.get("tick"),req.get("purpose"),req["model"],req["prompt"],req["options"]]))
            keys.append(key)
            row=self.db.execute("SELECT value FROM answers WHERE key=?",(key,)).fetchone()
            if row is None:
                pending.append(i)
            else:
                answers[i]=json.loads(row[0])
                self.hits+=1
        if pending:
            rows=self.chooser.choose_batch([requests[i] for i in pending])
            if len(rows)!=len(pending):
                raise RuntimeError("Missing inference outputs")
            with self.db:
                for i,row in zip(pending,rows):
                    req=requests[i]
                    scores=row["scores"]
                    if row["model"]!=req["model"] or len(scores)!=len(req["options"]) or not all(math.isfinite(v) for v in scores):
                        raise ValueError("Bad model output or routing")
                    if not 0<=row["choice"]<len(scores) or scores[row["choice"]]!=max(scores):
                        raise ValueError("Choice inconsistent with legal-label scores")
                    answers[i]=row
                    self.db.execute("INSERT INTO answers VALUES(?,?)",(keys[i],encoded(row).decode()))
            self.inferred+=len(rows)
        return answers


def archive(case, result, frozen, attempt, began):
    if result["case"]!=case or not result["decisions"] or "outcome" not in result:
        raise RuntimeError("Incomplete simulation result")
    if len({d["actor"] for d in result["decisions"]})!=32:
        raise RuntimeError("Missing worker decisions")
    folder=OUT/"episodes"/case["id"]
    name=f"{attempt}.json.gz"
    data=gzip.compress(encoded(result), compresslevel=5, mtime=0)
    atomic_write(folder/name,data)
    count=len(result["decisions"])
    record=dict(id=case["id"],freeze=frozen,trace=name,bytes=len(data),sha256=digest(data),
                decisions=count,host=socket.gethostname(),job=os.environ.get("SLURM_JOB_ID"),
                attempt=attempt,started=began,finished=time.time())
    atomic_write(folder/"done.json",encoded(record)+b"\n")
    print(case["id"],"done",count,flush=True)


def work(shard):
    from models import LocalChooser
    from sim import run_episodes
    frozen=check_freeze()
    cases=[c for c in read(MANIFEST)["cases"] if c["shard"]==shard]
    if len(cases)!=12:
        raise ValueError("Unknown shard")
    folder=OUT/"shards"/str(shard)
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/"lock").open("a+b") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        left=[c for c in cases if load_done(c,frozen) is None]
        if not left:return
        began=time.time()
        attempt=f"{os.environ.get('SLURM_JOB_ID','local')}-{uuid.uuid4().hex[:12]}"
        hardware = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,uuid,driver_version,memory.total", "--format=csv,noheader"],
            text=True,
        ).strip().splitlines()
        start = dict(start=began, host=socket.gethostname(), gpu_inventory=hardware, python=sys.executable,
                     cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
                     gpu_assignment=os.environ.get("SLURM_JOB_GPUS"),
                     slurm_job=os.environ.get("SLURM_JOB_ID"), slurm_array=os.environ.get("SLURM_ARRAY_JOB_ID"),
                     slurm_restart_count=os.environ.get("SLURM_RESTART_COUNT", "0"),
                     freeze=frozen, cases=[c["id"] for c in left])
        atomic_write(folder/f"{attempt}.start",encoded(start)+b"\n")
        chooser=LocalChooser(left[0]["models"])
        ledger=DecisionLog(folder/"recovery.sqlite",chooser,frozen)
        try:
            by_id={c["id"]:c for c in left}
            completed=set()
            def finish(case, result):
                name = case["id"]
                if name in completed or case != by_id[name]:
                    raise RuntimeError("Duplicate or unexpected result")
                archive(case, result, frozen, attempt, began)
                completed.add(name)
            run_episodes(left, ledger.choose_batch, finish)
            if set(by_id) != completed:
                raise RuntimeError("Missing episode")
            atomic_write(folder/f"{attempt}.finish",encoded(dict(elapsed=time.time()-began,inferred=ledger.inferred,
                    replayed=ledger.hits,finished=time.time(),episodes=len(left)))+b"\n")
        finally:
            ledger.db.close()


def pending(stage):
    frozen=check_freeze()
    cases=[c for c in read(MANIFEST)["cases"] if c["stage"]==stage]
    need=sorted({c["shard"] for c in cases if load_done(c,frozen) is None})
    print(",".join(map(str,need)))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    sp=p.add_subparsers(dest="cmd",required=True)
    for name in ("manifest","freeze","worker","pending","walltime"):
        s=sp.add_parser(name)
        if name=="worker":s.add_argument("shard",type=int)
        if name in ("pending","walltime"):s.add_argument("stage",choices=["pure","mixed"])
    a=p.parse_args()
    if a.cmd=="manifest":write_manifest()
    elif a.cmd=="freeze":freeze()
    elif a.cmd=="worker":work(a.shard)
    elif a.cmd=="pending":pending(a.stage)
    else:
        allocation = resource_plan()["stages"][a.stage]
        print(allocation["time_min_minutes"], allocation["time_limit_minutes"])
