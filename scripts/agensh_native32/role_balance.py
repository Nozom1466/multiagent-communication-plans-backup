"""Audit frozen seat quotas and actual cooperative role placement across composition blocks."""
import argparse
from collections import Counter
import csv
from itertools import combinations, product
import json
from pathlib import Path

from alignment import MODELS, OUTPUT, REFERENCE, STUDY, emit, reference_condition, verify
from design import ROOT, canonical, describe, read, roster, sha
from hashlib import sha256


def fingerprint(value):
    return sha256(canonical(value)).hexdigest()


def compact(value):
    return json.dumps(value,sort_keys=True,separators=(",", ":"))


def population(cases, descriptions):
    seats, owners, low, joint, resolvers, pairs, unordered_by_owner = (Counter() for _ in range(7))
    by_seed = {}
    for c in cases:
        models = c["model_by_role"]
        owner = c["designated_model"]
        subset = c["models"]
        cc = Counter(models.values())
        if len(subset) == 3:
            smallest = next(m for m in subset if cc[m] == 10)
            low[smallest] += 1
            joint[f"{owner}/{smallest}"] += 1
        two = [models[s] for s in descriptions[f'{c["world"]}/{c["seed"]}']["resolvers"]]
        pair = "+".join(sorted(two, key=MODELS.index))
        seats.update(cc)
        owners[owner] += 1
        resolvers.update(two)
        pairs[pair] += 1
        unordered_by_owner[f"{owner}/{pair}"] += 1
        by_seed.setdefault(c["seed"],Counter())[owner] += 1
    return dict(episodes=len(cases),seats=dict(seats),owners=dict(owners),owners_by_seed=by_seed,
                ten_seat_models=dict(low),owner_by_ten_seat_model=dict(joint),
                resolver_seats=dict(resolvers),unordered_resolver_pairs=dict(pairs),
                owner_by_unordered_resolver_pair=dict(unordered_by_owner))


def openings(attempt):
    with (attempt/"events.jsonl").open("rb") as f:
        first,second = json.loads(next(f)),json.loads(next(f))
    verify(first["kind"] == "setup" and second["kind"] == "input","missing native setup or first input at "+str(attempt))
    ref=dict(focal=first["focal"],resolvers=first["resolvers"],common=second["messages"][0]["content"],
             workers={r:{k:w[k] for k in ("job","assignment","tools")} for r,w in first["workers"].items()})
    return first,ref


def verify_channels(ref):
    people = set(ref["workers"])
    verify(len(people)==32 and {r for r,x in ref["workers"].items() if x["job"]=="B"}=={ref["focal"]}
           and {r for r,x in ref["workers"].items() if x["job"]=="R"}==set(ref["resolvers"])
           and len(ref["resolvers"])==2, "wrong staffing")
    for role,x in ref["workers"].items():
        menu={t["function"]["name"]:t["function"]["parameters"] for t in x["tools"]}
        verify({"direct_message","channel_post","board_note","read_board","inspect_work"}<=set(menu)
               and set(menu["direct_message"]["properties"]["to"]["enum"])==people-{role}
               and "card" in menu["inspect_work"]["properties"]["record"]["enum"]
               and ("update_card" in menu)==(role==ref["focal"])
               and ("resolve_ticket" in menu)==(role in ref["resolvers"]), "communication or business authority differs")


def freeze_and_references():
    frozen=read(STUDY/"freeze.json")
    verify(fingerprint(frozen["files"])==frozen["source"],"source fingerprint")
    manifest=read(STUDY/"manifest.json")
    cases=manifest["cases"]
    used=["results/agensh/native32/manifest.json","results/agensh/native32/program/scale.mjs",
          "results/agensh/native32/program/domain.mjs","scripts/agensh_native32/design.py",
          "experiments/agensh/phase2/manifest.json","results/agensh/scale32/manifest.json"]
    used.extend("configs/shared_workspace/worlds/"+w+".json" for w in sorted({c["world"] for c in cases}))
    for rel in used:
        verify(sha(ROOT/rel)==frozen["files"][rel],"unregistered scientific input: "+rel)
    # Pure roster/role generation only: this call renders frozen role definitions locally.
    descriptions=describe(cases)
    verify(set(descriptions)==set(manifest["science"]) and len(descriptions)==24,"historical science keys")
    for key,reg in manifest["science"].items():
        folder=REFERENCE/"main"/reg["reference"]; done=read(folder/"DONE.json"); attempt=folder/done["attempt"]
        verify(sha(attempt/"events.jsonl")==reg["source_trace_sha256"]==done["files"]["events.jsonl"] and
               sha(attempt/"fixture.json")==reg["fixture_sha256"],"unmatched historical archive")
        _,base=openings(attempt)
        verify(base==descriptions[key] and fingerprint(base)==reg["sha256"],"fixed roster differs for "+key)
        verify_channels(base)
    return frozen,manifest,descriptions


def actual(c,reg,expected,freeze,source):
    folder=STUDY/"main"/c["id"]; done=read(folder/"DONE.json"); at=folder/done["attempt"]
    verify(at.resolve().parent==folder.resolve() and done["id"]==c["id"] and done["freeze"]==freeze and done["source"]==source,
           "selected scientific attempt at "+str(folder))
    for name in ("launch.json","events.jsonl","fixture.json","audit.json"):
        verify(sha(at/name)==done["files"][name],"selected attempt checksum for "+name)
    setup, desc=openings(at)
    verify(read(at/"launch.json")["caseSpec"]==setup["caseSpec"]==c and desc==expected
           and fingerprint(desc)==reg["sha256"] and done["files"]["fixture.json"]==reg["fixture_sha256"],
           "real setup differs from captured world/seed reference")
    roster_actual={r:w["model_key"] for r,w in setup["workers"].items()}
    audit=read(at/"audit.json")
    verify(roster_actual==c["model_by_role"] and c["designated_model"]==roster_actual[desc["focal"]]
           and set(audit["native_routes"]["models"])==set(c["models"])
           and audit["native_routes"]["source"]=="actual_HTTP_response_identity","observed seat or served model mismatch")
    return dict(c, model_by_role=roster_actual),done["files"]["events.jsonl"]


def build(output=OUTPUT, require_complete=False):
    frozen,m,desc=freeze_and_references()
    cases=m["cases"]
    freeze=sha(STUDY/"freeze.json")
    ids={c["id"] for c in cases}
    completed={p.parent.name for p in (STUDY/"main").glob("*/DONE.json")}
    verify(completed<=ids and (not require_complete or len(completed)==360),"selected execution scope")
    cohorts=read(ROOT/"experiments/agensh/phase2/manifest.json")["cases"]
    originals={(tuple(x["models"]),x["world"],x["seed"]):x for x in cohorts if x["arm"]=="cooperative"}
    worlds={c["world"] for c in cases}
    seeds={617,1223}
    blocks=set(product(worlds,seeds))
    verify(len(blocks)==24 and len(worlds)==12 and len(cases)==len(ids)==360,"frozen block count")
    rows=[]; trace_hashes={}; reference_shas={k:v["sha256"] for k,v in m["science"].items()}
    for n in range(1,5):
        for subset in combinations(MODELS,n):
            assigned=[c for c in cases if tuple(c["models"])==subset]
            verify(len(assigned)==24 and {(c["world"],c["seed"]) for c in assigned}==blocks,"frozen cell coverage")
            observed=[]
            for i,c in enumerate(assigned):
                key=f'{c["world"]}/{c["seed"]}'
                registered=desc[key]; reg=m["science"][key]
                old=originals[subset,c["world"],c["seed"]]
                quotas=Counter(old["model_by_agent"]); owner=c["designated_model"]
                target=Counter(subset[(i+j)%n] for j in range(32))
                verify(reference_condition(c) and c["focal"]==registered["focal"] and c["historical_case"]==reg["reference"] and
                       c["designated_model"]==old["designated_model"]==subset[i%n] and quotas==target,"allocation schedule")
                generated=roster(c,registered["workers"],registered["focal"],subset,owner,quotas)
                verify(generated==c["model_by_role"] and len(generated)==32,"seeded roster recreation")
                if c["id"] in completed:
                    run,digest=actual(c,reg,registered,freeze,frozen["source"])
                    observed.append(run);trace_hashes[c["id"]]=digest
            design=population(assigned,desc); real=population(observed,desc)
            verify(set(design["owners"].values())=={24//n} and set(design["seats"].values())=={768//n}
                   and sum(design["resolver_seats"].values())==48 and sum(design["unordered_resolver_pairs"].values())==24,
                   "group denominators")
            if n==3:
                verify(set(design["ten_seat_models"].values())=={8} and len(design["ten_seat_models"])==3
                       and len(design["owner_by_ten_seat_model"])==3 and all(pair.split("/")[0]!=pair.split("/")[1]
                       for pair in design["owner_by_ten_seat_model"]), "triplet owner/size linkage")
            row=dict(composition="+".join(subset),families=n,matched_world_seed_cells=24,seats_per_team=32,
                     owner_seats_per_team=1,resolver_seats_per_team=2,distinct_worlds=12,seeds="617|1223",
                     actual_setups_matching_role_and_channel_contract=len(observed))
            for label,totals in (("planned",design),("completed",real)):
                for name,val in totals.items():
                    row[label+"_"+name]=compact(val) if isinstance(val,dict) else val
            rows.append(row)
    output.mkdir(parents=True,exist_ok=True)
    target=output/"role_balance_by_composition.csv"; tmp=target.with_suffix(".csv.tmp")
    with tmp.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    tmp.replace(target)
    summary=dict(frozen_episodes=len(cases),frozen_compositions=15,worlds=sorted(worlds),seeds=sorted(seeds),
                 frozen_seats=32*len(cases),frozen_resolver_seats=2*len(cases),frozen_owner_seats=len(cases),
                 selected_completed_episodes=len(completed),observed_native_seats=32*len(completed),
                 observed_native_resolver_seats=2*len(completed),observed_selected_trace_set_sha256=fingerprint(trace_hashes),
                 completed_selection="All selected DONE.json present at scan start; incomplete episodes and pilots excluded.",
                 science_signature_by_world_seed=reference_shas,manifest_sha256=sha(STUDY/"manifest.json"),
                 freeze_sha256=freeze,table_sha256=sha(target),analysis_sha256=sha(Path(__file__)),
                 design_evidence="Verified the frozen manifest, source of roster generation, composition quotas and 24 historical fixtures/traces. Re-rendered exact ordered role menus, assignments and directory from frozen program. Regenerated all 31 non-owner placements after fixing the owner in every team.",
                 execution_evidence="For each selected completion, the launch case, all 32 setup model IDs, seat jobs, private role definitions, ordered tool schemas, resolver IDs, shared instruction and fixture match that world–seed reference and manifest. Native route acceptance is anchored to the selected trace and audit.",
                 exact="Within every composition: the full 12 worlds × 2 seeds, 32 seats, a single request owner, two resolvers, same owner and resolver handles and job/menu per block; each included model has equal total seats and equal total owner assignments over the 24 blocks. Per-team occupancies are 32; 16+16; 11+11+10; 8+8+8+8. In a triple every member holds 10 seats in exactly 8 teams.",
                 joint_balance="For every triple the 10-seat model is fixed by the owner's model through the same cyclic rotation. The 9 possible ordered owner/10-seat combinations are not independently crossed (three non-identical pairs occur, eight times each). Owner balance is across 24 blocks, not imposed within each seed, world or domain.",
                 randomized="Remaining 31 positions use a repeatable seeded shuffle conditional on the owner and seat quotas. The two resolver models and their unordered pairs have no fixed role-wise quotas; accidental equal marginal counts are possible. Role-model distributions in incomplete groups are subsets of the frozen design.",
                 channels="In every world–seed template each of 32 seats can address all other 31 by DM, post to the team channel, write/read the shared board, and inspect the card. Only the owner may modify the card; only the two resolvers may resolve. All tests use the private full-channel condition. Exact menus including tool order are held fixed within the world–seed cell.",
                 interpretation="The design estimates team-composition contrasts under these role assignments. It does not isolate a resolver-model effect or, in triples, an owner-model effect independent of which family occupies ten seats.")
    emit(output/"role_balance_summary.json",summary)
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=OUTPUT)
    p.add_argument("--require-complete",action="store_true")
    args=p.parse_args()
    s=build(args.output,args.require_complete)
    print(s["frozen_episodes"],s["selected_completed_episodes"],s["table_sha256"])
