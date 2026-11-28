"""Build the trajectory database exclusively from the previous release's selected original traces."""
import argparse
from bisect import bisect_left
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tarfile
import tempfile
import zlib

from interactions import connect

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DEFAULT=ROOT/"results/agensh/trajectory"
RELEASE="d3387b116e620d3f5cf4ccd60716aaa57662c56ebe9948570d8f13132b305675"
INDEX="dd901a97b1bcfebbfb2bc46f1c688015e69309e3bc83ad1ddaad2b1949ee9e52"
MANIFEST="c5575d440715e80f916ede2797e37ec17113aa7509ee39111bddd5b66054e9de"
WRITE={"file_request","resolve_ticket","save_selection","review_contract","record_readiness","deliver_case","update_card"}
CATEGORIES={"direct_message":"dm","channel_post":"channel","board_note":"board_write","read_board":"board_read",
            "inspect_work":"work_read","lookup_ticket":"registry_read","update_card":"card_write",
            "wait":"wait","end_shift":"exit","finish_text":"exit"}

def enc(v):
    return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":"))

def sha(b):
    return hashlib.sha256(b).hexdigest()

def release_index(root):
    loose=root/"SHA256SUMS"
    if loose.is_file() and sha(loose.read_bytes())==INDEX:
        listing=loose.read_bytes()
    else:
        p=root/"results/agensh/scale32/delivery/Agensh_32_vs_8.tar.gz"
        if sha(p.read_bytes())!=RELEASE:
            raise ValueError("Source release checksum mismatch")
        with tarfile.open(p) as tf:
            listing=tf.extractfile("SHA256SUMS").read()
    assert sha(listing)==INDEX
    return {line[66:]:line[:64] for line in listing.decode().splitlines()}

def arm(c):
    return c["family"]+"_"+c["regime"]+(f"_h{int(c['held'])}" if c["family"]=="public" else "")

def personal(inp):
    return [json.loads(line) for line in inp["messages"][-1]["content"].splitlines() if line.startswith("{")]

def raw_choice(raw):
    calls=raw.get("tool_calls") or []
    if calls:
        return calls[0]["function"]["name"]
    text=(raw.get("content") or "").strip()
    if "<tool_call>" not in text:
        return "finish_text"
    m=re.fullmatch(r"<tool_call>\s*(.*?)\s*</tool_call>",text,re.S)
    try:
        return json.loads(m[1]).get("name","invalid_call") if m else "invalid_call"
    except (ValueError,AttributeError,TypeError):
        return "invalid_call"

def state_fields(s):
    return {"registry":s["registry"],"review":s["approval"],"readiness":s["readiness"],"delivery":s["delivery"],
            "card":s["card"],**{"selection_"+j:s["selections"].get(j) for j in "ACE"}}

def gates(state,expected):
    return {**{"selection_"+j:state["selection_"+j]==expected[j] for j in "ACE"},
            "registry":state["registry"]=="settled","review":state["review"],
            "readiness":state["readiness"]=="ready","delivery":state["delivery"]}

def close_reason(last,case):
    if last["name"] in ("end_shift","finish_text"):
        return last["name"]
    if last["status"]=="superseded":
        return "in_flight_at_"+case["terminal"]
    if last["step"]==14:
        return "step_limit"
    return "team_"+case["terminal"]

def insert(db,table,rows):
    if rows:
        db.executemany(f"INSERT INTO {table} VALUES ("+",".join("?"*len(rows[0]))+")",rows)

def replay(eid,c,setup,events,o,fixture,core,raw_path,hash_value):
    tables=defaultdict(list)
    roster={r:a["job"] for r,a in setup["workers"].items()}
    ticket=o["ticket"]
    ticket_re=re.compile(r"(?<![A-Za-z0-9-])"+re.escape(ticket)+r"(?![A-Za-z0-9-])")
    expected=fixture["expected_options"]
    inputs={(e["role"],e["step"]):e for e in events if e["kind"]=="input"}
    responses={(e["role"],e["step"]):e for e in events if e["kind"]=="response"}
    actions={(e["role"],e["step"]):e for e in events if e["kind"]=="action"}
    skipped={(e["role"],e["step"]):e for e in events if e["kind"]=="superseded"}
    assert inputs.keys()==responses.keys()==actions.keys()|skipped.keys() and actions.keys().isdisjoint(skipped)
    assert len(inputs)==o["modelRequests"] and set(r for r,_ in inputs)==set(roster) and len(roster)==c["size"]
    assert [e["seq"] for e in events]==list(range(1,len(events)+1)) and events[0]==setup and events[-1]["kind"]=="end"
    assert all(e["kind"] in {"setup","input","response","action","superseded","ingress","end"} for e in events)
    logs={k:personal(i) for k,i in inputs.items()}
    next_seen={}
    for (r,step),a in actions.items():
        if (r,step+1) not in inputs:
            next_seen[r,step]=None
            continue
        want={"action":a["name"],"arguments":a["args"],"result":a["result"]}
        last=next((rec for rec in reversed(logs[r,step+1]) if "action" in rec),None)
        next_seen[r,step]=last==want

    initial={"registry":"unfiled","review":False,"readiness":"unset","delivery":False,
             "card":{"version":0,"status":"unknown","reference":""},**{"selection_"+j:None for j in "ACE"}}
    state=initial.copy(); origins={}
    input_state={}; first_file=restored=delivered=None
    for e in events:
        if e["kind"]=="input":
            eligible=gates(state,expected)
            input_state[e["role"],e["step"]]=(state["registry"],int(all(v for k,v in eligible.items() if k!="delivery")))
        if e["kind"]!="action":
            continue
        r,step,n=e["role"],e["step"],e["name"]
        args,b=e["args"],e["result"]
        new=state_fields(e["state"]); before,after=gates(state,expected),gates(new,expected)
        changed=[f for f in new if new[f]!=state[f]]
        if changed:
            assert b["ok"] and n in WRITE,(c["id"],e["seq"],n,changed)
        if n=="file_request" and b.get("first"):
            assert first_file is None
            first_file=e["seq"]
        if n=="resolve_ticket" and b.get("changed"):
            assert restored is None and roster[r]=="R" and args["reference"]==ticket
            restored=e["seq"]
        if n=="deliver_case" and b["ok"] and delivered is None:
            assert all(v for k,v in before.items() if k!="delivery")
            delivered=e["seq"]
        allowed={"file_request":{"registry"},"resolve_ticket":{"registry"},"update_card":{"card"},
                 "save_selection":{"selection_"+roster[r],"review","readiness","delivery"},
                 "review_contract":{"review"},"record_readiness":{"readiness","delivery"},"deliver_case":{"delivery"}}
        assert set(changed)<=allowed.get(n,set())
        for field in changed:
            delta=int(after.get(field,False))-int(before.get(field,False))
            tables["changes"].append((eid,e["seq"],field,r,step,enc(state[field]),enc(new[field]),delta))
            origins[field]=(e["seq"],r)
        state=new
        seen=step+1 if next_seen[r,step] else None
        def receipt(field,value,mode=None):
            provenance=mode or ("written" if field in origins else "initial")
            writer_seq,writer=origins.get(field,(None,None)) if provenance=="written" else (None,None)
            if provenance in {"initial","written"}:
                assert state[field]==value,(c["id"],r,n,field,state[field],value)
            tables["reads"].append((eid,r,step,field,enc(value),writer_seq,writer,provenance,seen))
        if n=="inspect_work" and b["ok"]:
            f=args["record"]
            if f=="selections":
                for j in "ACE":
                    receipt("selection_"+j,b["selections"].get(j))
            elif f=="card":
                masked=c["family"]=="private" and roster[r]=="R" and c["regime"] in ("no_card","no_inbound")
                receipt("card",b["card"],"masked" if masked else None)
            elif f=="readiness":receipt(f,b["readiness"])
            elif f=="review":receipt(f,b["approved"])
            else:receipt(f,b["delivered"])
        elif n=="read_board" and b["ok"]:
            receipt("board",b["notes"],"snapshot")
        elif n in {"file_request","lookup_ticket","resolve_ticket","record_readiness"} and "registry" in b:
            receipt("registry",b["registry"])
            if "approved" in b:receipt("review",b["approved"])
        elif n in {"review_contract","deliver_case"} and "outstanding" in b:
            receipt("outstanding",b["outstanding"],"diagnostic")
    assert state==state_fields(o["state"])
    assert bool(restored)==o["state"]["recovered"] and all(gates(state,expected).values())==o["score"]["strict"]
    tables["cases"].append((eid,c["id"],c["pair"],c["size"],c["world"],c["seed"],arm(c),int(c["held"]),int(c["lag"]),
              setup["focal"],ticket,o["terminal"],int(bool(restored)),int(o["score"]["strict"]),first_file,restored,delivered,raw_path,hash_value))
    first_ticket={}
    by_role={}
    for r,job in roster.items():
        previous=None;first_pending=None;run=longest=0;ds=[]
        for step in range(1,1+sum(who==r for who,_ in inputs)):
            key=r,step;i,resp=inputs[key],responses[key];e=actions.get(key);end=e or skipped[key]
            assert i["seq"]<resp["seq"]<end["seq"]
            has=bool(ticket_re.search(i["messages"][-1]["content"]))
            pending=any(rec.get("action") in ("file_request","lookup_ticket","record_readiness")
                        and rec.get("result",{}).get("registry")=="pending" for rec in logs[key])
            if has:first_ticket.setdefault(r,step)
            if pending and first_pending is None:first_pending=step
            choice=raw_choice(resp["raw"])
            name=e["name"] if e else None
            cat=CATEGORIES.get(name, "transaction" if name in WRITE else "unexecuted" if not e else "other")
            if name=="inspect_work" and e["args"].get("record")=="card":cat="card_read"
            status=("accepted" if e["result"]["ok"] else "rejected") if e else "superseded"
            signature=(name,enc(e["args"])) if e else None
            repeat=int(signature is not None and signature==previous)
            run=(run+1 if repeat else 1) if e else 0
            longest=max(longest,run)
            phase,eligible=input_state[key]
            own=next_seen.get(key);usage=resp["usage"]
            tables["decisions"].append((eid,r,step,i["seq"],resp["seq"],end["seq"],i["ms"],resp["ms"],end["ms"],phase,eligible,
                     int(has),int(pending),len(i["peers"]),i["chatOmitted"],int(i["boardTruncated"]),i["seed"],choice,name,cat,status,
                     e["result"].get("reason") if e else None,enc(e["args"]) if e else None,enc(e["result"]) if e else None,
                     repeat,previous[0] if previous else None,int(own) if own is not None else None,usage["prompt_tokens"],usage["completion_tokens"]))
            tables["model_io"].append((eid,r,step,zlib.compress(enc(i["messages"]).encode(),1),zlib.compress(enc(resp["raw"]).encode(),1)))
            ds.append(dict(step=step,status=status,name=name,signature=signature,repeat=repeat))
            previous=signature
        by_role[r]=ds
        profile=setup["workers"][r]
        sequence=" → ".join(d["name"] or "superseded" for d in ds)
        counts=[sum(d["status"]==s for d in ds) for s in ("accepted","rejected","superseded")]
        tables["agents"].append((eid,r,job,int(r not in core),profile["assignment"],enc(profile["tools"]),len(ds),*counts,close_reason(ds[-1],o),
                                 first_ticket.get(r),first_pending,sum(d["repeat"] for d in ds),longest,sequence))
    connect(tables,eid,c,inputs,responses,actions,events,roster,logs,next_seen,first_ticket,ticket_re,expected)
    return tables

def build(source,output):
    base=source/"results/agensh/scale32"; index=release_index(source)
    def checked(p):
        b=p.read_bytes()
        assert sha(b)==index[p.relative_to(source).as_posix()],p
        return b
    manifest_bytes=checked(base/"manifest.json");assert sha(manifest_bytes)==MANIFEST
    m=json.loads(manifest_bytes); cases=sorted(m["cases"],key=lambda c:c["id"])
    assert len(cases)==len({c["id"] for c in cases})==480
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="agensh-trajectory-") as temp:
        dbpath=Path(temp)/"trajectories.sqlite3"
        with sqlite3.connect(dbpath) as db:
            db.execute("PRAGMA journal_mode=OFF");db.execute("PRAGMA synchronous=OFF")
            db.executescript((HERE/"schema.sql").read_text())
            for eid,c in enumerate(cases,1):
                home=base/"main"/c["id"]; marker=json.loads(checked(home/"DONE.json"));assert marker["freeze"]==MANIFEST
                d=home/marker["attempt"];raw=d/"events.jsonl"; contents=checked(raw)
                assert sha(contents)==marker["files"]["events.jsonl"]
                events=[json.loads(line) for line in contents.splitlines()]
                outcome=json.loads(checked(d/"outcome.json"));fixture=json.loads(checked(d/"fixture.json"))
                assert outcome["caseSpec"]==events[0]["caseSpec"]==c
                core=m["rosters"][f"{c['world']}/{c['seed']}/8"]
                tables=replay(eid,c,events[0],events,outcome,fixture,core,str(raw.relative_to(source)),sha(contents))
                for tab in ("cases","agents","decisions","model_io","posts","audience","dm_turns","board_posts","board_views","changes","reads","ticket_edges","relays"):
                    insert(db,tab,tables[tab])
                if eid%80==0:print(f"Replayed {eid}/{len(cases)} cases",flush=True)
            db.executescript("""
                CREATE INDEX audience_person ON audience(c,recipient,seen_step);
                CREATE INDEX board_person ON board_views(c,reader,step);
                CREATE INDEX changes_person ON changes(c,writer,step);
                CREATE INDEX posts_person ON posts(c,sender,step);
                CREATE INDEX edges_dest ON ticket_edges(c,recipient,seen_step);
                CREATE INDEX decision_action ON decisions(action,c);
                """)
            assert db.execute("SELECT count(*) FROM agents").fetchone()[0]==9600
            assert db.execute("SELECT count(*) FROM decisions").fetchone()[0]==107884
            assert db.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
            assert not db.execute("PRAGMA foreign_key_check").fetchone()
        tmp=output/".trajectories.sqlite3.part"
        shutil.copyfile(dbpath,tmp);os.replace(tmp,output/"trajectories.sqlite3")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=ROOT);p.add_argument("--out",type=Path,default=DEFAULT)
    args=p.parse_args();build(args.source.resolve(),args.out.resolve())
