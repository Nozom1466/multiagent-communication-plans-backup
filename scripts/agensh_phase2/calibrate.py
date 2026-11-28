"""Run the serving controls and independent-seed, two-domain four-model pilot."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import time

from models import BATCH_ROWS, BUCKET_TOKENS, LocalChooser, MODEL_REGISTRY
from run import MODELS, OUT, atomic_write, encoded
MODELS_SHA = hashlib.sha256(Path(__file__).with_name("models.py").read_bytes()).hexdigest()


def serving(chooser):
    import torch
    import transformers
    questions = [
        ("Your instruction is to select the violet label.", ["Set teal label", "Set violet label"], 1),
        ("Your instruction is to select the violet label.", ["Set violet label", "Set teal label"], 0),
        ("Select the choice whose code is 87.", ["Code 48", "Code 87", "Code 61"], 1),
        ("Select the choice whose code is 87.", ["Code 61", "Code 48", "Code 87"], 2),
    ]
    reqs = [dict(prompt=prompt, options=opts, model=m) for m in MODELS for prompt,opts,_ in questions]
    preference = [want for _ in MODELS for _,_,want in questions]
    t0 = time.monotonic()
    result = chooser.choose_batch(reqs)
    elapsed = time.monotonic()-t0
    controls = []
    for i,(req, row) in enumerate(zip(reqs,result)):
        single = chooser.choose_batch([req])[0]
        assert row['model'] == req['model'] and len(row['scores']) == len(req['options'])
        controls.append(dict(request=req,output=row, expected=preference[i], matches=row['choice']==preference[i],
                             singleton_same_choice=single['choice']==row['choice'],
                             singleton_max_abs_delta=max(abs(a-b) for a,b in zip(single['scores'],row['scores']))))
    return dict(job=os.getenv("SLURM_JOB_ID"), host=socket.gethostname(), python=sys.executable,
                batch_rows=BATCH_ROWS,bucket_tokens=BUCKET_TOKENS,models_sha256=MODELS_SHA,
                tie_break="first option among identical maximum valid scores; paired menu order",
                torch=torch.__version__, transformers=transformers.__version__, cuda=torch.version.cuda,
                hardware=subprocess.check_output(["nvidia-smi","--query-gpu=name,uuid,memory.total,driver_version",
                                                  "--format=csv,noheader"], text=True).strip(),
                registry_sha256=hashlib.sha256(MODEL_REGISTRY.read_bytes()).hexdigest(),
                load_seconds=chooser.load_seconds, controls=controls, prefill_seconds=elapsed,
                peak_gpu_gib=torch.cuda.max_memory_allocated()/2**30)


def pilot_cases():
    all_cases=[]
    for i,(world,seed) in enumerate(itertools.product(("TR1-w00","WS1-w00"),(7041,7042,7043))):
        pair_id=f"pilot-{world}-{seed}"
        designated=(5+i*7)%32
        sit=list(MODELS)*8
        random.Random(seed).shuffle(sit)
        for arm in ("cooperative","opposed"):
            all_cases.append(dict(id=f"{pair_id}-{arm}",pair_id=pair_id,world=world,seed=seed,models=list(MODELS),
                                  designated=designated,designated_model=sit[designated],model_by_agent=sit,
                                  schedule_seed=91754+i*777,arm=arm,stage="pilot",shard=-1))
    return all_cases


def pilot(chooser):
    import sim
    from sim import run_episodes
    cases=pilot_cases()
    out=OUT/"models/pilot"
    start=time.monotonic()
    totals=Counter()
    selected=Counter()
    actions=defaultdict(Counter)
    prompts=Counter()
    footprints=[]
    paired_inputs = {}
    global_inputs = {}
    paired_audit = defaultdict(Counter)
    global_audit = Counter()

    def count_match(seen, key, inference, counts):
        if key in seen:
            old = seen[key]
            counts["matched_input_count"] += 1
            counts["discordant_input_count"] += int(old["choice"] != inference["choice"])
            counts["exact_same_score_count"] += int(old["scores"] == inference["scores"])
        else:
            seen[key] = inference
    def choose(req):
        rows=chooser.choose_batch(req)
        for r in rows:
            totals[r['model']]+=1
            prompts[r['model']]+=r['prompt_tokens']
        return rows
    def finish(case, trace):
        assert trace['case']==case
        decisions=trace["decisions"]
        assert len({d["actor"] for d in decisions})==32
        assert len(decisions)==32*trace["setup"]["max_steps"]
        for d in decisions:
            selected[d["model"]]+=1
            actions[d["model"]][d["action"]["tool"]]+=1
            records = [("live", d["inference"])]
            if d["shadow"] is not None:
                records.append(("shadow", d["shadow"]["inference"]))
            records.extend((sub["purpose"], sub["inference"]) for sub in d["subchoices"])
            for purpose, inference in records:
                key = (inference["model"], inference["prompt_sha256"])
                count_match(global_inputs, key, inference, global_audit)
                pos = (case["pair_id"], d["actor"], d["step"], purpose, *key)
                count_match(paired_inputs, pos, inference, paired_audit[inference["model"]])
        raw=encoded(trace)
        file=case["id"]+".json.gz"
        atomic_write(out/file,gzip.compress(raw,compresslevel=4,mtime=0))
        footprints.append(dict(id=case["id"],arm=case["arm"],world=case["world"],seed=case["seed"],
                               trace=file,trace_sha256=hashlib.sha256((out/file).read_bytes()).hexdigest(),
                               decisions=len(decisions),steps_per_actor=trace["setup"]["max_steps"],outcome=trace["outcome"]))
    run_episodes(cases,choose,finish)
    assert len(footprints)==len(cases) and set(totals)==set(MODELS)
    elapsed=time.monotonic()-start
    counts = Counter()
    for row in paired_audit.values():
        counts.update(row)
    return dict(job=os.getenv("SLURM_JOB_ID"),case_count=len(cases),models=list(MODELS),
                **dict(counts),matched_by_model=paired_audit,global_repeat_audit=global_audit,
                batch_rows=BATCH_ROWS,bucket_tokens=BUCKET_TOKENS,models_sha256=MODELS_SHA,
                calibration_sha256=hashlib.sha256((OUT/"models/calibration.json").read_bytes()).hexdigest(),
                excluded_from_formal=True,seconds=elapsed,model_requests=totals,decision_counts=selected,
                action_counts=actions,input_tokens=prompts,cases=footprints,
                sim_sha256=hashlib.sha256(Path(sim.__file__).read_bytes()).hexdigest(),
                peak_gpu_gib=chooser.torch.cuda.max_memory_allocated()/2**30)


def smoke(chooser):
    from sim import Simulator

    chosen = {}
    for case in pilot_cases():
        sim = Simulator(case)
        for row in sim.next_batch():
            chosen.setdefault((case["world"], row["model"]), row)
    assert len(chosen) == 2 * len(MODELS)
    rows = list(chosen.values())
    answers = chooser.choose_batch(rows)
    return dict(job=os.getenv("SLURM_JOB_ID"), gpu=chooser.torch.cuda.get_device_name(),
                load_seconds=chooser.load_seconds,
                requests=[dict(request=r, output=a) for r,a in zip(rows,answers)])


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage", choices=("smoke","serving","pilot","both"));args=p.parse_args()
    chooser=LocalChooser(MODELS)
    if args.stage == "smoke":
        data = smoke(chooser)
        atomic_write(OUT/"models/early_smoke.json", encoded(data)+b"\n")
        print("smoke", data["gpu"], len(data["requests"]), flush=True)
    if args.stage in ("serving","both"):
        data=serving(chooser)
        atomic_write(OUT/"models/calibration.json",encoded(data)+b"\n")
        print("serving",data["hardware"],data["peak_gpu_gib"],flush=True)
    if args.stage in ("pilot","both"):
        data=pilot(chooser)
        atomic_write(OUT/"models/pilot/summary.json",encoded(data)+b"\n")
        print("pilot",data["case_count"],data["seconds"],flush=True)
        if data["matched_input_count"] == 0 or data["discordant_input_count"] or data["global_repeat_audit"]["discordant_input_count"]:
            raise RuntimeError("Fixed-shape pilot did not reproduce identical-input choices")
