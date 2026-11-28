"""Domain breakdown and leave-one-template-out sensitivity of native paired team contrasts."""
import argparse
from collections import Counter, defaultdict
from itertools import product
import json
import math
from pathlib import Path
from hashlib import sha256

from composition_outcomes import METRICS, NATIVE, block_records, check, js, read, save, sha


def frozen_worlds(base):
    frozen=read(base/"freeze.json")
    manifest=read(base/"manifest.json")
    manifest_key="results/agensh/native32/manifest.json"
    check(sha(base/"manifest.json")==frozen["files"][manifest_key] and
          sha256(js(frozen["files"]).encode()).hexdigest()==frozen["source"],"Unrecognized frozen manifest")
    worlds=sorted({c["world"] for c in manifest["cases"]})
    lookup={}
    for world in worlds:
        key="configs/shared_workspace/worlds/"+world+".json"
        path=base/"source"/key
        digest=sha(path)
        check(frozen["files"][key]==digest,"Frozen fixture digest mismatch at "+key)
        doc=read(path)
        check(doc["world"]==world and isinstance(doc["domain"],str) and isinstance(doc["template"],str),
              "Frozen world identity mismatch")
        for seed in (617,1223):
            check(manifest["science"][f"{world}/{seed}"]["fixture_sha256"]==digest,
                  "Seat/layout registration refers to a different world")
        lookup[world]=dict(domain=doc["domain"],template=doc["template"],archived_path="source/"+key,sha256=digest)
    pattern=Counter((r["domain"],r["template"]) for r in lookup.values())
    expected={("travel","TR"+str(t)) for t in range(1,5)} | {("workspace","WS1"),("workspace","WS2")}
    check(set(pattern)==expected and set(pattern.values())=={2},"Unexpected template/domain support")
    return lookup


def component_stats(records,groups):
    keys=Counter((r["world"],r["seed"]) for r in records)
    check(keys and set(keys.values())=={groups},"Different matching-cell weights")
    m=sum(r["mixed_success"] for r in records)
    numerator=sum(r["pure_weighted_success_numerator"] for r in records)
    n=len(records)
    return dict(worlds=len({w for w,_ in keys}),world_seed_blocks=len(keys),mixed_teams=n,mixed_successes=m,
        mixed_rate=m/n,weighted_pure_success_numerator=numerator,weighted_pure_denominator=32*n,
        weighted_pure_rate=numerator/(32*n),difference_numerator=32*m-numerator,
        mixed_minus_weighted_pure=(32*m-numerator)/(32*n))


def write_sensitivity(base,dest,records,primary=None):
    lookup=frozen_worlds(base)
    seeds=(617,1223)
    blocks=set(product(lookup,seeds))
    by=defaultdict(list)
    for r in records:
        check(r["world"] in lookup and r["seed"] in seeds and r["metric"] in METRICS and
              r["pure_weight_denominator"]==32 and r["mixed_success"] in (0,1),"Unsupported matched row")
        # Recheck the actual seat-weight numerator at the join to this secondary analysis.
        seats,pure=json.loads(r["seat_counts"]),json.loads(r["pure_outcomes"])
        check(set(seats)==set(pure)==set(r["group"].split("+")) and sum(seats.values())==32 and
              sum(seats[m]*pure[m] for m in seats)==r["pure_weighted_success_numerator"],"Member-cell weights changed")
        by["subset",r["group"],r["metric"]].append(r)
    subsets={r["group"]:r["models_in_team"] for r in records}
    for name in subsets:
        for metric in METRICS:
            part=by["subset",name,metric]
            check(len(part)==24 and {(r["world"],r["seed"]) for r in part}==blocks,"Incomplete mixed composition")
    # Do not present a partial collection of the size-k compositions as a size-k average.
    for k in (2,3,4):
        groups={name for name,n in subsets.items() if n==k}
        if len(groups)==math.comb(4,k):
            for metric in METRICS:
                by["size",str(k),metric]=[r for sub in sorted(groups) for r in by["subset",sub,metric]]
    main={(r["scope"],r["group"],r["metric"]):r["mixed_minus_weighted_pure"] for r in (primary or [])}
    if primary is not None:check(set(main)==set(by),"Main-analysis cohort mismatch")
    templates=sorted({r["template"] for r in lookup.values()})
    domains=sorted({r["domain"] for r in lookup.values()})
    detailed=[];sums=[]
    for (scope,label,metric),part in sorted(by.items()):
        names={r["group"] for r in part};count=len(names);k=part[0]["models_in_team"]
        full=component_stats(part,count)
        full_diff=full["mixed_minus_weighted_pure"]
        if primary is not None:
            check(full_diff==main[scope,label,metric],"Full template subset differs from main point estimate")
        common=dict(scope=scope,group=label,models_in_team=k,compositions=count,metric=metric)
        splits=[];held=[]
        for domain in domains:
            cells=[r for r in part if lookup[r["world"]]["domain"]==domain]
            row=dict(**common,analysis="domain",domain=domain,omitted_template="",omitted_template_domain="",
                     **component_stats(cells,count))
            check(row["world_seed_blocks"]==({"travel":16,"workspace":8}[domain]),"Domain cell denominator")
            splits.append(row)
        check(sum(r["difference_numerator"] for r in splits)==full["difference_numerator"] and
              sum(r["mixed_teams"] for r in splits)==full["mixed_teams"],"Domain estimates do not reconcile")
        for template in templates:
            cells=[r for r in part if lookup[r["world"]]["template"]!=template]
            domain=next(v["domain"] for v in lookup.values() if v["template"]==template)
            row=dict(**common,analysis="leave_one_template_out",domain="",omitted_template=template,omitted_template_domain=domain,
                     **component_stats(cells,count))
            check(row["worlds"]==10 and row["world_seed_blocks"]==20,"Template left-out cell denominator")
            held.append(row)
        check(sum(r["difference_numerator"] for r in held)==5*full["difference_numerator"] and
              all(r["mixed_teams"]==20*count for r in held),"Leave-one-template means do not reconcile")
        for r in splits+held:
            r.update(full_world_seed_blocks=24,full_mixed_minus_weighted_pure=full_diff,
                     difference_from_full=r["mixed_minus_weighted_pure"]-full_diff)
            detailed.append(r)
        low=min(r["difference_numerator"] for r in held);high=max(r["difference_numerator"] for r in held)
        sums.append(dict(**common,full_mixed_teams=full["mixed_teams"],full_mixed_minus_weighted_pure=full_diff,
                  **{r["domain"]+"_mixed_minus_weighted_pure":r["mixed_minus_weighted_pure"] for r in splits},
                  leave_one_template_min=low/(32*20*count),leave_one_template_max=high/(32*20*count),
                  templates_omitted_at_min="|".join(r["omitted_template"] for r in held if r["difference_numerator"]==low),
                  templates_omitted_at_max="|".join(r["omitted_template"] for r in held if r["difference_numerator"]==high)))
    dest.mkdir(parents=True,exist_ok=True)
    detailed_path=dest/"domain_template_estimates.csv";sums_path=dest/"domain_template_ranges.csv"
    save(detailed_path,detailed);save(sums_path,sums)
    doc=dict(frozen_worlds=lookup,freeze_sha256=sha(base/"freeze.json"),manifest_sha256=sha(base/"manifest.json"),
        rows_sha256=sha256(js(records).encode()).hexdigest(),method_sha256=sha(Path(__file__)),
        files_sha256={p.name:sha(p) for p in (detailed_path,sums_path)},distinct_mixed_compositions=len(subsets),
        mixed_cases=len({r["mixed_case"] for r in records}),matched_unique_pure_cases=len({cid for r in records for cid in json.loads(r["matched_pure_cases"]).values()}),
        seeds=list(seeds),units="Proportions; multiply the paired difference by 100 for percentage points.",
        paired_statistic="Reuses the primary analysis block records. In a given world/seed block compare the binary mixed-team outcome with the mean of the constituent pure-team outcomes for the same world/seed, weighted by each family's actual number of seats divided by 32. Within each reported scope average these paired differences equally across retained world-seed blocks and across included compositions. Size-level results require every size-k composition.",
        domain="Use the domain and template fields of the frozen fixture files. travel has 4 templates, 8 worlds and 16 world-seed blocks. workspace has 2 templates, 4 worlds and 8 world-seed blocks. In the overall 24-block mean, the two domain contributions have weights 2/3 and 1/3.",
        omission="Drop all observations from the omitted template (2 worlds × 2 seeds) together, including the paired comparison for each retained mixed composition. The remaining 10 worlds/20 blocks have equal cell weights. Removing one travel template or one workspace template also changes the relative domain weights. Min/max include every tied omission; they are a sensitivity range, not a confidence interval.",
        scope="Domain and removal estimates describe these six frozen templates and two seeded simulations per world. This is a check of dependence on the included templates, not a significance test or a basis for inference to new templates. The 12-world primary analysis remains unchanged.")
    tmp=dest/"domain_template_method.tmp";tmp.write_text(json.dumps(doc,indent=2,ensure_ascii=False)+"\n")
    tmp.replace(dest/"domain_template_method.json")
    return doc


def selected_complete_groups(base):
    # Offline validation only. The production entry point uses formal_inputs() and its 360-team gate.
    from runtime_alignment import actual_routes
    frozen=sha(base/"freeze.json")
    m=read(base/"manifest.json")
    complete_keys={p.parent.name for p in (base/"main").glob("*/DONE.json")}
    completed=Counter(tuple(c["models"]) for c in m["cases"] if c["id"] in complete_keys)
    keep={sub for sub,n in completed.items() if n==24 and len(sub)>1 and all(completed[(x,)]==24 for x in sub)}
    include=keep|{(x,) for sub in keep for x in sub}
    check(keep,"No complete mixed cohort with all pure arms")
    blocks=defaultdict(dict);selected={}
    for c in m["cases"]:
        if tuple(c["models"]) not in include:continue
        folder=base/"main"/c["id"];done=read(folder/"DONE.json");at=folder/done["attempt"]
        check(at.resolve().parent==folder.resolve() and done["id"]==c["id"] and done["freeze"]==frozen,"Selected case link")
        for name in ("audit.json","outcome.json","fixture.json","launch.json"):
            check(sha(at/name)==done["files"][name],"Selected case checksum: "+name)
        with (at/"events.jsonl").open("rb") as f:setup=json.loads(f.readline())
        observed,trace=actual_routes(at/"events.jsonl",c)
        check(trace==done["files"]["events.jsonl"] and setup["caseSpec"]==c==read(at/"launch.json")["caseSpec"],"Trace and manifest link")
        occupancy=Counter(x["model_key"] for x in setup["workers"].values())
        check(len(setup["workers"])==32 and occupancy==Counter(c["model_by_role"].values()) and set(observed)==set(occupancy),"Actual seat weights")
        a=read(at/"audit.json");o=read(at/"outcome.json")
        check(a["native_routes"]["requests"]==observed and o["caseSpec"]==c and a["recovered"]==o["state"]["recovered"] and
              a["strict"]==o["score"]["strict"] and o["score"]["strict"]==all(o["score"]["gates"].values()),"Native endpoint agreement")
        check(done["files"]["fixture.json"]==m["science"][f'{c["world"]}/{c["seed"]}']["fixture_sha256"],"Per-episode world differs")
        blocks[c["world"],c["seed"]][frozenset(c["models"])]=(c,occupancy,{k:int(a[k]) for k in METRICS})
        selected[c["id"]]=trace
    records=list(block_records(blocks))
    return records,selected


if __name__=="__main__":
    p=argparse.ArgumentParser(description="Validate sensitivity using only complete selected mixed and matched pure cohorts")
    p.add_argument("--root",type=Path,default=NATIVE)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    records,selected=selected_complete_groups(args.root)
    report=write_sensitivity(args.root,args.output,records)
    (args.output/"validation_sources.json").write_text(json.dumps(dict(
        scope="Only complete selected mixed cohorts with each component pure cohort complete at scan time.",
        selected_episodes=len(selected),case_trace_sha256=selected,distinct_mixed_compositions=report["distinct_mixed_compositions"],
        mixed_cases=report["mixed_cases"],matched_unique_pure_cases=report["matched_unique_pure_cases"]),indent=2)+"\n")
    print(report["distinct_mixed_compositions"],report["mixed_cases"],report["matched_unique_pure_cases"])
