"""Durable promotion after validated engineering; no result-dependent tuning."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

from design import ROOT
from operations import status,freeze,submit
from run_cases import DEFAULT_OUT,write
from recover_jobs import tick


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=DEFAULT_OUT)
    p.add_argument('--shards',type=int,default=4);p.add_argument('--hours',type=float,default=24)
    args=p.parse_args();end=time.monotonic()+args.hours*3600
    lock=(args.root/'operations/.controller.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    marker=args.root/'operations/controller_status.json';submission=args.root/'operations/evaluation_submission.json'
    submission_failures=0
    while time.monotonic()<end:
        stats=status(args.root)
        write(marker,dict(at=time.time(),state='monitoring',counts={k:{a:v[a] for a in ['accepted','expected']} for k,v in stats.items()}))
        submitted=json.loads(submission.read_text()) if submission.exists() else None
        if stats['engineering']['accepted']==stats['engineering']['expected'] and not (submitted and submitted.get('complete')):
            frozen=freeze(args.root)
            try:
                jobs=submit(args.root,frozen,args.shards)
            except subprocess.CalledProcessError as error:
                submission_failures+=1
                write(marker,dict(at=time.time(),state='submission_retry_pending',failure_count=submission_failures,error=str(error)))
                if submission_failures>=3:raise
                time.sleep(45)
                continue
            print(json.dumps(dict(promoted=True,jobs=jobs)),flush=True)
        phase='evaluation' if submission.exists() else 'engineering'
        tick(args.root,phase)
        if stats['evaluation']['accepted']==stats['evaluation']['expected']:
            python='/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python'
            out=args.root/'analysis'
            subprocess.run([python,str(Path(__file__).with_name('analyze.py')),'--root',str(args.root),
                            '--out',str(out),'--require-complete'],cwd=ROOT,check=True)
            write(marker,dict(at=time.time(),state='analysis_ready_for_review',accepted=180,analysis=str(out)))
            return
        time.sleep(45)
    write(marker,dict(at=time.time(),state='monitoring_allocation_expired',counts=stats))


if __name__=='__main__':main()
