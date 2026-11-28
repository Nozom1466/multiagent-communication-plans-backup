"""Translate the measured native four-GPU pilot into per-shard reservations."""
import math
import sys
from design import OUT, read


def plan():
    reg=read(OUT/"manifest.json")
    heads={"pure":[], "mixed":[]}
    boot=[]
    for c in reg["pilot_cases"]:
        folder=OUT/"pilot"/c["id"]
        selected=read(folder/"DONE.json")
        trace=folder/selected["attempt"]
        launch=read(trace/"launch.json")
        elapsed=selected["finished"]-launch["began"]
        heads["pure" if len(c["models"])==1 else "mixed"].append(elapsed)
        ready=read(OUT/"logs"/launch["physical"]/"ready.json")
        boot.append(ready["ready"]-ready["start"])
    budget={}
    for stage,values in heads.items():
        count=sum(c["stage"]==stage for c in reg["cases"])
        estimate=count*sum(values)/len(values)+(count//12)*max(boot)
        # A completed case is durable; after preemption only the active episode is re-run.
        minimum=5*math.ceil((1.4*max(values)*12+1.5*max(boot)+45)/300)
        maximum=5*math.ceil((max(175,2.2*max(values))*12+2*max(boot)+120)/300)
        budget[stage]=dict(measured_seconds=values,shards=count//12,boot_seconds=max(boot),
                           estimated_gpu_hours=4*estimate/3600,time_min_minutes=max(10,minimum),
                           time_limit_minutes=max(minimum+5,maximum))
    return budget


if __name__=="__main__":
    stage=plan()[sys.argv[1]]
    print(stage["time_min_minutes"], stage["time_limit_minutes"])
