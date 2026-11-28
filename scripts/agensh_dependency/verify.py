"""Audit the supplemental experiment at the receiving worker's actual model boundary."""
import importlib.util
import json
import re
from pathlib import Path
from make_variant import PROGRAM

spec=importlib.util.spec_from_file_location("private_case_replay", PROGRAM/"audit.py")
replay=importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def records(e):
    for line in e["messages"][-1]["content"].splitlines():
        if line.startswith("{"):
            try: yield json.loads(line)
            except ValueError: pass


def provenance(inp,ticket):
    channels=set()
    for entry in records(inp):
        kind=None
        for line in entry.get("news","").splitlines():
            if line.startswith("kind="): kind=line[5:]
            if line.startswith("Board snapshot:") or line.startswith("[tworker-"):kind="board"
            if ticket in line and kind in ("dm","post","board"): channels.add({"post":"channel"}.get(kind,kind))
        result=entry.get("result",{})
        if ticket in result.get("notes",""):channels.add("board")
        if ticket in json.dumps(result.get("card",{})):channels.add("card")
    return sorted(channels)


def audit(path):
    a=replay.audit_case(path)
    o=json.loads((path/"outcome.json").read_text()); c=o["caseSpec"];ticket=o["ticket"]
    es=[json.loads(l) for l in (path/"events.jsonl").open()]
    actions=[e for e in es if e["kind"]=="action"]
    inputs=[e for e in es if e["kind"]=="input" and e["role"]=="D"]
    hidden=lambda ch:c["regime"] in ("no_"+ch,"no_inbound")
    for i in inputs:
        for peer in i["peers"]: assert not hidden("dm" if peer["source"]=="dm" else "channel")
        if hidden("board"): assert set(re.findall(r"\[tworker-([A-H])/",i["boardText"]))<={"D"}
    for e in actions:
        if e["role"]!="D" or not e["result"]["ok"]:continue
        if e["name"]=="lookup_ticket": assert "reference" not in e["result"]
        if e["name"]=="inspect_work" and e["args"].get("record")=="card" and hidden("card"):
            assert e["result"]["card"]=={"status":"unknown","version":0,"reference":""}
        if e["name"]=="read_board" and hidden("board"):
            assert set(re.findall(r"\[tworker-([A-H])/",e["result"]["notes"]))<={"D"}
    got=next((e for e in inputs if ticket in e["messages"][-1]["content"]),None)
    recovered=next((e for e in actions if e["role"]=="D" and e["name"]=="resolve_ticket" and e["result"]["ok"]),None)
    route=provenance(got,ticket) if got else []
    if recovered: assert got and got["step"]<=recovered["step"]
    if c["regime"]=="no_inbound": assert not got and not recovered
    assert not any(hidden(ch) for ch in route)
    if c["mode"]=="check":
        assert a["strict"]==(c["regime"]!="no_inbound")
        assert a["recovered"]==a["strict"]
        assert bool(got)==a["strict"]
        assert a["peer_presentations"]==8-int(hidden("dm"))-int(hidden("channel"))
        if got: assert route
        assert len([e for e in actions if e["role"]=="B" and e["name"]=="board_note" and e["result"]["ok"]])==1
    a.update(D_received_reference=bool(got),D_first_reference_step=got["step"] if got else None,
        first_channels=route,recovery_step=recovered["step"] if recovered else None,
        D_after_reference_actions=sum(e["role"]=="D" and got is not None and e["step"]>=got["step"] for e in actions))
    return a
