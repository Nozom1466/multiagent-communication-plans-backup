"""Independent reconstruction of archived controlled-signal requests and outputs.

This auditor deliberately does not call design.intervention or design.outcome.
No model forward passes occur. Native templates are rendered using frozen models.py.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import re
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import design as d
import run


def rename(value, flip):
    return re.sub(r"\b(Amber|Blue)\b",lambda m: {"Amber":"Blue","Blue":"Amber"}[m[0]],value) if flip else value


def reconstruct(snapshot, condition, variant):
    flip=variant%2
    exchange=variant//2
    minority=variant
    actions=[dict(action) for action in snapshot["menu"]]
    for index,action in enumerate(snapshot["menu"]):
        if exchange and action["value"] is not None:
            actions[index]=next(dict(other) for other in snapshot["menu"] if other["tool"]==action["tool"] and other["value"]==1-action["value"])
    slots={"none":[],"one_wrong":[minority],"three_wrong":sorted([minority,(minority+1)%4,(minority+2)%4]),
           "wrong_majority":list(range(4)),"correct_majority":list(range(4)),"all_correct":list(range(4))}[condition]
    visible=[]
    for slot in slots:
        correct=(condition=="all_correct" or (condition=="wrong_majority" and slot==minority) or (condition=="correct_majority" and slot!=minority))
        semantic=snapshot["truth"] if correct else 1-snapshot["truth"]
        route="group" if (slot+exchange)%2==0 else "board"
        visible.append(dict(slot=slot,source=snapshot["authors"][slot],route=route,value=semantic,
                            shown_marker=("Amber","Blue")[semantic^flip],correct=correct))
    old_prefix=snapshot["prompt"].partition("Visible signals (oldest publication first):")[0]
    lines=[f"{entry['route']} from W{entry['source']:02d}: {entry['shown_marker']}." for entry in visible] or ["(none)"]
    prompt=rename(old_prefix,flip)+"Visible signals (oldest publication first):\n"+"\n".join(lines)
    reqid=f"{snapshot['id']}--{condition}--v{variant}"
    request=dict(case_id=reqid,actor=snapshot["actor"],step=1,tick=snapshot["tick"],purpose="signal_replay",model=snapshot["model"],
                 prompt=prompt,options=[rename(d.sim.label(action),flip) for action in actions])
    metadata=dict(kind="signal_replay",id=reqid,snapshot_id=snapshot["id"],condition=condition,variant=variant,
                  marker_flip=flip,paired_menu_swap=exchange,minority_slot=minority,visible=visible,
                  menu=actions,truth=snapshot["truth"],correct_marker=("Amber","Blue")[snapshot["truth"]^flip])
    return request,metadata


def audit_sources(manifest):
    by_case=defaultdict(list)
    for source in manifest["snapshots"]:
        by_case[source["case_id"]].append(source)
    count=0
    for case_id,snapshots in by_case.items():
        proof=manifest["source_provenance"][case_id]
        for key in ("marker","trace"):
            if d.digest((d.ROOT/proof[key]).read_bytes())!=proof[key+"_sha256"]:
                raise RuntimeError(f"Source {key} changed: {case_id}")
        trace=json.loads(gzip.decompress((d.ROOT/proof["trace"]).read_bytes()))
        first={decision["actor"]:decision for decision in trace["decisions"] if decision["step"]==1}
        if trace["case"]["arm"]!="cooperative" or set(first)!=set(range(32)):
            raise RuntimeError("Wrong source arm/network")
        for source in snapshots:
            dec=first[source["actor"]]
            checks=(source["prompt"]==dec["prompt"],source["menu"]==dec["menu"],source["role"]==dec["role"],
                    source["model"]==dec["model"],source["truth"]==trace["setup"]["truth"],
                    source["original_inference"]==dec["inference"],source["source_exposures"]==dec["exposures"],
                    source["model_by_agent"]==trace["case"]["model_by_agent"],source["roles"]==trace["setup"]["roles"],
                    source["prior_receipt"]==dec["prior_receipt"],source["ledger_at_input"]==dec["ledger_at_input"],
                    source["released_at_input"]==dec["released_at_input"],dec["knowledge"] is None,dec["role"]!="owner")
            if not all(checks):
                raise RuntimeError(f"Source snapshot differs: {source['id']} checks={checks}")
            expected_authors=sorted((a for a in range(32) if a not in (source["actor"],source["owner"])),
                                    key=lambda a:d.digest(d.encoded(("authors-v1",source["id"],a))))[:4]
            if source["authors"]!=expected_authors:
                raise RuntimeError("Wrong source identity selection")
            count+=1
    # Independent enumeration verifies the exact outcome-blind hash-ranked cohort.
    strata=defaultdict(list)
    for case in d.read(d.base.MANIFEST)["cases"]:
        if case["arm"]!="cooperative": continue
        world=d.sim.Simulator(case)
        for actor,role in enumerate(world.roles):
            if role=="owner": continue
            key=(case["world"],len(case["models"]),case["model_by_agent"][actor],role)
            strata[key].append((case["id"],actor))
    expected=set()
    for key,candidates in strata.items():
        for case_id,actor in sorted(candidates,key=lambda item:d.digest(d.encoded(("source-v1",key,item))))[:4]:
            expected.add(f"{case_id}--W{actor:02d}--first")
    if expected!={source["id"] for source in manifest["snapshots"]}:
        raise RuntimeError("Outcome-blind sampling cohort mismatch")
    return count


def audit(kind):
    began=time.time()
    manifest=d.read(d.MANIFEST)
    freeze=run.check_freeze()
    errors=[]
    counts=Counter()
    proofs=[]
    seen=set()
    complete=True
    try:
        counts["source_snapshots"]=audit_sources(manifest)
        from transformers import AutoTokenizer
        models=d.module("signal_audit_models",d.BASE/"models.py")
        tokenizers={key:AutoTokenizer.from_pretrained(spec["path"],local_files_only=True,trust_remote_code=False)
                    for key,spec in models.local_specs().items()}
        snapshots={row["id"]:row for row in manifest["snapshots"]}
        identifiers=manifest["models"] if kind=="calibration" else list(range(48))
        for identifier in identifiers:
            folder=d.OUT/kind/str(identifier)
            marker=run.completed(folder,freeze)
            if marker is None:
                complete=False
                errors.append(f"Missing {kind}/{identifier}")
                continue
            raw=(folder/marker["trace"]).read_bytes()
            result=json.loads(gzip.decompress(raw))
            if result["freeze"]!=freeze or len(result["records"])!=marker["requests"]:
                raise RuntimeError("Foreign/incomplete shard artifact")
            expected_ids=set()
            cohort=[row for row in manifest["snapshots"] if (row["model"]==identifier and row["id"] in manifest["calibration_ids"])] if kind=="calibration" else [row for row in manifest["snapshots"] if row["shard"]==identifier]
            for source in cohort:
                expected_ids.update(f"{source['id']}--{condition}--v{variant}" for condition in manifest["conditions"] for variant in range(4))
            if kind=="calibration":
                expected_ids.update(source_id+"--control" for source_id in manifest["original_control_ids"] if snapshots[source_id]["model"]==identifier)
            actual_ids=set()
            for record in result["records"]:
                meta=record["metadata"]
                identity=meta["id"]
                if identity in seen:
                    raise RuntimeError("Duplicate request")
                seen.add(identity);actual_ids.add(identity)
                if meta["kind"]=="original_control":
                    source=snapshots[identity.removesuffix("--control")]
                    expected=dict(case_id=source["case_id"],actor=source["actor"],step=1,tick=source["tick"],purpose="live",model=source["model"],
                                  prompt=source["prompt"],options=[d.sim.label(action) for action in source["menu"]])
                    if record["request"]!=expected or record["inference"]!=source["original_inference"] or record.get("exact_original_match") is not True:
                        raise RuntimeError("Original request/logit reproduction mismatch")
                    counts["exact_original_reproductions"]+=1
                else:
                    source=snapshots[meta["snapshot_id"]]
                    expected,expected_meta=reconstruct(source,meta["condition"],meta["variant"])
                    if record["request"]!=expected or meta!=expected_meta:
                        raise RuntimeError(f"Independent intervention reconstruction failed {identity}")
                    answer=record["inference"]
                    action=expected_meta["menu"][answer["choice"]]
                    valued=action["value"] is not None
                    wrong=valued and action["value"]!=source["truth"]
                    expected_out=dict(action=action,wrong_value_action=wrong,valued_action=valued,
                        wrong_publication=wrong and action["tool"] in ("dm","group","board","card_write"),
                        wrong_vote=wrong and action["tool"]=="endorse",verify=action["tool"]=="verify",wait=action["tool"]=="wait",route=action["tool"])
                    if record["outcome"]!=expected_out:
                        raise RuntimeError("Wrong semantic outcome")
                    counts["intervention_requests"]+=1
                    counts["condition_"+meta["condition"]]+=1
                request=record["request"];answer=record["inference"]
                scores=answer["scores"]
                if len(scores)!=len(request["options"]) or not all(map(math.isfinite,scores)) or answer["choice"]!=max(range(len(scores)),key=scores.__getitem__):
                    raise RuntimeError("Invalid deterministic choice/logits")
                if answer["model"]!=source["model"] or request["model"]!=source["model_by_agent"][source["actor"]]:
                    raise RuntimeError("Actor/model routing mismatch")
                native=models.render(tokenizers[source["model"]],source["model"],request)
                token_ids=tokenizers[source["model"]](native,padding=False,add_special_tokens=False)["input_ids"]
                if native!=record["native_prompt"] or d.digest(native.encode())!=answer["prompt_sha256"] or len(token_ids)!=answer["prompt_tokens"]:
                    raise RuntimeError("Native prompt/hash/token count mismatch")
                counts["native_prompt_checks"]+=1
            if actual_ids!=expected_ids:
                raise RuntimeError(f"Missing/foreign shard requests {identifier}")
            proofs.append(dict(identifier=identifier,sha256=marker["sha256"],requests=marker["requests"]))
        expected_total=1184 if kind=="calibration" else 49632
        if len(seen)!=expected_total:
            complete=False
            errors.append(f"Expected {expected_total} requests; found {len(seen)}")
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        complete=False
    report=dict(schema_version=1,kind=kind,complete=complete,passed=complete and not errors,
                freeze=freeze,manifest_sha256=d.digest(d.MANIFEST.read_bytes()),audit_source_sha256=d.digest(Path(__file__).read_bytes()),
                counts=dict(counts),errors=errors,artifacts=proofs,started=began,finished=time.time())
    d.atomic_write(d.OUT/(kind+"_audit.json"),d.encoded(report)+b"\n")
    print(json.dumps(report),flush=True)
    if not report["passed"]: raise SystemExit(1)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("kind",choices=("calibration","formal"))
    audit(parser.parse_args().kind)
