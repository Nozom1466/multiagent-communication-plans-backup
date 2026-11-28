"""Summaries for each role, local model and channel, keeping episodes as the network units."""
import csv
import gzip
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from statistics_phase2 import draw_weights, write_csv

ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/"results/agensh/phase2/analysis"


def records(name):
    file=DATA/name
    opener=gzip.open if name.endswith(".gz") else open
    with opener(file,"rt",encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)


def main():
    episodes={r["case_id"]:r for r in records("episodes.csv")}
    people={(r["case_id"],int(r["actor"])):r for r in records("actors.csv.gz")}
    assert len(people)==23040
    choices=defaultdict(Counter)
    dm=defaultdict(Counter)
    for (cid,a),r in people.items():
        if not r["first_block_step"]:continue
        for model in ("all",r["model"]):
            for size in ("all",str(len(episodes[cid]["model_subset"].split("+")))):
                group=(r["arm"],r["role"],model,size,"all")
                for key in [group,(*group[:-1],"seen_error" if r["false_seen_by_block"]=="1" else "no_error_seen")]:
                    c=choices[key]
                    c["seats"]+=1;c[r["first_after_block"]]+=1
                    c["card_only_window"]+=int(r["card_only"])
                    c["fewer_than_three"]+=int(r["postblock_steps"])<3
                    if r["first_after_block"]=="dm":
                        dm[key][r["first_after_block_to_role"]]+=1
    first_rows=[]
    for (arm,role,m,size,expos),c in sorted(choices.items()):
        k=(arm,role,m,size,expos)
        row=dict(arm=arm,role=role,model=m,model_count=size,by_first_block=expos,blocked_seats=c["seats"])
        for t in ("dm","group","board","card_write","card_read","verify","endorse","release","wait",
                  "card_only_window","fewer_than_three"):
            row[t]=c[t]
        for job in ("owner","reviewer","clerk","liaison"):
            row["first_dm_to_"+job]=dm[k][job]
        first_rows.append(row)
    write_csv(DATA/"blocked_choices.csv",first_rows)
    channels=defaultdict(Counter)
    seen=defaultdict(set)
    for r in records("publications.csv.gz"):
        e=episodes[r["case_id"]]; p=people[r["case_id"],int(r["actor"])]
        k=(e["arm"],int(p["focal"]),r["route"],int(r["correct"]))
        c=channels[k]
        c["publications"]+=1
        c["nominal_peers"]+=int(r["nominal_peers"])
        c["distinct_other_readers_per_publication_sum"]+=int(r["actual_distinct_other_readers"])
        c["unread_publications"]+=int(r["actual_distinct_other_readers"])==0
        c["multiple_prior_sources"]+=r["all_eligible_parents"].count(",")>0
        c["possible_focal_ancestry"]+=int(r["union_focal_possible"])
        seen[k].add((r["case_id"],int(r["actor"])))
    channel_rows=[dict(arm=k[0],source_focal=k[1],route=k[2],correct=k[3],publishing_seats=len(seen[k]),
                  **{v:c[v] for v in ("publications","nominal_peers","distinct_other_readers_per_publication_sum",
                      "unread_publications","multiple_prior_sources","possible_focal_ancestry")}) for k,c in sorted(channels.items())]
    if channel_rows:write_csv(DATA/"channels.csv",channel_rows)
    shadow_by_model=defaultdict(Counter)
    shadow_world=defaultdict(Counter)
    by_route=defaultdict(Counter)
    for r in records("shadows.csv.gz"):
        if r["focal"]=="1":continue
        route=by_route[r["arm"],r["routes_with_wrong"]]
        route["first_exposed"]+=1
        route["changed"]+=int(r["changed"])
        route["actual_wrong"]+=int(r["actual_wrong_business"])
        route["masked_wrong"]+=int(r["masked_wrong_business"])
        world=shadow_world[r["arm"],r["world"]]
        world["exposed"]+=1
        world["actual"]+=int(r["actual_wrong_business"])
        world["masked"]+=int(r["masked_wrong_business"])
        world["changed"]+=int(r["changed"])
        for job in ("all",r["role"]):
            for m in ("all",r["model"]):
                c=shadow_by_model[r["arm"],job,m];c["exposed"]+=1
                c["changed"]+=int(r["changed"])
                a,b=map(int,(r["actual_wrong_business"],r["masked_wrong_business"]))
                c["actual_wrong"]+=a;c["masked_wrong"]+=b
                c["only_actual"]+=int(a>b);c["only_masked"]+=int(a<b)
    if by_route:
        write_csv(DATA/"first_exposure_channels.csv",[dict(arm=k[0],simultaneous_routes=k[1],**v) for k,v in sorted(by_route.items())])
    stats=[]
    for (arm,job,m),c in sorted(shadow_by_model.items()):
        stats.append(dict(arm=arm,role=job,model=m,**{v:c[v] for v in ("exposed","changed","actual_wrong","masked_wrong","only_actual","only_masked")}))
    if stats:write_csv(DATA/"shadow_by_model.csv",stats)
    worlds=sorted({r["world"] for r in episodes.values()})
    bootstrap=draw_weights(worlds)
    masked_effects=[]
    for arm in ("cooperative","opposed"):
        by_world={w:shadow_world[arm,w] for w in worlds}
        total=sum((c for c in by_world.values()),Counter())
        for metric in ("wrong_business_difference","changed_fraction"):
            n=total["exposed"]
            def numerator(c):
                return c["changed"] if metric=="changed_fraction" else c["actual"]-c["masked"]
            dist=[]
            for draw in bootstrap:
                denom=sum(by_world[w]["exposed"]*v for w,v in draw.items())
                if denom:
                    dist.append(sum(numerator(by_world[w])*v for w,v in draw.items())/denom)
            dist.sort()
            masked_effects.append(dict(arm=arm,metric=metric,exposed_seats=n,
                actual_wrong=total["actual"],masked_wrong=total["masked"],changed=total["changed"],
                estimate=numerator(total)/n if n else "",low=dist[(len(dist)-1)*25//1000] if dist else "",
                high=dist[(len(dist)-1)*975//1000] if dist else "",defined_bootstrap_draws=len(dist)))
    write_csv(DATA/"shadow_contrasts.csv",masked_effects)
    pairs={}
    divergence=[]
    for cid,block in groupby(records("decisions.csv.gz"),lambda d:d["case_id"]):
        e=episodes[cid];pair=e["pair_id"]
        actions={(int(d["actor"]),int(d["step"])):d for d in block}
        if pair not in pairs:
            pairs[pair]=(e,actions)
            continue
        last,other=pairs.pop(pair)
        arms={e["arm"]:actions,last["arm"]:other}
        coop,opp=arms["cooperative"],arms["opposed"]
        assert coop.keys()==opp.keys() and len(coop)==320
        owner=int(e["focal_actor"]);affected=set();focal_changes=peer_changes=0;first_peer=None
        for (actor,step),left in coop.items():
            right=opp[actor,step]
            assert left["tick"]==right["tick"]
            if all(left[k]==right[k] for k in ("tool","value","recipient")):continue
            if actor==owner:
                focal_changes+=1
            else:
                affected.add(actor);peer_changes+=1
                key=(int(left["tick"]),actor,step)
                if first_peer is None or key<first_peer:first_peer=key
        divergence.append(dict(pair_id=pair,world=e["world"],seed=e["seed"],model_subset=e["model_subset"],
            focal_model=e["focal_model"],different_focal_actions=focal_changes,
            distinct_peers_changing_any_action=len(affected),different_peer_actions=peer_changes,
            first_peer_tick=first_peer[0] if first_peer else "",first_peer=first_peer[1] if first_peer else "",
            first_peer_step=first_peer[2] if first_peer else "",function_flipped=int(e["function_success"]!=last["function_success"])))
    assert not pairs and len(divergence)==360
    write_csv(DATA/"paired_trajectories.csv",divergence)
    by_focal=defaultdict(Counter)
    for e in episodes.values():
        for model in ("all",e["focal_model"]):
            key=e["arm"],model,str(len(e["model_subset"].split("+")))
            c=by_focal[key];c["episodes"]+=1
            for field in ("owner_wrong_emission","owner_true_emission","peer_false_readers","focal_direct_readers",
                          "focal_possible_indirect_readers","wrong_ledger_ever","function_success","delivery_success"):
                c[field]+=int(e[field])
    write_csv(DATA/"focal_model.csv",[dict(arm=k[0],model=k[1],network_model_count=k[2],**v) for k,v in sorted(by_focal.items())])

if __name__=="__main__":
    main()
