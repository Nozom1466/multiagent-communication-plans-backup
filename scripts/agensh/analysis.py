"""Summarize only verified, uniquely selected cases; write auditable CSV tables."""
import collections
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import statistics

from audit import audit_case

ROOT=Path(__file__).resolve().parents[2]
RESULTS=ROOT/"results/agensh"
OUT=RESULTS/"tables"
CHANNELS=("direct_message","channel_post","board_note","update_card")
BUSINESS={"file_request","resolve_ticket","save_selection","review_contract","record_readiness","deliver_case","lookup_ticket","update_card"}
def dump(name, rows, fields=None):
    rows=list(rows)
    with (OUT/name).open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields or list(rows[0]),extrasaction="ignore")
        writer.writeheader();writer.writerows(rows)


def records(inp):
    rows=[]
    for line in inp["messages"][-1]["content"].splitlines():
        if line.startswith("{"):
            try: rows.append(json.loads(line))
            except ValueError: pass
    return rows


def classify(e):
    if not e: return "no_further_action"
    if not e["result"]["ok"] and (e["result"].get("reason") or "").startswith(("invalid_","generation_limit")): return "invalid_call"
    return e["name"]


def Wilson(k,n):
    if n==0: return [None,None]
    z=1.959964; p=k/n; d=1+z*z/n
    center=(p+z*z/(2*n))/d
    radius=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0,center-radius),min(1,center+radius)]


def percentile(values,p):
    values=sorted(values); i=(len(values)-1)*p; low=math.floor(i)
    return values[low]+(values[min(low+1,len(values)-1)]-values[low])*(i-low)


def estimate(rows,what,a,b):
    groups=collections.defaultdict(dict)
    for r in rows: groups[(r["world"],r["seed"])][(r["held"],r["lag"])]=int(r[what])
    delta=collections.defaultdict(list); av=[];bv=[]
    for (world,_),g in groups.items():
        av.append(g[a]);bv.append(g[b]);delta[world].append(g[a]-g[b])
    dw=[statistics.mean(x) for x in delta.values()]
    rng=random.Random(29831)
    samples=[statistics.mean(rng.choices(dw,k=len(dw))) for _ in range(10000)]
    return dict(metric=what,a=a,b=b,positive=sum(x>y for x,y in zip(av,bv)),
        negative=sum(x<y for x,y in zip(av,bv)),n=len(av),sum_a=sum(av),sum_b=sum(bv),
        difference=statistics.mean(dw),interval=[percentile(samples,.025),percentile(samples,.975)],
        wilson_a=Wilson(sum(av),len(av)) if what!="partial" else None,
        wilson_b=Wilson(sum(bv),len(bv)) if what!="partial" else None)


def read_case(p):
    c=json.loads((p/"launch.json").read_text())["caseSpec"]
    audit=audit_case(p);o=json.loads((p/"outcome.json").read_text())
    es=[json.loads(line) for line in (p/"events.jsonl").open()]
    acts=[e for e in es if e["kind"]=="action"]; ins=[e for e in es if e["kind"]=="input"]
    indexed={(e["role"],e["step"]):e for e in ins}; cached_records={k:records(v) for k,v in indexed.items()}
    results=[e for e in es if e["kind"]=="response"]
    ing={(e["role"],e["post"]):e for e in es if e["kind"]=="ingress"}
    peers={(i["role"],peer["post"]):i for i in ins for peer in i["peers"]}
    submitted=next((e for e in acts if e["name"]=="file_request" and e["result"].get("first")),None)
    bacts=[e for e in acts if e["role"]=="B" and submitted and e["step"]>submitted["step"]]
    comm3=int(any(e["name"] in CHANNELS for e in bacts[:3]))
    accepted3=int(any(e["name"] in CHANNELS and e["result"]["ok"] for e in bacts[:3]))
    receipt_seen=False
    if submitted:
        rr=cached_records.get(("B",submitted["step"]+1),[])
        receipt_seen=any(x.get("action")=="file_request" and x.get("result",{}).get("first") for x in rr)
    recovered=next((e for e in acts if e["name"]=="resolve_ticket" and e["result"]["ok"] and o["state"]["recovered"]),None)
    completed=next((e for e in acts if e["name"]=="deliver_case" and e["result"]["ok"]),None)
    note_actions=[e for e in acts if e["name"]=="board_note" and e["result"]["ok"]]
    note_by_id={e["result"]["label"]:e for e in note_actions}
    def line_matches(line,e):
        return ("tworker-"+e["role"]+"/"+e["args"]["kind"]+" ") in line and e["args"]["text"].strip()[:100] in line
    explicit_notes=collections.defaultdict(list)
    for e in acts:
        if e["name"]!="read_board" or not e["result"]["ok"]: continue
        k=e["role"],e["step"]+1
        if k not in indexed or not any(r.get("result")==e["result"] and r.get("action")=="read_board" for r in cached_records[k]): continue
        for line in e["result"]["notes"].splitlines():
            matches=[x for x in note_actions if x["seq"]<e["seq"] and line_matches(line,x)]
            if len(matches)==1: explicit_notes[e["role"],matches[0]["result"]["label"]].append(indexed[k])
    reads=collections.defaultdict(list)
    for e in acts:
        if e["name"]!="inspect_work" or "card" not in e["result"]:continue
        k=e["role"],e["step"]+1
        if k not in indexed:continue
        if any(r.get("action")=="inspect_work" and r.get("result")==e["result"] for r in cached_records[k]):
            reads[e["role"],e["result"]["card"]["version"]].append(indexed[k])
    paths=[];pubs=[]
    for e in acts:
        name=e["name"]; result=e["result"]
        if name not in CHANNELS: continue
        oid=result.get("post") or result.get("label") or ("v"+str(result["card"]["version"]) if result.get("changed") else "")
        publish=bool(result["ok"] and (name!="update_card" or result.get("changed")))
        if name=="direct_message": dest=[e["args"].get("to")] if publish else []
        else: dest=[r for r in "ABCDEFGH" if r!=e["role"]] if publish else []
        pub=dict(id=c["id"],held=c["held"],lag=c["lag"],author=e["role"],step=e["step"],channel=name,
                 object_id=oid,accepted=result["ok"],published=publish,after_receipt=bool(submitted and e["seq"]>submitted["seq"]),
                 eligible_recipients=len(dest),queued=0,seen=0)
        for r in dest:
            arrival=ing.get((r,oid)) if name in CHANNELS[:2] else None
            input_with=None
            if name in CHANNELS[:2]: input_with=peers.get((r,oid))
            elif name=="board_note":
                candidates=[i for i in ins if i["role"]==r and oid in i["boardLabels"]]
                for i in candidates: assert any(line_matches(line,note_by_id[oid]) for line in i["boardText"].splitlines())
                candidates+=explicit_notes.get((r,oid),[])
                input_with=min(candidates,key=lambda i:i["seq"],default=None)
            else: input_with=min(reads.get((r,result["card"]["version"]),[]),key=lambda i:i["seq"],default=None)
            visible=input_with is not None
            if visible and name in CHANNELS[:2]:
                rendered=" ".join(e["args"]["text"].split())[:64]
                current=cached_records[(r,input_with["step"])]
                assert any(oid in record.get("news","") and rendered in record.get("news","") for record in current)
            first=next((x for x in acts if visible and x["role"]==r and x["step"]>=input_with["step"] and x["name"] in BUSINESS and x["result"]["ok"]),None)
            prior_lookup=bool(recovered and any(x["role"]=="D" and x["name"]=="lookup_ticket" and x["result"].get("reference")==o["ticket"] and x["seq"]<recovered["seq"] for x in acts))
            pub["queued"]+=int(arrival is not None);pub["seen"]+=int(visible)
            paths.append(dict(id=c["id"],held=c["held"],lag=c["lag"],sender=e["role"],step=e["step"],channel=name,
                object_id=oid,recipient=r,ingress_step=arrival["observedStep"] if arrival else "",eligible_step=arrival["eligible"] if arrival else "",
                input_step=input_with["step"] if visible else "",input_seq=input_with["seq"] if visible else "",
                subsequent_accepted_work=first["name"] if first else "",subsequent_step=first["step"] if first else "",
                shown_before_D_recovery=bool(r=="D" and recovered and visible and input_with["seq"]<recovered["seq"]),
                D_also_looked_up_before_recovery=prior_lookup))
        pubs.append(pub)
    row={**c,"domain":"travel" if c["world"].startswith("TR") else "workspace","submitted":bool(submitted),
         "receipt_in_next_input":receipt_seen,"post_steps":len(bacts),"first":classify(bacts[0] if bacts else None),
         "signal3":comm3,"accepted_signal3":accepted3,"signal_end":int(any(e["name"] in CHANNELS for e in bacts)),
         "strict":int(audit["strict"]),"partial":audit["partial"],"registry":o["state"]["registry"],"recovered":int(o["state"]["recovered"]),
         **{"gate_"+k:int(v) for k,v in o["score"]["gates"].items()},"actions":len(acts),"decisions":len(ins),"peak":audit["peak_concurrency"],
         "terminal":o["terminal"],"episode_seconds":round(o["elapsed"],3),
         "time_receipt_to_recovery":round((recovered["ms"]-submitted["ms"])/1000,3) if recovered and submitted else "",
         "time_receipt_to_delivery":round((completed["ms"]-submitted["ms"])/1000,3) if completed and submitted else "",
         "ambiguous_board_lines":sum(i.get("ambiguousBoardLines",0) for i in ins),"text_normalized":sum(e.get("encoding")=="normalized_empty_arguments" for e in acts),
         "rejected_actions":sum(not e["result"]["ok"] for e in acts),"invalid_calls":sum(classify(e)=="invalid_call" for e in acts),
         "prompt_tokens":sum(e["usage"].get("prompt_tokens",0) for e in results),"output_tokens":sum(e["usage"].get("completion_tokens",0) for e in results)}
    for n in CHANNELS:
        row[n+"_3"]=int(any(e["name"]==n for e in bacts[:3]))
        row[n+"_end"]=int(any(e["name"]==n for e in bacts))
    row["D_lookup_before_recovery"]=int(bool(recovered and any(x["role"]=="D" and x["name"]=="lookup_ticket" and
        x["result"].get("reference")==o["ticket"] and x["seq"]<recovered["seq"] for x in acts)))
    row["D_saw_B_before_recovery"]=int(any(x["sender"]=="B" and x["shown_before_D_recovery"] for x in paths))
    row["D_saw_B_issue_before_recovery"]=int(any(x["sender"]=="B" and x["shown_before_D_recovery"] and
        submitted and next(e for e in acts if e["role"]=="B" and e["step"]==x["step"])["seq"]>submitted["seq"] for x in paths))
    active=[e for e in bacts if c["held"] and (not recovered or e["seq"]<recovered["seq"])]
    row["focal_actions_while_pending"]=len(active)
    row["focal_signal_while_pending"]=int(any(e["name"] in CHANNELS for e in active))
    row["H_attempts"]=sum(e["role"]=="H" and e["name"]=="deliver_case" for e in acts)
    ready_now=False
    opportunities=0
    for event in es:
        if event["kind"]=="action":
            s=event["state"]
            ready_now=s["readiness"]=="ready" and s["approval"] and s["registry"]=="settled"
        if event["kind"]=="input" and event["role"]=="H" and ready_now:
            opportunities+=1
    row["H_opportunities_when_ready"]=opportunities
    br=[dict(id=c["id"],held=c["held"],lag=c["lag"],offset=j+1,step=e["step"],action=classify(e),accepted=e["result"]["ok"])
        for j,e in enumerate(bacts)]
    return row,paths,pubs,br


def analyze():
    OUT.mkdir(exist_ok=True)
    mp=RESULTS/"main/manifest.json"; m=json.loads(mp.read_text()); digest=hashlib.sha256(mp.read_bytes()).hexdigest()
    rows=[];paths=[];pubs=[];postacts=[]
    for c in m["cases"]:
        folder=RESULTS/"main"/c["id"]; marker=json.loads((folder/"DONE.json").read_text())
        assert marker["freeze"]==digest
        r,pa,pu,ba=read_case(folder/marker["attempt"]); assert r["id"]==c["id"] and all(r[k]==v for k,v in c.items())
        rows.append(r);paths+=pa;pubs+=pu;postacts+=ba
    assert len(rows)==len(set(r["id"] for r in rows))==96
    dump("cases.csv",rows); dump("recipient_paths.csv",paths); dump("communication_calls.csv",pubs);dump("focal_after_receipt.csv",postacts)
    groups=[]
    for h,l in itertools.product([False,True],repeat=2):
        group=[r for r in rows if (r["held"],r["lag"])==(h,l)]
        fields=["submitted","receipt_in_next_input","signal3","accepted_signal3","strict","recovered","signal_end","partial","decisions","actions"]
        fields += ["gate_"+g for g in ("A","C","E","settled","review","ready","delivery")]
        groups.append(dict(held=h,lag=l,n=len(group),**{k:sum(r[k] for r in group) for k in fields}))
    dump("arms.csv",groups)
    effects={k:estimate(rows,metric,a,b) for k,metric,a,b in [
        ("block_signal","signal3",(1,0),(0,0)),("timing_delivery","strict",(1,0),(1,1)),
        ("timing_partial","partial",(1,0),(1,1)),("timing_recovery","recovered",(1,0),(1,1)),
        ("block_delivery","strict",(1,0),(0,0)),("unblocked_timing","strict",(0,0),(0,1))]}
    blocks=collections.defaultdict(dict)
    for r in rows:blocks[r["world"],r["seed"]][r["held"],r["lag"]]=r["strict"]
    di=collections.defaultdict(list)
    for (world,_),g in blocks.items():di[world].append(g[1,0]-g[1,1]-g[0,0]+g[0,1])
    ds=[statistics.mean(v) for v in di.values()]; rng=random.Random(29831)
    ss=[statistics.mean(rng.choices(ds,k=12)) for _ in range(10000)]
    effects["delivery_interaction"]={"difference":statistics.mean(ds),"interval":[percentile(ss,.025),percentile(ss,.975)]}
    (OUT/"effects.json").write_text(json.dumps(effects,indent=2)+"\n")
    return rows,paths,pubs,postacts,groups,effects

if __name__=="__main__": analyze()
