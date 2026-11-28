"""Publish scheduler and checksum-validated episode accounting, including every requeue."""
import collections
import csv
from datetime import datetime, timezone
import subprocess
from design import OUT, read, write
from work import completed, fingerprint


def episode_attempts(plan, source):
    """Count interrupted scientific attempts separately from selected outcomes and scheduler preempts."""
    evidence = {}
    for mode, cases in (("pilot",plan["pilot_cases"]), ("main",plan["cases"])):
        for case in cases:
            stage = case["stage"]
            out = evidence.setdefault(stage, dict(cases_started=0, attempts_started=0, selected=0,
                                                  cases_with_restarts=0, nonselected=[]))
            folder = OUT/mode/case["id"]
            marker = read(folder/"DONE.json") if (folder/"DONE.json").is_file() else {}
            accepted = marker.get("attempt") if marker.get("source") == source else None
            attempts = []
            for trial in sorted(folder.glob("attempt-*")):
                launch_file = trial/"launch.json"
                if launch_file.is_file() and read(launch_file).get("source") == source:
                    attempts.append(trial)
            out["cases_started"] += bool(attempts)
            out["attempts_started"] += len(attempts)
            out["cases_with_restarts"] += len(attempts)>1
            out["selected"] += accepted is not None
            for trial in attempts:
                if trial.name == accepted:
                    continue
                events = trial/"events.jsonl"
                out["nonselected"].append(dict(case=case["id"], attempt=trial.name,
                                              event_bytes=events.stat().st_size if events.exists() else 0,
                                              has_outcome=(trial/"outcome.json").is_file(),
                                              has_complete_successor=accepted is not None))
    return evidence


def collect(deep=False):
    jobs={}
    for row in csv.reader((OUT/"jobs.tsv").read_text().splitlines(),delimiter="\t"):
        jobs[row[0]]=row[1]
    ids=",".join(jobs)
    raw=subprocess.check_output(["sacct","--array","-X","-D","-nP","-j",ids,"-o",
        "JobIDRaw,JobID%45,State%30,Restarts,Submit,Start,End,ElapsedRaw,AllocTRES%200,NodeList%60,ExitCode"],text=True)
    queue=subprocess.run(["squeue","-r","-h","-j",ids,"-o","%i|%T|%r"],text=True,capture_output=True)
    allocations=[];total_gpu_seconds=collections.Counter()
    for r in csv.reader(raw.splitlines(),delimiter="|"):
        raw_id,job,state,restarts,submit,start,end,seconds,tres,nodes,exit_code=r
        base,_,index=job.partition("_")
        acct=jobs[base]
        resources=dict(t.split("=",1) for t in tres.split(",") if t)
        cards=int(resources.get("gres/gpu",0))
        if cards and (cards!=4 or resources.get("gres/gpu:l40s")!="4"):
            raise ValueError(f"Unexpected resources for {job}: {tres}")
        total_gpu_seconds[acct]+=int(seconds)*cards
        allocations.append(dict(job=job,physical=raw_id,stage=acct,shard=index,submit=submit,start=start,end=end,
            state=state,exit_code=exit_code,restarts=int(restarts),seconds=int(seconds),gpu_seconds=int(seconds)*cards,
            resources=tres,nodes=nodes))
    key,_=fingerprint();plan=read(OUT/"manifest.json")
    done=collections.Counter()
    for mode,cases in (("pilot",plan["pilot_cases"]),("main",plan["cases"])):
        for c in cases:
            if completed(OUT/mode/c["id"],key,deep=deep):
                done[c["stage"]]+=1
    data=dict(time=datetime.now(timezone.utc).isoformat(),deep_verified=deep,complete=dict(done),jobs=jobs,
              live_jobs=queue.stdout.strip().splitlines(),allocations=allocations,
              gpu_hours={k:v/3600 for k,v in total_gpu_seconds.items()})
    if deep:
        data["episode_attempts"]=episode_attempts(plan,key)
    write(OUT/"accounting.json",data)
    return data


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--deep",action="store_true")
    r=collect(parser.parse_args().deep)
    print(r["complete"],r["gpu_hours"],len(r["live_jobs"]))
