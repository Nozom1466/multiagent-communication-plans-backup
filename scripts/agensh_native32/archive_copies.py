"""Find additional 32-seat native traces in the project's earlier released data bundles without extracting them."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import tarfile

from design import ROOT, OUT, describe, sha, verify_base, write

OLD=ROOT/"results/agensh"


def stream_sha(stream, first=b""):
    dig=hashlib.sha256(first)
    while block:=stream.read(2**20):
        dig.update(block)
    return dig.hexdigest()


def packaged_events(path, known):
    counts=Counter()
    distinct=set()
    unexpected=[]
    calibration_goals=[]
    with tarfile.open(path,"r|gz") as tf:
        for m in tf:
            if not m.isfile() or not m.name.endswith("/events.jsonl"):
                continue
            f=tf.extractfile(m)
            first=f.readline()
            opening=json.loads(first)
            if opening["kind"]!="setup" or not opening.get("workers"):
                raise ValueError(f"Unrecognized native trace: {m.name}")
            n=len(opening["workers"])
            if n!=32:
                counts[f"other_{n}_seats"]+=1; continue
            case=opening["caseSpec"]
            if case.get("mode")!="main" or opening["model"]=="script":
                if opening["model"]=="script":
                    counts["32_scripted"]+=1; continue
                if case.get("mode")!="pilot":
                    raise ValueError(f"Unclassified native 32-seat source: {m.name}")
                k=f"{case['world']}/{case['seed']}"
                baseline=describe([case])[k]
                if set(baseline["workers"])!=set(opening["workers"]):
                    raise ValueError("Wrong pilot roster")
                matching=all(w["assignment"]==baseline["workers"][role]["assignment"] and
                             w["job"]==baseline["workers"][role]["job"] for role,w in opening["workers"].items())
                digest=hashlib.sha256(first); seen=set(); inputs=0
                for line in f:
                    digest.update(line)
                    event=json.loads(line)
                    if event["kind"]=="input":
                        inputs+=1;role=event["role"];seen.add(role)
                        matching=matching and (event["messages"][0]["content"]==baseline["common"]
                            and event["messages"][-1]["content"].startswith(baseline["workers"][role]["assignment"]+"\n"))
                matching=matching and seen==set(baseline["workers"])
                counts["32_model_pilot_cooperative" if matching else "32_model_pilot_requires_review"]+=1
                calibration_goals.append(dict(id=case["id"],trace_sha256=digest.hexdigest(),inputs=inputs,matching=matching))
                continue
            digest=stream_sha(f,first)
            distinct.add(digest)
            if digest==known.get(case["id"]):
                counts["32_formal_identical_to_verified_cooperation"]+=1
            else:
                counts["32_formal_requires_separate_review"]+=1
                unexpected.append(dict(case_id=case["id"],member=m.name,trace_sha256=digest))
    return dict(archive_sha256=sha(path),counts=dict(counts),distinct_32_formal_trace_digests=len(distinct),
                unclassified=unexpected,calibration_goals=calibration_goals)


def main():
    verify_base()
    if sha(OUT/"program/scale.mjs")!=sha(OLD/"scale32/program/scale.mjs"):
        raise ValueError("Native job definition changed")
    table=OUT/"alignment/archive_inventory_cases.csv"
    with table.open(encoding="utf-8-sig") as f:
        known={r["case_id"]:r["trace_sha256"] for r in csv.DictReader(f) if r["goal_or_role_mismatch_seats"]=="0"}
    if len(known)!=240 or len(set(known.values()))!=240:
        raise ValueError("Need the complete checked historical cooperation inventory")
    first=OLD/"Agensh_Experiments.tar.gz"
    scale=OLD/"scale32/delivery/Agensh_32_vs_8.tar.gz"
    db=OLD/"trajectory/trajectories.sqlite3"
    bundle=OLD/"trajectory/delivery/Agensh_Trajectory_Analysis.tar.gz"
    archives={str(p.relative_to(ROOT)):packaged_events(p,known) for p in (first,scale)}
    nested={str(p.relative_to(ROOT)):sha(p) for p in (scale,db)}
    verified=set()
    with tarfile.open(bundle,"r|gz") as tf:
        for m in tf:
            if not m.isfile():continue
            if m.name in nested:
                if stream_sha(tf.extractfile(m))!=nested[m.name]:
                    raise ValueError("Nested source disagrees with local source: "+m.name)
                verified.add(m.name)
            elif m.name.endswith(("/events.jsonl",".sqlite3",".tar.gz")):
                raise ValueError("Unreviewed embedded raw source: "+m.name)
    if verified!=set(nested):
        raise ValueError("Missing nested raw archive or SQLite source")
    with sqlite3.connect(db.as_uri()+"?mode=ro&immutable=1",uri=True) as con:
        ids=list(con.execute("SELECT trace_sha FROM cases WHERE size = 32"))
    db_hashes=Counter(row[0] for row in ids)
    equality=db_hashes==Counter(known.values())
    result=dict(scope="Project's three native release tarballs and the selected-trajectory SQLite archive. Independent of the separate finite-action phase2 data. Other storage outside these paths is not inferred.",
        original_cooperative_case_inventory_sha256=sha(table),raw_bundles=archives,
        trajectory_release_sha256=sha(bundle),verified_nested_members=nested,
        sqlite_32_seat_case_rows=len(ids),sqlite_same_multiset_as_verified_240=equality,
        sqlite_unknown_digests=sorted(set(db_hashes)-set(known.values())))
    write(OUT/"alignment/archive_copies.json",result)
    print(json.dumps(dict(native_packages=len(archives)+1,counts=[v["counts"] for v in archives.values()],
                          sqlite_rows=len(ids),sqlite_matches=equality),indent=2))


if __name__=="__main__":main()
