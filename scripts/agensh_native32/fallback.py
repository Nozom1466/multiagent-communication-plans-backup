"""Resume one shared-storage cooperative-only supervisor after its original CPU allocation exits."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

from design import HERE, OUT, ROOT, read


def finished(mode):
    if mode=="controller":
        path=OUT/"controller.json"
        return path.is_file() and read(path).get("status")=="complete"
    path=OUT/"appendix_status.json"
    if not path.is_file():return False
    status=read(path)
    pdf=ROOT/"experiments/agensh/native32/cooperative_baseline.pdf"
    return (status.get("stage")=="cooperative_appendix_verified" and status.get("controls")==360
            and pdf.is_file() and hashlib.sha256(pdf.read_bytes()).hexdigest()==status.get("pdf_sha256"))


def resume(mode):
    lock_name="controller.lock" if mode=="controller" else "appendix.lock"
    script="control.py" if mode=="controller" else "finish_cooperation.py"
    while not finished(mode):
        # Release before launching: both real supervisors acquire this same lock themselves.
        with (OUT/lock_name).open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
        if finished(mode):return
        proc=subprocess.run([sys.executable,"-u",str(HERE/script)],cwd=ROOT)
        if finished(mode):return
        if proc.returncode:
            raise RuntimeError(f"{script} exited {proc.returncode}; see the retained supervisor and Slurm logs")
        time.sleep(2)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["controller","appendix"])
    arg=parser.parse_args()
    with (OUT/("fallback-"+arg.mode+".lock")).open("a") as wrapper_lock:
        try:
            fcntl.flock(wrapper_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit(0)
        if finished(arg.mode):
            print(arg.mode,"already verified",flush=True)
        else:
            print(arg.mode,"fallback entered",os.environ.get("SLURM_JOB_ID"),flush=True)
            resume(arg.mode)
