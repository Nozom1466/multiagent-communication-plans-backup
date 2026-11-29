"""Persistent CPU-only incremental and final independent native audit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/handoff32-2026-11-28"
SCRIPT=Path(__file__).with_name("audit_independent.py")


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,data):
    temp=path.with_suffix(".tmp");temp.write_text(json.dumps(data,sort_keys=True)+"\n");os.replace(temp,path)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--workers",type=int,default=4);parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    original=sha(SCRIPT);manifest=json.loads((OUT/"manifest.json").read_bytes())
    cases={case["id"] for case in manifest["cases"]};previous=-1;last_audit=0
    logs=OUT/"audit"/"logs";logs.mkdir(parents=True,exist_ok=True)
    while True:
        if sha(SCRIPT)!=original:raise RuntimeError("Independent audit source changed; restart watcher explicitly with preserved provenance")
        completed={path.parent.name for path in (OUT/"main").glob("*/DONE.json")} & cases
        final=len(completed)==len(cases)
        status=dict(job=os.environ.get("SLURM_JOB_ID"),observed_at=time.time(),completed=len(completed),expected=len(cases),
                    last_audited_count=previous,source_sha256=original,workers=args.workers,final=final)
        write(OUT/"audit"/"watcher_status.json",status)
        due=final or args.once or (len(completed)>=10 and (len(completed)-previous>=60 or time.time()-last_audit>=600))
        if due and (final or args.once or len(completed)>previous):
            command=[sys.executable,str(SCRIPT),"formal","--workers",str(args.workers)]
            if not final:command.extend(["--available-only","--trust-cached-markers"])
            log=logs/("watch-audit-"+str(int(time.time()))+".out")
            print(json.dumps(dict(command=command,completed=len(completed),final=final,log=str(log))),flush=True)
            with log.open("w") as stream:subprocess.run(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=True)
            summary=json.loads((OUT/"audit/formal/summary.json").read_bytes())
            previous=summary["audited_cases"];last_audit=time.time()
            print(json.dumps(dict(audited=previous,complete=summary["complete"],passed=summary["passed"],missing=summary["missing"],errors=len(summary["errors"]),
                                  corrected_primary_labels=len(summary["primary_label_corrections"]))),flush=True)
            if final:
                if not summary["passed"] or not summary["final_raw_hash_revalidation"]:raise RuntimeError("Final independent gate did not pass")
                write(OUT/"audit"/"watcher_status.json",dict(status,finished=time.time(),passed=True,last_audited_count=previous))
                return
        if args.once:return
        time.sleep(90)


if __name__=="__main__":main()
