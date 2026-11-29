"""Read-only SLURM collection; write only this supplementary study's accounting."""
from __future__ import annotations
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import design as d
import run


def collect():
    submissions=[]
    for name in ("jobs.json","audit_jobs.json","analysis_jobs.json"):
        path=d.OUT/name
        if path.exists(): submissions.extend(d.read(path))
    ids=[row["job"] for row in submissions]
    command=["sacct","-X","--duplicates","--array","--parsable2","--noheader","-j",",".join(ids),
             "--format=JobIDRaw,JobID%45,State%35,ElapsedRaw,AllocTRES%200,Restarts,Submit,Start,End,NodeList%60,ExitCode"]
    raw=subprocess.check_output(command,text=True)
    queue_cmd=["squeue","--noheader","--array","-j",",".join(ids),"-o","%i|%T|%M|%R"]
    queue=subprocess.check_output(queue_cmd,text=True)
    unique={}
    for line in raw.splitlines():
        fields=line.split("|")
        if len(fields)!=11: raise RuntimeError("Unexpected sacct fields")
        row=dict(zip(("raw_job","job","state","elapsed_seconds","tres","restarts","submit","start","end","nodes","exit_code"),fields))
        row["elapsed_seconds"]=int(row["elapsed_seconds"])
        row["restarts"]=int(row["restarts"])
        tres=dict(item.split("=",1) for item in row["tres"].split(",") if "=" in item)
        row["gpus"]=int(tres.get("gres/gpu",0))
        base_job=row["job"].split("_")[0]
        submission=next((item for item in submissions if item["job"]==base_job),None)
        if submission is None: raise RuntimeError("Unregistered allocation in accounting")
        row["kind"]=submission["kind"]
        row["gpu_hours"]=row["elapsed_seconds"]*row["gpus"]/3600
        identity=(row["raw_job"],row["job"],row["submit"],row["start"],row["end"],row["state"],row["elapsed_seconds"])
        unique[identity]=row
    records=list(unique.values())
    totals={kind:sum(row["gpu_hours"] for row in records if row["kind"]==kind) for kind in {row["kind"] for row in records}}
    freeze=run.check_freeze()
    markers=[run.completed(d.OUT/"formal"/str(shard),freeze) for shard in range(48)]
    calibration=[run.completed(d.OUT/"calibration"/model,freeze) for model in d.read(d.MANIFEST)["models"]]
    terminal={"COMPLETED","CANCELLED","FAILED","TIMEOUT","PREEMPTED","NODE_FAIL","OUT_OF_MEMORY"}
    scientific_complete=all(markers) and all(calibration)
    tokens=0; max_memory=0; replayed=0;new=0
    for kind,ids_to_read in (("formal",list(range(48))),("calibration",d.read(d.MANIFEST)["models"])):
        for identifier in ids_to_read:
            folder=d.OUT/kind/str(identifier);marker=run.completed(folder,freeze)
            if marker is None: continue
            obj=json.loads(gzip.decompress((folder/marker["trace"]).read_bytes()))
            if kind=="formal": tokens+=sum(row["inference"]["prompt_tokens"] for row in obj["records"])
            max_memory=max(max_memory,obj["peak_reserved_bytes"])
            replayed+=obj["cached_requests"];new+=obj["new_requests"]
    result=dict(schema_version=1,freeze=freeze,created=time.time(),submissions=submissions,sacct_command=command,squeue_command=queue_cmd,
                allocation_rows=records,gpu_hours_by_kind=totals,
                formal_inference_gpu_hours=totals.get("formal",0),calibration_inference_gpu_hours=totals.get("calibration",0),
                auxiliary_reserved_gpu_hours=sum(value for key,value in totals.items() if key not in ("formal","calibration")),
                formal_completed_shards=sum(item is not None for item in markers),formal_requests=sum(item["requests"] for item in markers if item),
                calibration_requests=sum(item["requests"] for item in calibration if item),formal_prompt_tokens=tokens,
                peak_reserved_GiB=max_memory/(1024**3),cached_requests_in_successful_attempts=replayed,new_requests_in_successful_attempts=new,
                scientific_payload_complete=scientific_complete,sacct_allocations_terminal=all(row["state"].split()[0] in terminal for row in records),
                resource_release_confirmed=not queue.strip(),queue_records=queue.splitlines(),
                resource_note="GPU-hours are sacct ElapsedRaw allocation totals. Lingering controller epilog reservations after recorded End are not measured by these totals; resource release is tracked separately. Audit/analysis GPUs are QOSMinGRES reservations and do no model inference.")
    d.atomic_write(d.OUT/"accounting_sacct.txt",raw.encode())
    d.atomic_write(d.OUT/"accounting_squeue.txt",queue.encode())
    d.atomic_write(d.OUT/"accounting.json",d.encoded(result)+b"\n")
    print(json.dumps({key:result[key] for key in ("formal_completed_shards","formal_requests","gpu_hours_by_kind","resource_release_confirmed")}),flush=True)


if __name__=="__main__": collect()
