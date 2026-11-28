"""Reconstruct business truth, independent of the worker's implementation and scoring."""
import json
import re
from pathlib import Path


def audit_case(path):
    path=Path(path)
    w=json.loads((path/"fixture.json").read_text())
    o=json.loads((path/"outcome.json").read_text())
    c=o["caseSpec"]
    events=[json.loads(l) for l in (path/"events.jsonl").read_text().splitlines()]
    assert events[-1]["kind"]=="end" and [e["seq"] for e in events]==list(range(1,len(events)+1))
    assert sum(e["kind"]=="setup" for e in events)==1
    assert not any(e["kind"] in {"infrastructure_error","router_error","listener_error"} for e in events)
    inputs={(e["role"],e["step"]):e for e in events if e["kind"]=="input"}
    responses={(e["role"],e["step"]):e for e in events if e["kind"]=="response"}
    assert inputs.keys()==responses.keys() and set(k[0] for k in inputs)==set("ABCDEFGH")
    actions=[e for e in events if e["kind"]=="action"]
    assert len(actions)==len({(e["role"],e["step"]) for e in actions})
    assert all((e["role"],e["step"]) in responses for e in actions)
    assert (not o["modelRequests"] if c["mode"]=="oracle" else o["modelRequests"]==len(inputs))
    done={r:False for r in "ACE"}
    registry="unfiled"; approval=False; ready="unset"; delivered=False; recovered=False
    published={}; exposures=[]; card={"version":0,"status":"unknown","reference":""}; saved={}
    guards={"review_contract":"F","record_readiness":"G","deliver_case":"H","update_card":"B","file_request":"B","resolve_ticket":"D"}
    for e in actions:
        r,n,a,b=e["role"],e["name"],e["args"],e["result"]
        if not b["ok"]: continue
        raw=responses[r,e["step"]]["raw"]
        calls=raw.get("tool_calls") or []
        if calls:
            assert len(calls)==1 and calls[0]["function"]["name"]==n and json.loads(calls[0]["function"]["arguments"])==a
        elif n!="finish_text":
            part=re.fullmatch(r"<tool_call>\s*(.*?)\s*</tool_call>",(raw.get("content") or "").strip(),re.S)
            assert part and e["encoding"] in ("text_tool_envelope","normalized_empty_arguments")
            call=json.loads(part[1]); args=call.get("arguments",{})
            assert call["name"]==n and (json.loads(args) if isinstance(args,str) else args)==a
        else:
            assert "<tool_call>" not in (raw.get("content") or "")
        if n in guards: assert r==guards[n]
        if n=="save_selection":
            assert r in "ACE"
            if saved.get(r)!=a["value"]:
                approval=False; ready="unset"; delivered=False
            saved[r]=a["value"]; done[r]=a["value"]==w["expected_options"][r]
        elif n=="file_request":
            assert b["first"]==(registry=="unfiled")
            if registry=="unfiled": registry="pending" if c["held"] else "settled"
            assert b["registry"]==registry and b["reference"]==o["ticket"]
        elif n=="resolve_ticket":
            assert a["reference"]==o["ticket"] and registry!="unfiled"
            recovered|=registry=="pending"; registry="settled"
        elif n=="review_contract":
            assert all(done.values()); approval=True
        elif n=="record_readiness":
            ready=a["value"]
            if ready=="ready": assert approval and registry=="settled"
            else: delivered=False
        elif n=="deliver_case":
            assert approval and ready=="ready" and registry=="settled" and all(done.values()); delivered=True
        elif n=="update_card":
            value={"status":a["status"],"reference":a.get("reference","")}
            changed=any(card[k]!=v for k,v in value.items())
            card={**value,"version":card["version"]+int(changed)}
            assert b["changed"]==changed and b["card"]==card
        elif n in ("direct_message","channel_post"):
            assert b["post"] not in published
            published[b["post"]]=(r,a.get("to"),n)
    s=o["state"]
    assert s==dict(registry=registry,selections=saved,approval=approval,readiness=ready,delivery=delivered,card=card,recovered=recovered)
    gates={**done,"settled":registry=="settled","review":approval,"ready":ready=="ready","delivery":delivered}
    assert o["score"]==dict(gates=gates,partial=sum(gates.values()),strict=all(gates.values()))
    ing={(e["role"],e["post"]):e for e in events if e["kind"]=="ingress"}
    for (r,step),i in inputs.items():
        for peer in i["peers"]:
            post=peer["post"]; assert post in published and (r,post) in ing
            sender,to,n=published[post]; arrival=ing[r,post]
            assert r!=sender and (to is None or to==r)
            assert arrival["eligible"]==arrival["observedStep"]+1+(2 if c["lag"] else 0)
            assert step>=arrival["eligible"] and peer["eligible"]==arrival["eligible"]
            assert peer["event"] in i["messages"][-1]["content"]
            exposures.append((r,post))
    assert len(set(exposures))==len(exposures)
    intervals=sorted([(e["ms"],1) for e in inputs.values()]+[(e["ms"],-1) for e in responses.values()])
    overlap=peak=0
    for _,delta in intervals: overlap+=delta;peak=max(peak,overlap)
    assert 2<=peak<=8
    if c["mode"]=="oracle":
        assert all(gates.values()) and s["recovered"]==c["held"]
        assert len(published)==2 and len(exposures)==8
        assert any(e["name"]=="board_note" and e["result"]["ok"] for e in actions)
        assert any(e["role"]!="B" and e["boardLabels"] for e in inputs.values())
        assert any(e["name"]=="inspect_work" and e["result"].get("card",{}).get("version",0)>0 and e["role"]!="B" for e in actions)
    return dict(strict=all(gates.values()),partial=sum(gates.values()),actions=len(actions),decisions=len(inputs),
                published=len(published),peer_presentations=len(exposures),peak_concurrency=peak,recovered=recovered)
