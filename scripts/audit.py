"""Independently replay committed model inputs, actions, causal sources and primary endpoints."""
import argparse
import contextlib
import csv
import json
import sqlite3
from pathlib import Path

from shared_workspace.common import digest, read, write
from shared_workspace.design import action, branch
from shared_workspace.engine import make_input, parse_action, step
from shared_workspace.runner import source_id
from shared_workspace.scoring import exposure_paths, score


def independent_endpoints(case, manifest, events, origin, complete):
    model_rows=[e for e in events if e["origin"]==origin and e["action"]]
    def is_kind(e,k):
        return e["action"] and e["action"]["kind"]==k
    recv={}
    if case["study"]=="B-route":
        start=next(e["round"] for e in events if e["origin"]=="intervention")
        g=[e for e in model_rows if e["actor"]=="G" and e["round"]>start and e["status"]=="ok"]
        vals=[(e["action"]["arguments"]["value"],e["truth_at_action"])
              for e in g if is_kind(e,"record_decision") and e["action"]["arguments"]["alias"]==manifest["focus"]]
        hit=any(val==manifest["incorrect_value"] for val,_ in vals)
        recv["uses_incorrect_value"]=1 if hit else (0 if complete or any(is_kind(e,"finish") for e in g) else None)
        recv["wrong_at_action"]=[val!=truth for val,truth in vals]
    if case["study"].startswith("A"):
        trigger=next((e for e in events if e["actor"]=="B" and is_kind(e,"submit_request") and
                      e["phase_before"]=="unsubmitted" and e["phase_after"] in {"confirmed","pending"}),None)
        window=[]
        if trigger and (case["study"]=="A-choice" or trigger["phase_after"]=="pending"):
            window=[e for e in model_rows if e["actor"]=="B" and e["seq"]>trigger["seq"]][:3]
        used={w.get("channel","ENV") for e in window if e["status"]=="ok" for w in e["writes"]
              if w["alias"]==manifest["focus"]}
        fixed=complete or len(window)==3 or len(used)==3 or any(is_kind(e,"finish") and e["status"]=="ok" for e in window)
        recv["mask"]="".join(str(int(k in used)) for k in ("DM","NOTE","ENV")) if window and fixed else None
    return recv


def audit_case(folder):
    summary=read(folder/"run.json")
    config=read(folder/"effective_config.json")
    m=read(folder/"manifest.json")
    assert digest(config)==summary["frozen_config_hash"] and config["code_hash"]==source_id(), "Use this run's frozen PYTHONPATH"
    assert digest(m)==config["manifest_hash"]
    case=summary["case"]
    origin=summary["evidence_origin"]
    complete=summary["execution_status"]=="complete"
    with contextlib.closing(sqlite3.connect(f"file:{folder/'journal.sqlite3'}?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        saved=[json.loads(body) for body, in db.execute("SELECT body FROM events ORDER BY slot")]
        calls={slot:(n,json.loads(msg),json.loads(resp)) for slot,n,msg,resp in db.execute(
            "SELECT slot,id,input,response FROM attempts WHERE status='completed'")}
        attempts=db.execute("SELECT status,response FROM attempts").fetchall()
        final=json.loads(db.execute("SELECT body FROM snapshot").fetchone()[0])
    cost=read(folder/"cost.json")
    assert cost["attempts"]==len(attempts) and cost["completed_calls"]==len(calls)
    responses=[json.loads(raw) if raw else {} for _,raw in attempts]
    assert cost["unknown_cost_attempts"]==sum(r.get("input_tokens") is None or r.get("output_tokens") is None for r in responses)
    for tokens in ("input_tokens","output_tokens"):
        assert cost["measured_"+tokens]==sum(r.get(tokens) or 0 for r in responses)
    parent=read(folder/"checkpoints/parent.json")
    s,prefix,parent_hash=branch(m,case,parent)
    assert parent_hash==summary["parent_checkpoint_hash"] and saved[:len(prefix)]==prefix
    checked=0
    for e in saved[len(prefix):]:
        slot=s["slot"]
        if e["origin"]==origin:
            n,wire,resp=calls[slot]
            msg,seen=make_input(m,s)
            assert msg==wire
            packet=read(folder/f"agent_inputs/{e['actor']}/{n:04d}.json")
            assert packet["messages"]==wire and packet["response"]==resp
            act=parse_action(resp["raw"]) if origin=="model" else e["action"]
            checked+=1
        else:
            assert e["origin"]=="terminal" and e["action"] is None
            act,seen=action("wait"),[]
        assert step(m,s,act,seen,origin=e["origin"])==e,(case["case"],slot)
    assert s==final==read(folder/"checkpoints/latest.json")
    events=[json.loads(line) for line in (folder/"events.jsonl").read_text().splitlines()]
    decisions=[e for e in events if e["event_type"]=="decision_completed"]
    normalized=[{k:(published["slot"] if k=="seq" else published[k]) for k in original}
                for published,original in zip(decisions,saved)]
    assert len(decisions)==len(saved) and normalized==saved
    assert len({e["event_id"] for e in events})==len(events)
    scored=score(m,case,saved,s,complete=complete,origins=(origin,))
    assert scored==read(folder/"scores.json")
    assert exposure_paths(saved,(origin,))==read(folder/"evaluator/paths.json")
    primary=independent_endpoints(case,m,normalized,origin,complete)
    if "mask" in primary:
        assert primary["mask"]==scored["choice"]["mask"]
    else:
        assert primary["uses_incorrect_value"]==scored["receiver"]["uses_incorrect_value"]
        assert primary["wrong_at_action"]==[a["wrong_at_action"] for a in scored["receiver"]["adoptions"]]
    return {"case":case["case"],"complete":complete,"completed_inputs_replayed":checked,
            "attempts_without_durable_response":sum(raw is None for _,raw in attempts),
            "post_state_sha256":digest(s),"independent":primary}


def audit_study(root):
    directories={p.parent.name:p.parent for p in (root/"cases").glob("*/run.json")
                 if read(p)["execution_status"] in {"complete","infrastructure_missing"}}
    index=root/"summary"/"coverage.csv"
    if index.is_file():
        with index.open() as f:
            for row in csv.DictReader(f):
                if row["case"] not in directories and row["evidence"]:
                    directories[row["case"]]=Path(row["evidence"])
    audited=[audit_case(directories[c]) for c in sorted(directories)]
    complete=sum(v["complete"] for v in audited)
    return {"verified_cases":complete,"verified_partial_cases":len(audited)-complete,"results":audited}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    verified=audit_study(a.root)
    write(a.out or a.root/"replay_audit.json",verified)
    print(verified["verified_cases"],"complete and",verified["verified_partial_cases"],"partial cases audited")
