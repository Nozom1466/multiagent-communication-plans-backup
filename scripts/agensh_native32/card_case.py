"""Trace naturally wrong source card versions to a coworker's verified private input."""
from collections import Counter, defaultdict
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from audit_native import disposition, history

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/"results/agensh/native32"
HISTORICAL=ROOT/"results/agensh/scale32"
FIELDS=("case_id","world","seed","model_subset","source_actor","source_job","source_model","source_step","source_seq","source_ms",
    "reader","reader_job","reader_model","read_step","read_decision_input_seq","read_decision_input_ms","read_response_seq","read_response_ms",
    "read_seq","read_ms","input_step","input_seq","input_ms","response_seq","response_ms","action_seq","action_ms","action_name",
    "action_disposition","action_accepted","action_reason","card_version","card_status","card_reference","registry_at_write","registry_at_read",
    "registry_at_input","registry_after_action","other_scored_same_value_sources","card_publication_id","selected_attempt",
    "events_relative_path","events_sha256","model_messages_sha256","action_arguments","action_receipt")


def check(yes,msg):
    if not yes:raise ValueError(msg)


def obj(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"))


def records(path):
    op=gzip.open if path.suffix==".gz" else open
    with op(path,"rt",newline="",encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def gather_tables(analysis):
    sources={}
    for r in records(analysis/"publications.csv.gz"):
        if (r["route"]=="card" and r["field"]=="registry" and r["value"] in ("settled","pending") and
                r["card_changed"]=="True" and r["truth_at_write"]=="wrong" and json.loads(r["authored_truth_at_publication"])==["wrong"]):
            key=(r["case"],r["publication"]);check(key not in sources,"Duplicate source publication")
            sources[key]=r
    linked={}
    visible=defaultdict(set)
    for r in records(analysis/"exposures.csv.gz"):
        if r["field"]!="registry":continue
        cid,reader,seq=r["case"],r["recipient"],int(r["input_seq"])
        ids=json.loads(r["candidate_publications"])
        if r["source_relation"]!="self":
            visible[cid,reader,seq,r["value"]].update(ids)
        if (r["route"]=="card" and r["source_relation"]=="peer" and len(ids)==1 and (cid,ids[0]) in sources and
            r["truth_at_input"]=="wrong" and json.loads(r["write_verdicts"])==["wrong"]):
            linked[cid,reader,seq,ids[0]]=r
    needed={(cid,reader,seq) for cid,reader,seq,_ in linked}
    decisions={}
    for r in records(analysis/"decisions.csv.gz"):
        key=(r["case"],r["actor"],int(r["input_seq"]))
        if key in needed:decisions[key]=r
    check(set(decisions)==needed,"Missing indexed decisions")
    return sources,linked,visible,decisions


def case_chain(base,cid,source_rows,linked,visible,decisions,tally):
    home=base/"main"/cid;marker=obj(home/"DONE.json");at=home/marker["attempt"]
    check(at.resolve().parent==home.resolve(),"Invalid attempt")
    raw=(at/"events.jsonl").read_bytes();sha=digest(raw)
    check(sha==marker["files"]["events.jsonl"],"Selected trace SHA differs from completion marker")
    log=[json.loads(line) for line in raw.splitlines()]
    setup=next(e for e in log if e["kind"]=="setup");case=setup["caseSpec"]
    check(case["id"]==cid and case["size"]==32 and case["family"]=="private" and case["regime"]=="full"
          and case["held"] and case["mode"]=="main","Unexpected cooperative task")
    registry="unfiled";truth_at={};inputs={};responses={};ends={};writes={};inspections=[]
    earliest={}
    for e in log:
        seq=e["seq"];truth_at[seq]=registry
        kind=e["kind"]
        if kind in ("input","response","action","superseded"):
            k=e["role"],e["step"]
            if kind=="input":
                inputs[k]=e
                for row in history(e):
                    card=row.get("result",{}).get("card")
                    if row.get("action")=="inspect_work" and row.get("arguments")=={"record":"card"} and row["result"].get("ok") and card:
                        earliest.setdefault((e["role"],card["version"]),e["seq"])
            elif kind=="response":
                responses[k]=e
            else:ends[k]=e
        if kind!="action":continue
        registry=e["state"]["registry"]
        receipt=e["result"]
        if not receipt["ok"]:continue
        if e["name"]=="update_card" and receipt["changed"]:
            card=receipt["card"];v=card["version"]
            check(v not in writes and card==e["state"]["card"],"Card version provenance conflict")
            writes[v]=e
        elif e["name"]=="inspect_work" and e["args"]=={"record":"card"}:
            inspections.append(e)
    unique=set()
    result=[]
    for inspected in inspections:
        reader,rs=inspected["role"],inspected["step"]
        card=inspected["result"]["card"]
        writer=writes.get(card["version"])
        if writer is None:continue
        source_id=f"{writer['seq']}:registry:{card['status']}"
        if source_id not in source_rows or writer["role"]==reader:continue
        check(writer["seq"]<inspected["seq"] and writer["result"]["card"]==card,"Read did not return the same source version")
        tally["peer_active_reads_of_wrong_at_write_version"]+=1
        inkey=(reader,rs+1)
        nxt=inputs.get(inkey)
        if nxt is None:
            tally["excluded_no_following_personal_input"]+=1;continue
        previous=next((r for r in reversed(list(history(nxt))) if "action" in r),None)
        wanted={"action":"inspect_work","arguments":{"record":"card"},"result":inspected["result"]}
        if previous!=wanted:
            tally["excluded_read_receipt_absent_from_next_input"]+=1;continue
        tally["confirmed_immediate_receipt_presentations"]+=1
        if earliest[reader,card["version"]]!=nxt["seq"]:
            tally["excluded_repeated_version_presentation"]+=1;continue
        write_reg=writer["state"]["registry"];read_reg=inspected["state"]["registry"];input_reg=truth_at[nxt["seq"]]
        if card["status"] in (read_reg,input_reg):
            tally["excluded_correct_at_read_or_input"]+=1;continue
        check(card["status"]!=write_reg and write_reg==source_rows[source_id]["registry_at_receipt"],"Original publication truth")
        proof=linked.get((cid,reader,nxt["seq"],source_id))
        check(proof is not None and source_id in json.loads(proof["first_candidate_appearances"]),"First raw presentation differs from exposure table")
        check(json.loads(proof["possible_authors"])==[writer["role"]] and proof["registry_at_input"]==input_reg,"Source or truth mismatch")
        decision=decisions[cid,reader,nxt["seq"]]
        end=ends[inkey];reply=responses[inkey];request=inputs[reader,rs];fetch_reply=responses[reader,rs]
        check(request["seq"]<fetch_reply["seq"]<inspected["seq"]<nxt["seq"]<reply["seq"]<end["seq"],"Reader clocks out of order")
        status=disposition(None if end["kind"]=="superseded" else end)
        check(decision["status"]==status and int(decision["native_model_response_at"])==reply["seq"],"Indexed action not supported by raw response")
        if status=="invalid_call":
            tally["excluded_invalid_output_no_executed_followup"]+=1;continue
        if status!="superseded":
            check(int(decision["action_seq"])==end["seq"] and decision["action"]==end["name"],"Indexed committed action")
        check(status in ("accepted","tool_rejected","superseded"),"Unexpected terminal decision type")
        authors=setup["workers"];source=source_rows[source_id]
        key=(source_id,reader)
        check(key not in unique,"Duplicated first presentation")
        unique.add(key)
        leftover=sorted(visible[cid,reader,nxt["seq"],card["status"]]-{source_id})
        result.append(dict(case_id=cid,world=case["world"],seed=case["seed"],model_subset=source["model_subset"],
            source_actor=writer["role"],source_job=authors[writer["role"]]["job"],source_model=source["model"],
            source_step=writer["step"],source_seq=writer["seq"],source_ms=writer["ms"],reader=reader,
            reader_job=authors[reader]["job"],reader_model=proof["recipient_model"],read_step=rs,
            read_decision_input_seq=request["seq"],read_decision_input_ms=request["ms"],read_response_seq=fetch_reply["seq"],
            read_response_ms=fetch_reply["ms"],read_seq=inspected["seq"],read_ms=inspected["ms"],
            input_step=nxt["step"],input_seq=nxt["seq"],input_ms=nxt["ms"],response_seq=reply["seq"],response_ms=reply["ms"],
            action_seq=end["seq"],action_ms=end["ms"],action_name=end.get("name"),action_disposition=status,
            action_accepted=end["result"]["ok"] if end["kind"]=="action" else None,
            action_reason=end.get("result",{}).get("reason"),card_version=card["version"],card_status=card["status"],card_reference=card["reference"],
            registry_at_write=write_reg,registry_at_read=read_reg,registry_at_input=input_reg,
            registry_after_action=end.get("state",{}).get("registry"),other_scored_same_value_sources=leftover,
            card_publication_id=source_id,selected_attempt=at.name,events_relative_path=str((at/"events.jsonl").relative_to(base)),
            events_sha256=sha,model_messages_sha256=digest(canonical(nxt["messages"]).encode()),
            action_arguments=end.get("args"),action_receipt=end.get("result")))
    return result


def build(analysis,archive,output):
    summary=obj(analysis/"summary.json"); manifest=obj(archive/"manifest.json")
    cases=manifest["cases"]
    if archive.resolve()==HISTORICAL.resolve():
        cases=[c for c in cases if c["size"]==32 and c["family"]=="private" and c["regime"]=="full"]
        check(len(cases)==24,"Historical design")
    else:check(len(cases)==360,"Formal design")
    check(summary["episodes"]==len(cases) and summary["manifest_sha256"]==digest((archive/"manifest.json").read_bytes()),"Incomplete or foreign cooperative audit")
    selected={c["id"] for c in cases}
    source,linked,vis,dec=gather_tables(analysis)
    by_case=defaultdict(dict)
    for (cid,pub),r in source.items():
        check(cid in selected,"Cross-sample card publication");by_case[cid][pub]=r
    tally=Counter();candidates=[]
    for cid,src in sorted(by_case.items()):candidates.extend(case_chain(archive,cid,src,linked,vis,dec,tally))
    candidates.sort(key=lambda r:(r["case_id"],r["source_seq"],r["read_seq"],r["input_seq"],r["reader"]))
    total_excluded=sum(v for k,v in tally.items() if k.startswith("excluded_"))
    check(tally["peer_active_reads_of_wrong_at_write_version"]==len(candidates)+total_excluded,"Incomplete flow accounting")
    output.mkdir(parents=True,exist_ok=True)
    csv_file=output/"candidates.tmp"
    with csv_file.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader()
        for p in candidates:
            writer.writerow({k:canonical(v) if isinstance(v,(list,dict)) else v for k,v in p.items()})
    csv_file.replace(output/"candidates.csv")
    status=dict(scope=summary["scope"],episodes=len(selected),source_wrong_changed_card_versions=len(source),source_cases=len(by_case),
        candidate_count=len(candidates),candidate_case_count=len({p["case_id"] for p in candidates}),flow=dict(tally),
        selection_order=["case_id","source_seq","read_seq","input_seq","reader"],selected=candidates[0] if candidates else None,
        clock="seq is one-based global event order within the episode; ms is monotonic elapsed milliseconds since that episode started. The read tool receipt and its first presence in a later personal input are separate events.",
        unit="One changed status-card version and distinct peer reader at that reader's very first observed auto-history inclusion of the authenticated inspect_work(card) receipt for that version. Unknown status, wrong only because of later staleness, prior presentations, and invalid subsequent calls do not qualify.",
        subsequent_action="An accepted tool or native finish, a well-formed call dispatched to a tool but rejected, or an explicit superseded event. For superseded, action_name and receipt are null, and action_seq/ms locate the terminal marker.",
        limitation="Unique source of the version identifies the record read. Other signals may also have reached the reader. The subsequent choice is observed rather than a causal effect of the card.",
        manifest_sha256=summary["manifest_sha256"],analysis_summary_sha256=digest((analysis/"summary.json").read_bytes()))
    temp=output/"summary.tmp";temp.write_text(json.dumps(status,ensure_ascii=False,indent=2)+"\n");temp.replace(output/"summary.json")
    return status


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--historical",action="store_true")
    p.add_argument("--analysis",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    base=HISTORICAL if a.historical else NATIVE
    src=a.analysis or NATIVE/("historical_qwen_24" if a.historical else "analysis_native")
    dest=a.output or NATIVE/("historical_card_case" if a.historical else "card_case")
    s=build(src,base,dest);print(f"{s['candidate_count']} verified candidate(s) in {s['candidate_case_count']} case(s); {dest}")
