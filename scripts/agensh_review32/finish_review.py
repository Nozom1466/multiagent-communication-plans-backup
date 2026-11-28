"""Wait for the two registered native arms, then build and check the paired report."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

from review_design import BASELINE, CONTROL_MANIFEST, HERE, OUT, ROOT
from design import read, sha, write

DOC = ROOT/"experiments/agensh/review32"
RELEASE = OUT/"analysis/release.json"
STATUS = OUT/"report_status.json"
PILOT_ANALYSIS = OUT/"pilot_analysis"


def record(stage, **details):
    write(STATUS,dict(stage=stage,host=socket.gethostname(),pid=os.getpid(),unix=time.time(),**details))


def check_release():
    data = read(RELEASE)
    if (data.get("complete") is not True or data.get("formal_pairs")!=360 or data.get("formal_episodes")!=720
            or data.get("manifest_sha256")!=CONTROL_MANIFEST):
        raise ValueError("The report certificate does not cover 360 native pairs")
    coverage=OUT/"analysis/coverage.json"
    if data.get("coverage_sha256")!=sha(coverage):
        raise ValueError("The paired analysis coverage differs from the published certificate")
    for folder, field in ((RELEASE.parent,"tables"),(DOC,"deliverables")):
        for name, digest in data[field].items():
            path=folder/name
            if not path.resolve().is_relative_to(folder.resolve()) or sha(path)!=digest:
                raise ValueError("Published evidence differs from certificate: "+name)
    expected = data["deliverables"]
    confirmed={}
    for name in ("review32_report_zh.tex","review32_report_zh.pdf","review32_evidence.zip"):
        dest = DOC/name
        h=sha(dest)
        if h!=expected.get(name):
            raise ValueError("Deliverable hash mismatch for "+name)
        confirmed[name]=h
    with (DOC/"review32_report_zh.pdf").open("rb") as f:
        if f.read(5)!=b"%PDF-":
            raise ValueError("PDF header")
    with ZipFile(DOC/"review32_evidence.zip") as z:
        if z.testzip() is not None:
            raise ValueError("Damaged paired evidence ZIP")
    return confirmed


def check_pilot_pairs():
    if not (OUT/"freeze.json").is_file():
        return False
    if not PILOT_ANALYSIS.is_dir():
        with tempfile.TemporaryDirectory(prefix=".calibration-analysis-",dir=OUT) as tmp:
            stage=Path(tmp)/"pairs"
            subprocess.run([sys.executable,str(HERE/"analysis.py"),"--pilot","--output",str(stage)],
                           cwd=ROOT,check=True)
            stage.rename(PILOT_ANALYSIS)
    summary=read(PILOT_ANALYSIS/"coverage.json")
    measured=(summary["scope"],summary["paired_blocks"],summary["observed_episodes"],
              summary["worker_episodes"],summary["formal_episodes"],summary["formal_pairs"])
    if measured!=("pilot",4,8,256,0,0):
        raise ValueError("Expected four independent calibration pairs")
    return True


def finish(watch, standby=False):
    if sha(BASELINE/"manifest.json")!=CONTROL_MANIFEST or sha(OUT/"manifest.json")!=CONTROL_MANIFEST:
        raise ValueError("The two arms must share one immutable registration")
    ids=[c["id"] for c in read(OUT/"manifest.json")["cases"]]
    if len(set(ids))!=len(ids) or len(ids)!=360:
        raise ValueError("Expected exactly 360 registered native teams per arm")
    with (OUT/"report.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX if standby else fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        try:
            pilot_verified=False
            while True:
                if not pilot_verified:
                    pilot_verified=check_pilot_pairs()
                counts={key:sum((root/"main"/cid/"DONE.json").is_file() for cid in ids)
                        for key,root in (("cooperative",BASELINE),("review_first",OUT))}
                if counts=={"cooperative":360,"review_first":360}:
                    if not RELEASE.exists():
                        record("replaying_and_publishing",completion_markers=counts)
                        subprocess.run([sys.executable,str(HERE/"analysis.py"),"--publish"],cwd=ROOT,check=True)
                    files=check_release()
                    record("paired_report_verified",formal_pairs=360,formal_episodes=720,
                           deliverables=files,certificate_sha256=sha(RELEASE))
                    return
                record("awaiting_both_arms",completion_markers=counts,calibration_pairs_verified=4 if pilot_verified else 0)
                if not watch:
                    return
                time.sleep(50)
        except Exception as exc:
            record("requires_attention",reason=f"{type(exc).__name__}: {exc}")
            raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--watch",action="store_true")
    p.add_argument("--standby",action="store_true",help="Wait for another publisher to release its lock")
    args=p.parse_args()
    finish(args.watch,args.standby)
