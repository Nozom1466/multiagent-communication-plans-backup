"""Preserve scheduler accounting and separate episode, probe and allocation costs."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import time


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    jobs=sorted({m[1] for f in (a.root/'slurm').glob('*.log') if f.name.startswith(('engineering','evaluation'))
                 if (m:=re.search(r'-(\d+)\.log$',f.name))})
    if not jobs:raise SystemExit('No GPU job logs yet')
    cmd=['sacct','-D','-X','-P','-n','-j',','.join(jobs),'-S','2026-12-02',
         '--format=JobIDRaw,State,ElapsedRaw,AllocTRES,Submit,Start,End']
    raw=subprocess.check_output(cmd,text=True);(a.out/'sacct.txt').write_text(raw)
    rows=[];seen=set()
    for line in raw.splitlines():
        v=line.split('|')
        if len(v)<7:continue
        job,state,seconds,tres,submitted,started,ended=v[:7]
        key=(job,submitted,started,ended)
        if key in seen:continue
        seen.add(key);resources=dict(x.split('=',1) for x in tres.split(',') if '=' in x)
        gpus=int(resources.get('gres/gpu',0));elapsed=int(seconds or 0)
        rows.append(dict(job=job,state=state,elapsed_seconds=elapsed,gpus=gpus,gpu_hours=elapsed*gpus/3600,
                         allocated_host_memory=resources.get('mem'),allocated_cpus=resources.get('cpu'),
                         submitted=submitted,started=started,ended=ended))
    with (a.out/'allocations.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['job']);w.writeheader();w.writerows(rows)
    probes=[]
    for file in (a.root/'logs').glob('*/semantic_calibration.json'):
        d=json.loads(file.read_text());responses=[e['response'] for e in d['events'] if e['kind']=='verifier_response']
        probes.append(dict(file=str(file),passed=d['passed'],seconds=d['seconds'],requests=len(responses),
                           prompt_tokens=sum(r.get('usage',{}).get('prompt_tokens',0) for r in responses),
                           completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in responses)))
    result=dict(at=time.time(),command=cmd,job_ids=jobs,recorded_allocation_gpu_hours=sum(r['gpu_hours'] for r in rows),
                all_recorded_allocations_terminal=all(r['state'] not in ['RUNNING','PENDING','COMPLETING'] for r in rows),
                semantic_probe_costs=probes,
                note='Allocation time includes startup, idle time and retained failed engineering runs when present in scheduler history. Episode and token costs are separate; pending allocations have zero allocated GPU time. Scheduler retention/requeue visibility limits are preserved in sacct.txt.')
    (a.out/'costs.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['semantic_probe_costs','command']}))


if __name__=='__main__':main()
