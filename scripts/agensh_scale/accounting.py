"""Export physical Slurm allocations, retaining preempted attempts and service startup."""
import json
import subprocess
from analyze import OUT, save


def collect():
    ids={}
    for phase in ("check","pilot","main"):
        for p in (OUT/"logs").glob(phase+"-*.log"):
            ids[p.stem.split("-")[1].split("_")[0]]=phase
    assert set(ids.values())=={"check","pilot","main"}
    data=subprocess.check_output(["sacct","-X","--duplicates","-P","-n","-j",",".join(sorted(ids)),
                "-o","JobIDRaw,JobID%40,State%30,ElapsedRaw,AllocTRES%180,Restarts,Submit,Start,End,NodeList%45"],text=True)
    rows=[]
    for line in data.splitlines():
        raw,job,state,elapsed,tres,restart,submit,start,end,node=line.split("|")[:10]
        assert state.split()[0] not in ("RUNNING","PENDING","COMPLETING","CONFIGURING"),(job,state)
        cards=next((int(s.split("=")[1]) for s in tres.split(",") if s.startswith("gres/gpu=")),0)
        phase=ids[job.split("_")[0]]
        if cards:
            assert cards==1 and "gres/gpu:l40s=1" in tres.lower()
        rows.append(dict(phase=phase,job=job,physical_id=raw,state=state,allocated_seconds=int(elapsed),
                         gpu_seconds=int(elapsed)*cards,restarts=int(restart),node=node,
                         submit=submit,start=start,end=end,resources=tres))
    assert rows and sum(r["gpu_seconds"] for r in rows if r["phase"]=="main")>0
    attempts=[]
    for phase in ("check","pilot","main"):
        for marker in sorted((OUT/phase).glob("*/DONE.json")):
            selected=json.loads(marker.read_text())["attempt"]
            for path in sorted(marker.parent.glob("attempt-*")):
                launch=path/"launch.json";meta=json.loads(launch.read_text()) if launch.exists() else {}
                trace=path/"events.jsonl"
                attempts.append(dict(phase=phase,case=marker.parent.name,attempt=path.name,selected=int(path.name==selected),
                                     host=meta.get("host",""),job=meta.get("job",""),physical=meta.get("physical",""),
                                     trace_bytes=trace.stat().st_size if trace.exists() else 0,
                                     outcome_written=int((path/"outcome.json").is_file()),audit_written=int((path/"audit.json").is_file())))
    assert sum(a["selected"] for a in attempts)==36+12+480
    save("physical_attempts",attempts)
    save("slurm_accounting",rows)
    return rows


if __name__=="__main__":
    collect()
