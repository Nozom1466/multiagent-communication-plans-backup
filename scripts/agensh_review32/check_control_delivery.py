"""Independently check the retained cooperative-only packets before Page delivery."""
import argparse
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile
import csv

from review_report import ROOT, digest, pdf_text, require

RUN=ROOT/"results/agensh/native32"
DOC=ROOT/"experiments/agensh/native32"


def check_zip(path):
    with ZipFile(path) as z:
        require(z.testzip() is None,"Unreadable ZIP "+path.name)
        refs={}
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            expected,name=line.split("  ",1)
            require(name not in refs,"Duplicate checksum entry")
            with z.open(name) as f:
                h=hashlib.sha256()
                for chunk in iter(lambda:f.read(1<<20),b""):
                    h.update(chunk)
            require(h.hexdigest()==expected,"Incorrect packed member "+name)
            refs[name]=expected
    return refs


def check_report_packet(title,expected_cases):
    packet=RUN/"delivery"/(title+"_materials.zip")
    require(packet.with_suffix(".zip.sha256").read_text().split()[0]==digest(packet),"Packet digest")
    refs=check_zip(packet)
    files=[DOC/(title+".tex"),DOC/(title+".pdf"),packet]
    for p in files[:2]:
        require(refs["report/"+p.name]==digest(p),"Report source and ZIP differ")
    text=pdf_text(files[1])
    require(len(text)>=1 and any("合作" in s for s in text),"Unextractable Chinese PDF")
    with ZipFile(packet) as z:
        audit=json.loads(z.read("evidence/summary.json"))
        n=len(expected_cases)
        require((audit["episodes"],audit["workers"])==(n,32*n),"Incomplete summary")
        with z.open("evidence/episodes.csv") as source:
            ids=[r["case"] for r in csv.DictReader(io.TextIOWrapper(source,encoding="utf-8-sig",newline=""))]
        require(len(ids)==len(set(ids))==n and set(ids)==expected_cases,"Different native case sample")
        with z.open("evidence/worker_trajectories.csv.gz") as source, gzip.open(source,"rt",encoding="utf-8-sig",newline="") as f:
            seats=Counter((r["case"],r["actor"]) for r in csv.DictReader(f))
        require(set(seats)=={(c,f"W{i:02}") for c in ids for i in range(1,33)} and set(seats.values())=={1},
                "Missing or duplicated seat in cooperative report")
    return files


def formal():
    roster=json.loads((RUN/"manifest.json").read_text())["cases"]
    expected={c["id"] for c in roster}
    require(len(roster)==len(expected)==360,"Unexpected cooperative registration")
    count=sum((RUN/"main"/c/"DONE.json").is_file() for c in expected)
    source=json.loads((RUN/"appendix_status.json").read_text()) if (RUN/"appendix_status.json").is_file() else {}
    if count!=360 or source.get("stage")!="cooperative_appendix_verified":
        return dict(ready=False,cooperative_markers=count,production_stage=source.get("stage"),audited_pairs=0)
    files=check_report_packet("cooperative_baseline",expected)
    require(source["packet_sha256"]==digest(files[-1]) and source["pdf_sha256"]==digest(files[1]),"Control producer certificate")
    directory=RUN/"delivery/cooperative_trajectories"
    index=directory/"trajectory_index.json"
    metadata=json.loads(index.read_text())
    cohort=metadata["cohort"]
    require((cohort["episodes"],cohort["worker_episodes"],cohort["seats_per_episode"])==(360,11520,32),"Trajectory sample")
    files.append(index)
    require(bool(metadata["parts"]),"Missing independent trajectory packages")
    for part in metadata["parts"]:
        name=part["file"]
        require(Path(name).name==name,"Unexpected part path")
        path=directory/name
        require(path.stat().st_size==part["bytes"]<=metadata["limit_bytes"] and digest(path)==part["sha256"],"Part digest")
        refs=check_zip(path)
        for member in part["members"]:
            require(refs[member["member"]]==member["sha256"],"Part member/index mismatch")
        files.append(path)
    return dict(ready=True,cooperative_markers=360,verified_worker_episodes=11520,audited_pairs=0,
                files={str(p.relative_to(ROOT)):digest(p) for p in files})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical",action="store_true",help="Check only the retained 24-team Qwen source appendix")
    parser.add_argument("--record",action="store_true",help="Save this independent verification receipt")
    args=parser.parse_args()
    if args.historical:
        roster=json.loads((RUN/"manifest.json").read_text())["cases"]
        ids={r["historical_case"] for r in roster if r["models"]==["qwen"]}
        require(len(ids)==24,"Unexpected historical sample")
        files=check_report_packet("historical_trajectory",ids)
        result=dict(historical_controls=24,worker_episodes=768,
                    files={str(p.relative_to(ROOT)):digest(p) for p in files})
        target=RUN/"delivery/historical_independent_check.json"
    else:
        result=formal()
        target=RUN/"delivery/independent_control_check.json"
    if args.record:
        import datetime
        from tempfile import NamedTemporaryFile
        result["checked_utc"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
        with NamedTemporaryFile("w",dir=target.parent,delete=False) as temp:
            temp.write(json.dumps(result,indent=2)+"\n")
            pending=Path(temp.name)
        pending.replace(target)
    print(json.dumps(result))


if __name__=="__main__":
    main()
