"""Bounded serial orchestration of the unchanged independent case auditor.

Only case proofs and batch receipts are written. This never publishes a full
cohort summary; the standard audit CLI must aggregate and perform final rehash.
"""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/handoff32-2026-11-28"
SOURCE=Path(__file__).with_name("audit_independent.py")


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_bytes())


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--max-cases",type=int,default=48);args=parser.parse_args()
    if not 1<=args.max_cases<=64:raise ValueError("Use a bounded batch of1–64 cases")
    pointer=OUT/"audit/accepted_auditor.json";pointer_sha=sha(pointer);source_sha=sha(SOURCE)
    if read(pointer)["accepted_audit_source_sha256"]!=source_sha:raise ValueError("Current auditor is not the accepted source")
    spec=importlib.util.spec_from_file_location("independent_case_audit",SOURCE)
    audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
    with (OUT/"audit/dispatcher.lock").open("a+b") as dispatcher,(OUT/"audit/formal/lock").open("a+b") as lock:
        try:
            fcntl.flock(dispatcher,fcntl.LOCK_EX|fcntl.LOCK_NB)
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps(dict(skipped="audit_writer_busy")));return
        manifest,inventory,registration=audit.audit_registration();audit._INVENTORY=inventory
        regressions=audit.regression_tests()
        cases=[]
        for case in manifest["cases"]:
            marker=OUT/"main"/case["id"]/"DONE.json"
            if not marker.exists():continue
            proof=OUT/"audit/formal/cases"/(case["id"]+".json")
            previous=read(proof) if proof.exists() else {}
            if previous.get("passed") and previous.get("audit_source_sha256")==source_sha and previous.get("marker_sha256")==sha(marker):continue
            cases.append(case)
            if len(cases)==args.max_cases:break
        identity=uuid.uuid4().hex;started=time.time()
        receipt=OUT/"audit/batches"/(str(time.time_ns())+"-"+identity+".json")
        record=dict(run_id=identity,job="existing-"+os.environ.get("SLURM_JOB_ID","unallocated"),existing_allocation_id=os.environ.get("SLURM_JOB_ID"),
                    new_allocation=False,mode="bounded_independent_audit_batch",submitted_at=started,
                    resources=dict(cpus=1,gpus=0,memory="4G"),command=[sys.executable,str(Path(__file__).resolve()),"--max-cases",str(args.max_cases)],
                    audit_source_sha256=source_sha,accepted_auditor_pointer_sha256=pointer_sha,helper_source_sha256=sha(Path(__file__)),
                    case_ids=[case["id"] for case in cases],receipt=str(receipt.relative_to(OUT)),full_cohort_release=False)
        archive=OUT/"audit/source"/(Path(__file__).stem+"-"+record["helper_source_sha256"]+".py")
        if not archive.exists():archive.write_bytes(Path(__file__).read_bytes())
        ledger=OUT/"audit/jobs.json";records=read(ledger);records.append(record);audit.write(ledger,records)
        audit.write(receipt,dict(record,phase="started"))
        results=[audit.audit_one_task((case,"formal",registration,None,source_sha,True)) for case in cases]
        if sha(SOURCE)!=source_sha or sha(pointer)!=pointer_sha:raise ValueError("Auditor/pointer changed during batch")
        errors=[dict(id=item["id"],errors=item.get("errors")) for item in results if not item["passed"]]
        record.update(finished=time.time(),exit_code=1 if errors else 0,passed=not errors,completed_cases=len(results),regressions_passed=regressions["passed"],errors=errors)
        audit.write(receipt,dict(record,phase="finished"))
        records=read(ledger)
        for index,prior in enumerate(records):
            if prior.get("run_id")==identity:records[index]=record;break
        else:raise ValueError("Batch ledger receipt disappeared")
        audit.write(ledger,records)
        print(json.dumps(dict(passed=not errors,cases=len(results),seconds=record["finished"]-started,errors=errors,source_sha256=source_sha)))
        if errors:raise SystemExit(1)


if __name__=="__main__":main()
