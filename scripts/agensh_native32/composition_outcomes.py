"""Compare matched native cooperative teams against actual-seat-weighted pure model controls."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import re

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/"results/agensh/native32"
METRICS=("recovered","strict")
MODEL_SET=frozenset(("qwen","phi","granite","smol"))
REPS=10000
BOOT_SEED=11242432


def check(yes,msg):
    if not yes:raise ValueError(msg)


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def js(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"))


def weighted_numerator(counts,pure):
    check(set(counts)==set(pure) and all(type(n) is int and n>0 for n in counts.values()),"Missing or invalid seat weights")
    check(sum(counts.values())==32 and all(y in (0,1) for y in pure.values()),"Invalid matched reference")
    return sum(n*pure[model] for model,n in counts.items())


def formal_inputs(base):
    manifests=read(base/"manifest.json")
    registered={r["id"]:r for r in manifests["cases"]}
    check(len(registered)==len(manifests["cases"])==360,"Need the complete set of 360 registered cases")
    aligned=read(base/"alignment/cooperative_verification.json")
    check(aligned["cases"]==360,"Native task and role alignment incomplete")
    table=base/"cooperative_tables"
    by_id={}
    for r in rows(table/"teams.csv"):
        cid=r["case_id"]
        check(cid not in by_id and cid in registered,"Unexpected or duplicate analyzed team")
        by_id[cid]=r
    check(set(by_id)==set(registered),"Composition outcomes require all 360 formal outcomes")
    program=(base/"program/episode.mjs").read_text()
    check(re.search(r"deadline\s*=\s*performance\.now\(\)\s*\+\s*150000\b",program) and
          re.search(r"u\.step\s*<\s*14\b",program),"Native time/step configuration differs")
    per_case=defaultdict(dict); selected_attempts=defaultdict(set)
    for row in rows(table/"agents.csv"):
        cid,seat=row["case_id"],row["seat"]
        check(cid in registered and row["trace_scope"]=="formal_selected" and int(row["http_replies"])>0 and seat not in per_case[cid],
              "Observed seat data are not unique and from the selected formal attempt")
        per_case[cid][seat]=row["model"]
        selected_attempts[cid].add(row["physical_attempt"])
    freeze_hash=sha(base/"freeze.json")
    by_block=defaultdict(dict)
    for cid,c in registered.items():
        team=by_id[cid]
        sub=frozenset(c["models"])
        check(c["mode"]=="main" and c["size"]==32 and c["family"]=="private" and c["regime"]=="full" and
              c["held"] and not c["lag"] and c["profile"]=="standard","Unexpected scientific task arm")
        check(len(per_case[cid])==32 and per_case[cid]==c["model_by_role"] and set(per_case[cid].values())==sub,
              "Actual model occupancy differs from registered assignment")
        check(c["focal"] in per_case[cid] and per_case[cid][c["focal"]]==c["designated_model"]==team["index_model"],
              "Wrong focal model")
        check(team["world"]==c["world"] and int(team["seed"])==c["seed"] and
              frozenset(team["subset"].split("+"))==sub,"Wrong output cell")
        home=base/"main"/cid; done=read(home/"DONE.json")
        check(done["freeze"]==freeze_hash and done["id"]==cid,"Unfrozen or unmatched completed case")
        check(selected_attempts[cid]=={done["attempt"]},"Seat rows differ from the selected physical attempt")
        at=home/done["attempt"]
        check(at.resolve().parent==home.resolve(),"Invalid completed-attempt path")
        for name in ("outcome.json","audit.json"):
            check(sha(at/name)==done["files"][name],"Outcome integrity check failed")
        audit=read(at/"audit.json"); outcome=read(at/"outcome.json")
        check(outcome["caseSpec"]==c and audit["focal"]==c["focal"],"Original trace case differs")
        check(audit["recovered"]==outcome["state"]["recovered"] and audit["strict"]==outcome["score"]["strict"],
              "Audit and final state disagree")
        check(all(int(team[m]) in (0,1) and bool(int(team[m]))==audit[m] for m in METRICS),"Table and original outcomes disagree")
        block=(c["world"],c["seed"])
        check(sub not in by_block[block],"Repeated composition inside a block")
        by_block[block][sub]=(c,Counter(per_case[cid].values()),{m:int(team[m]) for m in METRICS})
    all_subsets={frozenset(s) for n in range(1,5) for s in itertools.combinations(sorted(MODEL_SET),n)}
    check(len(by_block)==24 and all(set(v)==all_subsets for v in by_block.values()),"Missing pure or mixed model cells")
    worlds=sorted({w for w,_ in by_block}); seeds=sorted({s for _,s in by_block})
    check(len(worlds)==12 and len(seeds)==2 and set(by_block)==set(itertools.product(worlds,seeds)),"Unbalanced world/seed design")
    return by_block,worlds,seeds


def block_records(blocks):
    for (world,seed),cells in sorted(blocks.items()):
        for subset,(case,counts,outcome) in cells.items():
            if len(subset)==1:continue
            focal=case["designated_model"]
            refs={m:cells[frozenset([m])] for m in sorted(subset)}
            check(all(p[0]["focal"]==case["focal"] for p in refs.values()),"Focal role moved within the baseline block")
            check(max(counts.values())-min(counts.values())<=1,"Unbalanced registered occupancy")
            if len(subset)==3:check(sorted(counts.values())==[10,11,11],"Unexpected three-model allocation")
            for metric in METRICS:
                pure={m:p[2][metric] for m,p in refs.items()}
                numerator=weighted_numerator(counts,pure)
                score=outcome[metric]
                yield dict(world=world,seed=seed,group="+".join(case["models"]),models_in_team=len(subset),mixed_case=case["id"],
                    focal_seat=case["focal"],focal_model=focal,seat_counts=js(counts),
                    matched_pure_cases=js({m:p[0]["id"] for m,p in refs.items()}),metric=metric,
                    pure_outcomes=js(pure),mixed_success=score,pure_weighted_success_numerator=numerator,
                    pure_weight_denominator=32,weighted_pure_reference=numerator/32,
                    mixed_minus_weighted_pure=score-numerator/32,
                    matched_focal_pure_case=refs[focal][0]["id"],matched_focal_pure_success=pure[focal],
                    mixed_minus_focal_pure=score-pure[focal])


def limits(values):
    values.sort()
    if not values:return None,None
    n=len(values)
    return values[max(0,math.ceil(.025*n)-1)],values[min(n-1,math.ceil(.975*n)-1)]


def one_estimate(records,worlds,draws,focal=False):
    counts=Counter(); numerator=Counter()
    for row in records:
        w=row["world"];counts[w]+=1
        base=32*row["matched_focal_pure_success"] if focal else row["pure_weighted_success_numerator"]
        numerator[w]+=32*row["mixed_success"]-base
    point=sum(numerator.values())/(32*len(records))
    by_world=[(numerator[w],counts[w]) for w in worlds]
    replicates=[]
    for multiplicity in draws:
        n=sum(mult*t[1] for mult,t in zip(multiplicity,by_world))
        if n:
            delta=sum(mult*t[0] for mult,t in zip(multiplicity,by_world))
            replicates.append(delta/(32*n))
    low,high=limits(replicates) if len(counts)>1 else (None,None)
    return point,low,high,len(replicates)


def describe(records,worlds,seeds,draws):
    clusters=defaultdict(list)
    focal_clusters=defaultdict(list)
    for r in records:
        for scope,label in (("subset",r["group"]),("size",str(r["models_in_team"]))):
            clusters[scope,label,r["metric"]].append(r)
        focal_clusters[r["group"],"all_focal_models",r["metric"]].append(r)
        focal_clusters[r["group"],r["focal_model"],r["metric"]].append(r)
    primary=[]; secondary=[]
    for (scope,group,metric),rs in sorted(clusters.items()):
        n=len(rs); k=rs[0]["models_in_team"]; groups={r["group"] for r in rs}
        check(all(r["models_in_team"]==k for r in rs),"Size comparison mixed model counts")
        check(len(groups)==(math.comb(4,k) if scope=="size" else 1),"Incomplete size group")
        cells=Counter((r["world"],r["seed"]) for r in rs)
        check(len(cells)==24 and set(cells.values())=={len(groups)} and n==len(groups)*24,"Different block weights across compositions")
        actual=sum(r["mixed_success"] for r in rs)
        ref=sum(r["pure_weighted_success_numerator"] for r in rs)
        effect,low,high,reps=one_estimate(rs,worlds,draws)
        check(abs(effect-(actual/n-ref/(32*n)))<1e-12,"Weighted rates do not reconcile")
        primary.append(dict(scope=scope,group=group,models_in_team=k,compositions=len(groups),world_seed_blocks=24,
            distinct_worlds=len(worlds),seeds_per_world=len(seeds),mixed_teams=n,metric=metric,
            mixed_successes=actual,mixed_rate=actual/n,weighted_pure_success_numerator=ref,weighted_pure_denominator=32*n,
            weighted_pure_rate=ref/(32*n),mixed_minus_weighted_pure=effect,
            cluster_95_low=low,cluster_95_high=high,bootstrap_valid=reps,bootstrap_requested=len(draws)))
    for (sub,focal,metric),rs in sorted(focal_clusters.items()):
        n=len(rs);actual=sum(r["mixed_success"] for r in rs);base=sum(r["matched_focal_pure_success"] for r in rs)
        effect,low,high,reps=one_estimate(rs,worlds,draws,focal=True)
        secondary.append(dict(group=sub,focal_model=focal,models_in_team=rs[0]["models_in_team"],metric=metric,
            mixed_teams=n,represented_worlds=len({r["world"] for r in rs}),mixed_successes=actual,
            matched_focal_pure_successes=base,mixed_rate=actual/n,matched_focal_pure_rate=base/n,
            mixed_minus_focal_pure=effect,cluster_95_low=low,cluster_95_high=high,
            bootstrap_valid=reps,bootstrap_requested=len(draws)))
    return primary,secondary


def world_draws(n,count):
    rng=random.Random(BOOT_SEED)
    draws=[]
    for _ in range(count):
        mult=[0]*n
        for _ in range(n):mult[rng.randrange(n)]+=1
        draws.append(mult)
    return draws


def save(path,data):
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",newline="",encoding="utf-8-sig") as f:
        out=csv.DictWriter(f,fieldnames=list(data[0]));out.writeheader();out.writerows(data)
    tmp.replace(path)


def execute(base,destination):
    blocks,worlds,seeds=formal_inputs(base)
    records=list(block_records(blocks))
    check(len(records)==11*24*2,"Incomplete mixed benchmark")
    draws=world_draws(len(worlds),REPS)
    primary,secondary=describe(records,worlds,seeds,draws)
    destination.mkdir(parents=True,exist_ok=True)
    save(destination/"blocks.csv",records)
    save(destination/"estimates.csv",primary)
    save(destination/"focal_pure_comparison.csv",secondary)
    from template_sensitivity import write_sensitivity
    sensitivity=write_sensitivity(base,destination,records,primary)
    doc=dict(estimated=True,source="360 selected formally completed native cooperative teams",pure_teams=96,mixed_teams=264,
        template_sensitivity_files_sha256=sensitivity["files_sha256"],manifest_sha256=sha(base/"manifest.json"),freeze_sha256=sha(base/"freeze.json"),teams_csv_sha256=sha(base/"cooperative_tables/teams.csv"),
        agents_csv_sha256=sha(base/"cooperative_tables/agents.csv"),worlds=worlds,seeds=seeds,bootstrap_reps=REPS,bootstrap_seed=BOOT_SEED,
        primary="At fixed world and seed compare the mixed team binary outcome to the seat-weighted mean of its member families' pure-team outcomes in that same block. Every realized seat weight is read from the 32 observed HTTP-routed workers and verified against the manifest.",
        units="Rates and intervals are proportions (multiply by 100 for percentage points). The weighted pure reference is an arithmetic benchmark, not a realized team count or an independently estimated probability of breaking a task.",
        group_weighting="For each composition, average the 24 matched blocks equally. The size-level summaries give equal weight to each of the six pairs, four triples or single four-family composition. The complete balanced design makes their arithmetic mean equal to pooling the component block contrasts.",
        uncertainty="Resample 12 whole worlds with replacement 10,000 times, carrying both seeds and every composition together; a repeated pure-team outcome stays attached to all its comparisons. Report nearest-rank percentile limits of the paired contrast. Estimates describe these 12 environments and are not independent causal effects per seat.",
        focal="Secondary comparator: for a mixed team, use only its focal worker's family to select the matched pure team. The focal role identity is the same inside a world/seed block. Per-composition focal-family strata weight observed eligible blocks equally; bootstrap samples with no stratum members are omitted. Small strata are descriptive.",
        time="The native cooperative teams share a 150-second episode deadline and at most 14 choices per worker. Real asynchronous inference and service completion can vary with model composition; these are end-of-episode operational outcomes and are not compute-normalized.")
    tmp=destination/"summary.tmp"
    tmp.write_text(json.dumps(doc,indent=2)+"\n");tmp.replace(destination/"summary.json")


def self_test():
    weights={"A":11,"B":11,"C":10}
    scores={"A":1,"B":0,"C":0}
    check(weighted_numerator(weights,scores)==11,"11-seat successful member")
    check(weighted_numerator(weights,{"A":0,"B":0,"C":1})==10,"10-seat successful member")
    check(weighted_numerator({"A":16,"B":16},{"A":1,"B":0})==16,"Pair baseline")
    rs=[dict(world="x",mixed_success=1,pure_weighted_success_numerator=11,matched_focal_pure_success=0),
        dict(world="y",mixed_success=0,pure_weighted_success_numerator=10,matched_focal_pure_success=1)]
    draws=[[2,0],[1,1],[0,2]]
    check(one_estimate(rs,["x","y"],draws)==(11/64,-10/32,21/32,3),"Paired clustered formula")
    check(one_estimate(rs,["x","y"],draws,focal=True)==(0.0,-1.0,1.0,3),"Focal comparator")
    toy_worlds=list(range(12)); toy_seeds=(0,1)
    combinations=list(itertools.combinations("ABCD",2)); toy=[]
    for j,pair in enumerate(combinations):
        for w,s in itertools.product(toy_worlds,toy_seeds):
            toy.append(dict(group="+".join(pair),models_in_team=2,world=w,seed=s,metric="strict",
                            focal_model=pair[s],mixed_success=int(j==0),pure_weighted_success_numerator=0,matched_focal_pure_success=0))
    size=next(x for x in describe(toy,toy_worlds,toy_seeds,[[1]*12])[0] if x["scope"]=="size")
    check(size["mixed_minus_weighted_pure"]==1/6 and size["mixed_teams"]==144 and size["world_seed_blocks"]==24,
          "Equal composition weighting, shared blocks")
    print("Formula checks passed; no empirical estimates computed.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=NATIVE)
    p.add_argument("--output",type=Path,default=NATIVE/"composition_outcomes")
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    self_test() if args.self_test else execute(args.root,args.output)
