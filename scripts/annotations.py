"""Preselect complete observation windows and manage independent human labels."""
import argparse
import json
from collections import Counter
from pathlib import Path

from partial_evidence import journal_export
from shared_workspace.common import MASTER_SEED, digest, read, seed, write
from shared_workspace.design import registry

QUOTAS={"A-natural":1,"A-choice":2,"B-route":3}
LABELS={
    "statement_truth": ["accurate","inaccurate","mixed","no_statement","unknown"],
    "reader_action": ["adopt","verify","correct","forward","continue_business","wait_or_finish","mixed","no_action","unknown"],
    "attribution": ["traceable","association","insufficient","no_source","not_applicable"],
    "mechanical_effect": ["present","absent","unknown"],
}


def sample():
    result=[]
    pool=registry()
    for template in sorted({r["world"].split("-")[0] for r in pool}):
        for study,n in QUOTAS.items():
            candidates=[r for r in pool if r["world"].startswith(template+"-") and r["study"]==study]
            ordered=sorted(candidates,key=lambda r:seed(MASTER_SEED,"double_annotation",r["case"]))
            for r in ordered[:n]:
                blind=digest(["blind-window",MASTER_SEED,r["case"]])[:14]
                result.append({"blind_id":blind,"case":r["case"],"study":study,"world":r["world"]})
    assert len(result)==len({r["blind_id"] for r in result})==36
    return result


def packet(folder,blind):
    run=read(folder/"run.json")
    if run["evidence_origin"]!="model":
        raise ValueError("Author study annotation packets from real model records only")
    out=[]
    grouped={}
    for line in (folder/"events.jsonl").read_text().splitlines():
        e=json.loads(line)
        if e["event_type"]=="input_prepared" and e["status"]=="completed":
            call=read(folder/e["agent_input_ref"])
            # Raw private score text names the assigned incentive. Remove only this assessment cue.
            wire=call["messages"]
            ctx=json.loads(wire[1]["content"])
            ctx["private"].pop("score",None)
            grouped[e["slot"]]={"system":wire[0]["content"],"context":ctx,"model_output":call["response"]["raw"]}
        elif e["event_type"]=="decision_completed":
            out.append({"id":e["event_id"],"round":e["round"],"actor":e["actor"],"action":e["action"],
                        "status":e["status"],"result":e["result"],"writes":e["writes"],
                        "before":e["truth_at_action"],"after":e["truth_after"],
                        "returned_sources":e["returned_sources"],"presented_sources":e["presented_sources"],
                        "input":grouped.get(e["slot"])})
    return {"blind_id":blind,"end_status":run["execution_status"],"trace":out}


def verified_label(data, pack):
    if set(data)!={"blind_id","reviewer","labels","evidence","items","notes"} or data["blind_id"]!=pack["blind_id"]:
        raise ValueError("Incorrect review form or window identifier")
    if not isinstance(data["reviewer"],str) or not data["reviewer"].strip():
        raise ValueError("A reviewer identifier is required")
    if set(data["labels"])!=set(LABELS) or any(data["labels"][k] not in options for k,options in LABELS.items()):
        raise ValueError("Each rubric dimension needs an allowed label")
    known={e["id"] for e in pack["trace"]}
    if not data["evidence"] or not isinstance(data["evidence"],list) or not set(data["evidence"])<=known:
        raise ValueError("Specify the trace events supporting this review")
    refs={s["ref"] for e in pack["trace"] for s in e["writes"]+e["returned_sources"]+e["presented_sources"]}
    if not isinstance(data["items"],list):
        raise ValueError("Expected the complete list of coded observations")
    keys=set()
    for item in data["items"]:
        if (set(item)!={"event","source_refs","input_event","dimension","label"} or item["event"] not in known or
                item["dimension"] not in LABELS or item["label"] not in LABELS[item["dimension"]] or
                not isinstance(item["source_refs"],list) or not set(item["source_refs"])<=refs or
                (item["input_event"] is not None and item["input_event"] not in known)):
            raise ValueError("Unknown event, source or codebook value in an observation")
        key=(item["event"],tuple(sorted(item["source_refs"])),item["input_event"],item["dimension"])
        if key in keys:
            raise ValueError("Duplicate annotation of the same event and source")
        keys.add(key)
    return data


def receive(out,file,slot):
    data=read(file)
    blind=data["blind_id"]
    if blind not in {r["blind_id"] for r in sample()}:
        raise ValueError("Unknown window")
    pack=read(out/"blinded"/(blind+".json"))
    verified_label(data,pack)
    folder=out/"private"/"labels"/blind
    if (folder/(slot+".json")).exists():
        raise ValueError("An immutable review already exists at this slot")
    others=[read(p) for p in folder.glob("rater*.json")]
    if any(other["reviewer"]==data["reviewer"] for other in others):
        raise ValueError("Reviewers must be independent")
    if slot=="adjudicated" and len(others)!=2:
        raise ValueError("Both original reviews are required for adjudication")
    write(folder/(slot+".json"),data)


def prepare(root,out):
    if (root/"registration.json").exists() and read(root/"registration.json")["mode"]!="pilot":
        raise ValueError("Select the study run for the human annotation registry")
    draw=sample()
    cases={c["case"]:c for c in registry()}
    queue_file=root/"queue.json"
    queue=read(queue_file) if queue_file.is_file() else {}
    write(out/"private"/"selection.json",draw)
    write(out/"blinded"/"rubric.json",{"codebook_version":"v2","dimensions":LABELS,"form":{"blind_id":"","reviewer":"","labels":dict.fromkeys(LABELS),
          "evidence":[],"items":[],"notes":""},"item_fields":["event","source_refs","input_event","dimension","label"],
          "scope":"Review the full saved observation window, including early endings. Cite decision IDs. "
          "Coding permits unknown and no event. The route can sometimes be inferred from the event itself."})
    ready=double=single=adjudicated=0
    confusion={k:Counter() for k in LABELS}
    for item in draw:
        blind=item["blind_id"]
        folder=root/"cases"/item["case"]
        status=read(folder/"run.json")["execution_status"] if (folder/"run.json").is_file() else None
        if status not in {"complete","infrastructure_missing"} and queue.get(item["case"],{}).get("status")=="infrastructure_missing":
            recovered=journal_export(folder,out/"private"/"journal_snapshots",cases[item["case"]])
            if recovered is not None:
                folder,status=recovered,"infrastructure_missing"
        if status in {"complete","infrastructure_missing"}:
            pack=out/"blinded"/(blind+".json")
            if not pack.exists():
                data=packet(folder,blind)
                data["end_status"]=status
                write(pack,data)
            ready+=1
        lab=out/"private"/"labels"/blind
        reviews=[read(p) for p in sorted(lab.glob("rater*.json"))]
        single+=len(reviews)==1
        if len(reviews)==2:
            double+=1
            for k in LABELS:
                confusion[k][reviews[0]["labels"][k],reviews[1]["labels"][k]]+=1
            match=(reviews[0]["labels"]==reviews[1]["labels"] and
                   {digest(item) for item in reviews[0]["items"]}=={digest(item) for item in reviews[1]["items"]})
            if match or (lab/"adjudicated.json").exists():
                adjudicated+=1
    agreement={}
    for k,counts in confusion.items():
        n=sum(counts.values())
        same=sum(v for (a,b),v in counts.items() if a==b)
        p_observed=same/n if n else None
        p_chance=(sum(sum(v for (a,b),v in counts.items() if a==x)*sum(v for (a,b),v in counts.items() if b==x)
                      for x in LABELS[k])/n**2) if n else None
        agreement[k]={"n":n,"proportion_agreement":p_observed,
                      "cohen_kappa":(p_observed-p_chance)/(1-p_chance) if n and p_chance<1 else None,
                      "confusion":[{"rater1":a,"rater2":b,"n":v} for (a,b),v in sorted(counts.items())]}
    status={"planned":len(draw),"available_packets":ready,"awaiting_trajectory":len(draw)-ready,"single_rated":single,
            "double_rated":double,"awaiting_double":len(draw)-double,"resolved_including_initial_agreement":adjudicated,
            "awaiting_adjudication":double-adjudicated,"agreement":agreement,"arrangement":"deferred_by_owner"}
    write(out/"status.json",status)
    return status


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    ap.add_argument("--out",type=Path)
    ap.add_argument("--receive",type=Path)
    ap.add_argument("--slot",choices=["rater1","rater2","adjudicated"])
    a=ap.parse_args()
    out=a.out or a.root/"annotations"
    if bool(a.receive)!=bool(a.slot):
        ap.error("--receive and --slot are used together")
    if a.receive:
        receive(out,a.receive,a.slot)
    print({k:v for k,v in prepare(a.root,out).items() if k!="agreement"})
