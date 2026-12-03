"""Read-only progress monitoring; output stays outside the sealed evidence tree."""
import argparse
from collections import Counter
from datetime import datetime
import fcntl
import json
from pathlib import Path
import subprocess
import time

from run_cases import write


def snapshot(root):
    receipt=json.loads((root/'operations/evaluation_submission.json').read_text())
    jobs=[j['job'] for j in receipt['jobs']]
    recovery=root/'operations/evaluation_recovery_submissions.json'
    if recovery.exists():jobs += [j['job'] for j in json.loads(recovery.read_text())]
    result=subprocess.run(['squeue','-h','-j',','.join(jobs),'-o','%i|%T|%M|%R'],capture_output=True,text=True)
    states=[]
    for line in result.stdout.splitlines():
        job,state,elapsed,reason=line.split('|',3)
        states.append(dict(job=job,state=state,elapsed=elapsed,reason=reason))
    completed=[]
    for marker in (root/'evaluation').glob('*/DONE.json'):
        d=json.loads(marker.read_text());completed.append(dict(case=d['case']['id'],accepted_at=d['accepted_at']))
    counts=Counter(s['state'] for s in states)
    controller=json.loads((root/'operations/controller_status.json').read_text())
    recovery_status=json.loads((root/'operations/evaluation_recovery_status.json').read_text())
    return dict(at=time.time(),local_time=datetime.now().astimezone().isoformat(timespec='seconds'),
                accepted=len(completed),expected=180,percent=round(len(completed)/180*100,1),
                job_states=dict(counts),jobs=states,latest_cases=sorted(completed,key=lambda r:r['accepted_at'])[-3:],
                controller=controller['state'],review_required=recovery_status['review_required'],
                recovery_submissions=recovery_status['recovery_submissions'],scheduler_stderr=result.stderr.strip())


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--hours',type=float,default=6);p.add_argument('--interval',type=float,default=45);p.add_argument('--once',action='store_true')
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    lock=(a.out/'.monitor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    deadline=time.monotonic()+a.hours*3600
    while time.monotonic()<deadline:
        value=snapshot(a.root);write(a.out/'latest.json',value)
        with (a.out/'history.jsonl').open('a') as f:f.write(json.dumps(value)+'\n')
        status={k:value[k] for k in ['local_time','accepted','expected','percent','job_states','controller','review_required']}
        print(json.dumps(status),flush=True)
        text=f"# Formal comparison progress\n\nUpdated: {value['local_time']}\n\nCompleted and audited: **{value['accepted']}/180 ({value['percent']}%)**\n\n"
        text+=f"GPU allocations: {value['job_states']}\n\nController: {value['controller']}\n\nReview items: {value['review_required']}\n\n"
        text+='One case is one complete eight-agent task episode. Calibration cases are excluded. A running allocation may still be starting its services.\n'
        (a.out/'README.md').write_text(text)
        if a.once or (a.out.parent/'PUBLISHED.json').exists():return
        time.sleep(a.interval)


if __name__=='__main__':main()
