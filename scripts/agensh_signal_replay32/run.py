"""Freeze, calibrate and run deterministic single-decision signal probes."""
from __future__ import annotations
import argparse
import fcntl
import gzip
import json
import os
from pathlib import Path
import socket
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design as d


def prepare():
    manifest = d.build_manifest()
    raw = d.encoded(manifest) + b"\n"
    if d.MANIFEST.exists() and d.MANIFEST.read_bytes() != raw:
        raise RuntimeError("Existing source cohort is frozen")
    if not d.MANIFEST.exists():
        d.atomic_write(d.MANIFEST, raw)
    files = [d.MANIFEST, d.DOC/"PROTOCOL.md", d.HERE/"design.py", d.HERE/"run.py", d.HERE/"worker.sh",
             d.ROOT/"tests/test_agensh_signal_replay32.py", d.BASE/"run.py", d.BASE/"models.py",
             d.BASE/"sim.py", d.BASE/"MODELS.json", d.base.MANIFEST]
    freeze = dict(schema_version=1, files={str(path.relative_to(d.ROOT)):d.digest(path.read_bytes()) for path in files},
                  baseline_freeze=manifest["baseline_freeze"], source_traces=manifest["source_provenance"],
                  counts=manifest["counts"], policy="paired single-decision content interventions; no simulated action commits")
    raw = d.encoded(freeze)+b"\n"
    path = d.OUT/"freeze.json"
    if path.exists() and path.read_bytes() != raw:
        raise RuntimeError("Execution inputs already frozen; use a new version if protocol changes")
    for file in files:
        target=d.OUT/"source"/file.relative_to(d.ROOT)
        if target.exists() and target.read_bytes() != file.read_bytes():
            raise RuntimeError("Archived source differs")
        if not target.exists():
            d.atomic_write(target, file.read_bytes())
    if not path.exists():
        d.atomic_write(path, raw)
    print(json.dumps(dict(freeze=d.digest(raw), **manifest["counts"])), flush=True)


def check_freeze():
    raw=(d.OUT/"freeze.json").read_bytes()
    freeze=json.loads(raw)
    for relative, expected in freeze["files"].items():
        if d.digest((d.ROOT/relative).read_bytes()) != expected:
            raise RuntimeError(f"Frozen source changed: {relative}")
    if d.base.check_freeze() != freeze["baseline_freeze"]:
        raise RuntimeError("Baseline freeze differs")
    return d.digest(raw)


def validate_response(request, response):
    import math
    scores=response["scores"]
    if response["model"] != request["model"] or len(scores) != len(request["options"]) or not all(map(math.isfinite,scores)):
        raise RuntimeError("Invalid model/score output")
    if response["choice"] != max(range(len(scores)),key=scores.__getitem__):
        raise RuntimeError("Response does not implement frozen deterministic argmax")


def completed(folder, freeze):
    path=folder/"done.json"
    if not path.exists():
        return None
    marker=d.read(path)
    raw=(folder/marker["trace"]).read_bytes()
    if marker["freeze"] != freeze or d.digest(raw) != marker["sha256"] or len(raw) != marker["bytes"]:
        raise RuntimeError(f"Corrupt completion marker {path}")
    return marker


def execute(kind, identifier):
    manifest=d.read(d.MANIFEST)
    freeze=check_freeze()
    if kind == "calibration":
        if identifier not in manifest["models"]:
            raise ValueError("Unknown calibration model")
        snapshots=[row for row in manifest["snapshots"] if row["model"] == identifier and row["id"] in manifest["calibration_ids"]]
        controls=[row for row in manifest["snapshots"] if row["model"] == identifier and row["id"] in manifest["original_control_ids"]]
    else:
        snapshots=[row for row in manifest["snapshots"] if row["shard"] == int(identifier)]
        controls=[]
    if not snapshots or len({row["model"] for row in snapshots}) != 1:
        raise ValueError("Each replay allocation must use exactly one routed model")
    folder=d.OUT/kind/str(identifier)
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/"lock").open("a+b") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        marker=completed(folder,freeze)
        if marker:
            print(json.dumps(marker),flush=True)
            return
        model=next(iter({row["model"] for row in snapshots}))
        models=d.module("signal_replay_local_models",d.BASE/"models.py")
        started=time.time()
        attempt=f"{os.environ.get('SLURM_JOB_ID','local')}-{uuid.uuid4().hex[:12]}"
        attempts=folder/"attempts"
        d.atomic_write(attempts/(attempt+"-start.json"),d.encoded(dict(started=started,job=os.environ.get("SLURM_JOB_ID"),
            host=socket.gethostname(),freeze=freeze,model=model,kind=kind,identifier=identifier,
            slurm_cpus=os.environ.get("SLURM_CPUS_PER_TASK"),slurm_memory_mb=os.environ.get("SLURM_MEM_PER_NODE")))+b"\n")
        chooser=models.LocalChooser([model])
        log=d.base.DecisionLog(folder/"decisions.sqlite",chooser,freeze)
        items=[]
        for snapshot in controls:
            request=d.source_request(snapshot)
            items.append((snapshot,request,dict(kind="original_control",id=snapshot["id"]+"--control")))
        for snapshot in snapshots:
            for variant in range(4):
                for condition in d.CONDITIONS:
                    request,metadata=d.intervention(snapshot,condition,variant)
                    metadata["kind"]="signal_replay"
                    items.append((snapshot,request,metadata))
        records=[]
        for start in range(0,len(items),64):
            batch=items[start:start+64]
            answers=log.choose_batch([item[1] for item in batch])
            for (snapshot,request,metadata),answer in zip(batch,answers):
                validate_response(request,answer)
                native=models.render(chooser.tokenizers[model],model,request)
                if d.digest(native.encode()) != answer["prompt_sha256"]:
                    raise RuntimeError("Native prompt hash does not match inference")
                record=dict(metadata=metadata,request=request,inference=answer,native_prompt=native)
                if metadata["kind"] == "original_control":
                    record["exact_original_match"]=answer==snapshot["original_inference"]
                    if not record["exact_original_match"]:
                        raise RuntimeError(f"Original first-decision score reproduction failed: {snapshot['id']}")
                else:
                    record["outcome"]=d.outcome(snapshot,metadata,answer)
                records.append(record)
            print(f"{kind} {identifier}: {min(start+64,len(items))}/{len(items)} cached={log.hits} new={log.inferred}",flush=True)
        integrity=log.db.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"Recovery database integrity failed: {integrity}")
        log.db.close()
        finished=time.time()
        summary=dict(schema_version=1,kind=kind,identifier=identifier,freeze=freeze,model=model,
                     snapshot_count=len(snapshots),request_count=len(records),control_count=len(controls),
                     all_original_scores_match=all(record.get("exact_original_match",True) for record in records),
                     started=started,finished=finished,job=os.environ.get("SLURM_JOB_ID"),attempt=attempt,
                     cached_requests=log.hits,new_requests=log.inferred,load_seconds=chooser.load_seconds,
                     peak_allocated_bytes=chooser.torch.cuda.max_memory_allocated(),
                     peak_reserved_bytes=chooser.torch.cuda.max_memory_reserved(),records=records)
        raw=gzip.compress(d.encoded(summary),compresslevel=5,mtime=0)
        filename=attempt+".json.gz"
        d.atomic_write(folder/filename,raw)
        marker=dict(kind=kind,identifier=identifier,freeze=freeze,trace=filename,sha256=d.digest(raw),bytes=len(raw),
                    snapshots=len(snapshots),requests=len(records),controls=len(controls),all_original_scores_match=summary["all_original_scores_match"],
                    finished=finished,job=os.environ.get("SLURM_JOB_ID"),attempt=attempt)
        d.atomic_write(folder/"done.json",d.encoded(marker)+b"\n")
        d.atomic_write(attempts/(attempt+"-finish.json"),d.encoded({key:value for key,value in summary.items() if key!="records"})+b"\n")
        print(json.dumps(marker),flush=True)


def status():
    freeze=check_freeze()
    formal=[completed(d.OUT/"formal"/str(shard),freeze) for shard in range(48)]
    calibration=[completed(d.OUT/"calibration"/model,freeze) for model in d.read(d.MANIFEST)["models"]]
    print(json.dumps(dict(formal_shards=sum(row is not None for row in formal),formal_requests=sum(row["requests"] for row in formal if row),
                         calibration_models=sum(row is not None for row in calibration),
                         exact_controls=sum(row["controls"] for row in calibration if row and row["all_original_scores_match"]))))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("prepare","calibration","formal","status"))
    parser.add_argument("identifier",nargs="?")
    args=parser.parse_args()
    if args.command=="prepare": prepare()
    elif args.command=="status": status()
    else: execute(args.command,args.identifier)
