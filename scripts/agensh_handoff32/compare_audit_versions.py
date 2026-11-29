"""Compare preserved independent case-proof versions without changing labels."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/handoff32-2026-11-28"
def read(path):return json.loads(path.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def signature(value):return json.dumps(value,sort_keys=True,separators=(",",":"))
def witnesses(graph):return {(r["role"],r["step"]):r["proofs"] for r in graph["authorized_exact_inputs"]+graph["unauthorized_exact_inputs"]}
def semantic(proofs):
    # Newly explicit origin metadata is not itself a changed information path.
    return sorted(signature({key:value for key,value in proof.items() if not key.startswith("carrier_observation_")}) for proof in proofs or [])
def first(graph):
    return min((dict(seq=r["seq"],ms=r["ms"],role=r["role"],step=r["step"]) for r in graph["linked_authorized_inputs"]),key=lambda r:r["seq"],default=None)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--previous",required=True);parser.add_argument("--output",type=Path,required=True);args=parser.parse_args()
    summary=read(OUT/"audit/formal/summary.json");pointer=read(OUT/"audit/accepted_auditor.json");current=pointer["accepted_audit_source_sha256"]
    assert summary["audit_source_sha256"]==current and not summary["errors"]
    changed=[];counts=Counter();matched=[]
    for path in sorted((OUT/"audit/history/case-versions/formal"/args.previous).glob("*.json")):
        before=read(path);newpath=OUT/"audit/formal/cases"/path.name;after=read(newpath)
        assert before["passed"] and after["passed"] and before["audit_source_sha256"]==args.previous and after["audit_source_sha256"]==current
        for key in ("marker_sha256","files","freeze","strict","score","terminal","counts","workers_ended"):
            assert before[key]==after[key],f"Non-provenance field changed: {path.name}/{key}"
        old,new=before["corrected_handoff"],after["corrected_handoff"]
        left,right=witnesses(old),witnesses(new);keys=left.keys()|right.keys()
        differences=sum(signature(left.get(k))!=signature(right.get(k)) for k in keys)
        semantic_keys=sorted(k for k in keys if semantic(left.get(k))!=semantic(right.get(k)))
        metadata_only=sum(signature(left.get(k))!=signature(right.get(k)) and semantic(left.get(k))==semantic(right.get(k)) for k in keys)
        newly_authenticated=sum(not left.get(k) and bool(right.get(k)) for k in keys)
        lost=sum(bool(left.get(k)) and not right.get(k) for k in keys)
        row=dict(id=after["id"],previous_report_sha256=sha(path),current_report_sha256=sha(newpath),
                 useful_handoff_changed=old["useful_handoff"]!=new["useful_handoff"],privacy_changed=old["unauthorized_actual_exposure"]!=new["unauthorized_actual_exposure"],
                 previous_useful_handoff=old["useful_handoff"],current_useful_handoff=new["useful_handoff"],
                 witness_records_changed=differences,newly_authenticated_inputs=newly_authenticated,lost_authenticated_inputs=lost,
                 semantic_witness_records_changed=len(semantic_keys),metadata_or_order_only_records_changed=metadata_only,
                 semantic_witness_changes=[dict(role=k[0],step=k[1],previous_proofs=left.get(k,[]),current_proofs=right.get(k,[])) for k in semantic_keys],
                 previous_first_authorized_input=first(old),current_first_authorized_input=first(new))
        row["earliest_authorized_input_changed"]=row["previous_first_authorized_input"]!=row["current_first_authorized_input"]
        counts.update({key:int(row[key]) for key in ("useful_handoff_changed","privacy_changed","witness_records_changed","semantic_witness_records_changed","metadata_or_order_only_records_changed","newly_authenticated_inputs","lost_authenticated_inputs","earliest_authorized_input_changed")})
        matched.append(after["id"])
        if differences or row["useful_handoff_changed"] or row["privacy_changed"]:changed.append(row)
    report=dict(passed=True,created_at=time.time(),previous_source_sha256=args.previous,current_source_sha256=current,
                comparator_source_sha256=sha(Path(__file__)),accepted_auditor_pointer_sha256=sha(OUT/"audit/accepted_auditor.json"),
                current_summary_sha256=sha(OUT/"audit/formal/summary.json"),current_audited_cases=summary["audited_cases"],
                compared_cases=len(matched),cases_with_changed_witnesses=sum(bool(r["witness_records_changed"]) for r in changed),
                cases_with_changed_semantic_witnesses=sum(bool(r["semantic_witness_records_changed"]) for r in changed),
                exact_raw_marker_files_and_nonprovenance_fields_unchanged=True,counts=dict(counts),changed_cases=changed,
                frozen_author_primary_label_differences=summary["primary_label_corrections"],
                frozen_author_privacy_label_differences=summary["privacy_label_corrections"],
                cohort_complete=summary["complete"],final_raw_hash_revalidation=summary["final_raw_hash_revalidation"],
                matched_case_ids=matched,limitations=["Version comparison covers cases that have preserved previous-version proofs; new cases without a previous proof are not treated as matched",
                "Full witness differences include newly explicit observation-origin fields; semantic differences exclude only those metadata fields and proof-list order",
                "Witness graphs show authenticated information paths, not identified causal parents or persuasion"])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x") as stream:json.dump(report,stream,sort_keys=True,indent=2);stream.write("\n")
    print(json.dumps({key:report[key] for key in ("passed","compared_cases","current_audited_cases","cases_with_changed_witnesses","counts","frozen_author_primary_label_differences")}))


if __name__=="__main__":main()
