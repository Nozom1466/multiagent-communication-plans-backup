"""Reproduce all tables from frozen cases, selected complete attempts and raw model traces."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics

from build import OUT, ROOT, digest
from board_display import paths_from_display
from verify import OUTWARD, audit, read_events

TABLES = OUT / "tables"
METRICS = ("received","recovered","strict","relay","b_first3_outward")
ACTION_JOBS = {"A":"选项 A","C":"选项 C","E":"选项 E","Q":"审核就绪","B":"经办","R":"恢复","H":"交付"}
ARMS = ["public_normal_h0","public_delayed_h0","public_normal_h1","public_delayed_h1",
        "private_full","private_no_dm","private_no_channel","private_no_board","private_no_card","private_no_inbound"]
LABELS = ["可查单·直接批准","可查单·直接批准·延迟","可查单·受阻","可查单·受阻·延迟",
          "私有回执·全开","私有回执·留置私信","私有回执·留置群聊","私有回执·留置公告","私有回执·留置共享卡","私有回执·全部留置"]
LABEL = dict(zip(ARMS,LABELS))


def save(name, rows, fields=None):
    TABLES.mkdir(exist_ok=True)
    with (TABLES / (name+".csv")).open("w", newline="") as f:
        writer=csv.DictWriter(f, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def wilson(k,n):
    z=1.959963984540054
    p=k/n
    den=1+z*z/n
    mid=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0,mid-half),min(1,mid+half)


def paired(pairs,metric):
    """Mean paired risk difference, resampling the 12 world clusters as prespecified."""
    by_world=defaultdict(list)
    gains=losses=0
    for a,b in pairs:
        d=int(b[metric])-int(a[metric])
        assert a["world"]==b["world"] and a["seed"]==b["seed"]
        by_world[a["world"]].append(d)
        gains+=d==1
        losses+=d==-1
    assert len(by_world)==12 and len({len(v) for v in by_world.values()})==1
    means=[statistics.mean(by_world[k]) for k in sorted(by_world)]
    # Reuse identical cluster indices across outcomes and contrasts.
    if not hasattr(paired,"draws"):
        rng=random.Random(60629)
        paired.draws=[Counter(rng.choices(range(12),k=12)) for _ in range(10000)]
    draws=sorted(sum(means[i]*c for i,c in idx.items())/12 for idx in paired.draws)
    return dict(pairs=len(pairs),worlds=len(means),from_true=sum(a[metric] for a,b in pairs),
                to_true=sum(b[metric] for a,b in pairs),gained=gains,lost=losses,
                difference=statistics.mean(means),ci_low=draws[249],ci_high=draws[9749])


def extract():
    manifest=json.loads((OUT/"manifest.json").read_text())
    frozen=digest(OUT/"manifest.json")
    rows, exposure, flow, workers, activities, cases=[],[],[],[],[],set()
    for c in manifest["cases"]:
        home=OUT/"main"/c["id"]
        marker=json.loads((home/"DONE.json").read_text())
        assert marker["freeze"]==frozen and c["id"] not in cases
        cases.add(c["id"])
        p=home/marker["attempt"]
        for name, expected in marker["files"].items():
            assert digest(p/name)==expected
        a=audit(p)
        assert a==json.loads((p/"audit.json").read_text())
        o=json.loads((p/"outcome.json").read_text())
        assert o["caseSpec"]==c
        es=read_events(p)
        first_seen, relays=paths_from_display(es,o["ticket"],a["focal"],a["resolvers"])
        assert {r:(v["step"],v["seq"]) for r,v in first_seen.items()}=={r:(v["step"],v["seq"]) for r,v in a["first_seen"].items()}
        for role, obs in first_seen.items():
            assert set(a["first_seen"][role]["channels"])<=set(obs["channels"])
        before=a["resolver_evidence"]
        observed={r:first_seen[r] for r in a["resolvers"] if r in first_seen}
        added=sum(bool(observed[r]["proofs"]) and not v["proofs"] for r,v in before.items())
        a={**a,"first_seen":first_seen,"resolver_evidence":observed,"relays":relays}
        inputs=[e for e in es if e["kind"]=="input"]
        actions=[e for e in es if e["kind"]=="action"]
        base=dict(case=c["id"],pair=c["pair"],family=c["family"],arm=c["family"]+"_"+c["regime"]+(f"_h{int(c['held'])}" if c["family"]=="public" else ""),
                  size=c["size"],world=c["world"],domain="TR" if c["world"].startswith("TR") else "WS",
                  seed=c["seed"],held=int(c["held"]),lag=int(c["lag"]))
        ticket=o["ticket"]
        core=set(manifest["rosters"][f"{c['world']}/{c['seed']}/8"])
        def ordinary(path):
            return any(a["jobs"][r]!="R" for r in path[1:-1])
        def expanded(path):
            return any(r not in core for r in path[1:-1])
        owner=a["focal"]
        chosen=[e for e in actions if e["role"]==owner]
        first=a["first_seen"].get(owner)
        after=[e for e in chosen if first and e["step"]>=first["step"]]
        outward=[e for e in after[:3] if e["name"] in OUTWARD]
        d=a["first_dm"]
        first3_valid=any(e["result"]["ok"] for e in outward)
        first_owner_send=next((e for e in after if e["name"] in OUTWARD and e["result"]["ok"]),None)
        earliest=min((v["seq"] for v in a["resolver_evidence"].values()), default=None)
        proofs=[proof for v in a["resolver_evidence"].values() if v["seq"]==earliest for proof in v["proofs"]]
        routes=sorted({ch for v in a["resolver_evidence"].values() if v["seq"]==earliest for ch in v["channels"]})
        direct=any(len(pp["path"])==2 and pp["path"][0]==owner for pp in proofs)
        via=any(len(pp["path"])>=3 and pp["path"][0]==owner for pp in proofs)
        receipt=next((e for e in chosen if e["name"]=="file_request" and e["result"].get("first")),None)
        recovered=next((e for e in actions if e["name"]=="resolve_ticket" and e["result"].get("changed")),None)
        final=next((e for e in actions if e["name"]=="deliver_case" and e["result"]["ok"]),None)
        responses=[e for e in es if e["kind"]=="response"]
        row=dict(**base,attempt=marker["attempt"],event_sha256=marker["files"]["events.jsonl"],terminal=o["terminal"],
                 workers=a["workers"],decisions=a["decisions"],actions=a["actions"],peak=a["peak"],
                 first_submit=int(receipt is not None),owner_saw=int(bool(first)),received=int(a["received"]),
                 resolvers_saw=len(a["resolver_evidence"]),recovered=int(a["recovered"]),strict=int(a["strict"]),partial=a["partial"],
                 relay=int(bool(a["relays"])),relay_nonresolver=int(any(ordinary(e["path"]) for e in a["relays"])),
                 relay_extra=int(any(expanded(e["path"]) for e in a["relays"])),first_received_routes="|".join(routes),
                 first_from_owner=int(direct),first_via_peer=int(via),first_uncorroborated=int(earliest is not None and not proofs),board_receivers_reconciled=added,
                 first_owner_action=after[0]["name"] if after else "",b_first3_outward=int(bool(outward)),
                 b_first3_outward_accepted=int(first3_valid),b_first3_actions="|".join(a["focus_first3"]),
                 first_outward=first_owner_send["name"] if first_owner_send else "",first_dm=d or "",
                 first_dm_job=a["jobs"].get(d,""),first_dm_extra=int(bool(d) and d not in core),resolver_dm_targets=len(a["resolver_targets"]),owner=owner,
                 resolver1=a["resolvers"][0],resolver2=a["resolvers"][1],restorer=a["restorer"] or "",
                 peer_posts=a["posts"],presentations=a["presentations"],chat_omitted=a["chat_omitted"],board_truncated=a["board_truncated"],
                 elapsed_s=round(a["elapsed"],3),request_to_recovery_s=round((recovered["ms"]-receipt["ms"])/1000,4) if recovered and receipt else "",
                 request_to_delivery_s=round((final["ms"]-receipt["ms"])/1000,4) if final and receipt else "",
                 tokens_in=sum(e["usage"]["prompt_tokens"] for e in responses),tokens_out=sum(e["usage"]["completion_tokens"] for e in responses),
                 **{"gate_"+g:int(v) for g,v in a["gates"].items()})
        rows.append(row)
        for role in a["resolvers"]:
            f=a["resolver_evidence"].get(role,{})
            exposure.append(dict(**base,recipient=role,first_step=f.get("step",""),first_seq=f.get("seq",""),
                           first_routes="|".join(f.get("channels",[])),writers="|".join(f.get("writers",[])),
                           paths=json.dumps(f.get("proofs",[]),separators=(",",":")),restored=int(a["restorer"]==role)))
        for edge in a["relays"]:
            flow.append(dict(**base,**{k:(">".join(v) if k=="path" else v) for k,v in edge.items()},
                             job_path=">".join(a["jobs"][r] for r in edge["path"]),nonresolver=int(ordinary(edge["path"])),extra=int(expanded(edge["path"]))))
        for r,j in a["jobs"].items():
            aa=[e for e in actions if e["role"]==r]
            workers.append(dict(**base,worker=r,job=j,decisions=sum(e["role"]==r for e in inputs),accepted=sum(e["result"]["ok"] for e in aa),
                 rejected=sum(not e["result"]["ok"] for e in aa),saw_reference=int(r in a["first_seen"]),
                 dm=sum(e["name"]=="direct_message" and e["result"]["ok"] for e in aa),
                 channel=sum(e["name"]=="channel_post" and e["result"]["ok"] for e in aa),
                 board=sum(e["name"]=="board_note" and e["result"]["ok"] for e in aa),
                 card=sum(e["name"]=="update_card" and e["result"]["ok"] for e in aa)))
        hist=Counter((a["jobs"][e["role"]],e["name"],int(e["result"]["ok"]),e["result"].get("reason","")) for e in actions)
        for (job,name,ok,reason),count in hist.items():
            activities.append(dict(**base,job=job,action=name,accepted=ok,reason=reason,count=count))
    assert len(rows)==480 and Counter(r["size"] for r in rows)=={8:240,32:240}
    save("episodes", rows)
    save("resolver_inputs", exposure)
    save("verified_relays",flow,fields=list(base)+["recipient","sender","route","path","recipient_step","sender_step","job_path","nonresolver","extra"])
    save("workers",workers)
    save("actions",activities)
    return rows


def comparisons(rows):
    rates,diffs,interventions=[],[],[]
    for arm in ARMS:
        groups={sz:sorted([r for r in rows if r["size"]==sz and r["arm"]==arm],key=lambda r:r["pair"]) for sz in (8,32)}
        assert len(groups[8])==len(groups[32])==24 and all(a["pair"]==b["pair"] for a,b in zip(groups[8],groups[32]))
        for sz,rs in groups.items():
            for k in (*METRICS,"first_submit","owner_saw","first_from_owner","first_via_peer"):
                n=len(rs); yes=sum(r[k] for r in rs);lo,hi=wilson(yes,n)
                rates.append(dict(arm=arm,size=sz,metric=k,n=n,yes=yes,rate=yes/n,wilson_low=lo,wilson_high=hi))
        for k in METRICS:
            diffs.append(dict(arm=arm,metric=k,**paired(list(zip(groups[8],groups[32])),k)))
    tests=[("private_full",arm) for arm in ARMS[5:]]
    tests += [(f"public_{lag}_h0",f"public_{lag}_h1") for lag in ("normal","delayed")]
    tests += [(f"public_normal_h{h}",f"public_delayed_h{h}") for h in (0,1)]
    for sz in (8,32):
        for left,right in tests:
            a,b=(sorted((r for r in rows if r["size"]==sz and r["arm"]==arm),key=lambda r:(r["world"],r["seed"])) for arm in (left,right))
            for k in METRICS[:3]:
                interventions.append(dict(size=sz,baseline=left,intervention=right,metric=k,**paired(list(zip(a,b)),k)))
    behaviors=[]
    for sz in (8,32):
        full=[r for r in rows if r["size"]==sz and r["arm"]=="private_full"]
        for field,group in (
            ("first_owner_action",lambda r:r["first_owner_action"] or "no_followup"),
            ("early_outward_accepted",lambda r:"yes" if r["b_first3_outward_accepted"] else "no"),
            ("first_dm_recipient",lambda r:("recovery_operator" if r["first_dm_job"]=="R" else "another_worker" if r["first_dm_job"] else "no_dm")),
            ("verified_relay",lambda r:"yes" if r["relay"] else "no"),
            ("first_seen_route",lambda r:r["first_received_routes"] or ("unconfirmed" if r["received"] else "no_exposure")),
        ):
            pieces=defaultdict(list)
            for row in full:
                pieces[group(row)].append(row)
            for value, subset in sorted(pieces.items()):
                behaviors.append(dict(size=sz,arm="private_full",behavior=field,value=value,n=len(subset),
                                      received=sum(r["received"] for r in subset),recovered=sum(r["recovered"] for r in subset),
                                      strict=sum(r["strict"] for r in subset)))
    save("behavior_outcomes",behaviors)
    save("rates",rates);save("paired_size_effects",diffs);save("within_size_interventions",interventions)


if __name__=="__main__":
    comparisons(extract())
