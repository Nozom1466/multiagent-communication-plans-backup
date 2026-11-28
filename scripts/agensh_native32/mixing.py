"""Model mixing in native cooperative Agensh, using observed seat-specific opportunities."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
from dm_role_opportunity import DMOpportunity
import random

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/"results/agensh/native32"
ROUTES = ("dm", "channel", "board", "card")
FIELDS = ("episodes", "eligible_sender_recipient_seat_pairs", "publication_recipient_slots",
          "slots_with_later_receiver_input_after_sender_response",
          "slots_with_later_receiver_input_after_send_receipt", "dm_addressed", "addressed_with_later_input_after_response",
          "addressed_with_later_input_after_receipt", "dm_or_channel_ingress",
          "confirmed_publication_recipient_pairs", "possible_additional_ambiguous_pairs")


def rows(path):
    op = gzip.open if path.suffix==".gz" else open
    with op(path, "rt", newline="") as f:
        yield from csv.DictReader(f)


def ratio(a,b):
    return a/b if b else None


def require(state, message):
    if not state:
        raise ValueError(message)


def calculations(source):
    counts = defaultdict(Counter)
    roster = defaultdict(dict)
    jobs = defaultdict(dict)
    subsets = {}; worlds={}; seeds={}
    for r in rows(source/"workers.csv.gz"):
        cid, seat, model = r["case"],r["actor"],r["model"]
        require(seat not in roster[cid], "Duplicate roster entry")
        roster[cid][seat] = model
        jobs[cid][seat] = r["job"]
        subsets[cid],worlds[cid],seeds[cid] = r["model_subset"],r["world"],r["seed"]
    expected = json.loads((source/"summary.json").read_bytes())
    require(len(roster)==expected["episodes"], "Incomplete input case roster")
    response_seq = {}
    last_input = defaultdict(dict)
    for d in rows(source/"decisions.csv.gz"):
        cid, actor = d["case"],d["actor"]
        require(d["model"]==roster[cid][actor], "Routed decision model")
        response_seq[cid,actor,int(d["step"])] = int(d["native_model_response_at"])
        last_input[cid][actor] = max(last_input[cid].get(actor,0),int(d["input_seq"]))
    for cid, team in roster.items():
        require(len(team)==len(last_input[cid])==32, "All 32 seats require actual inputs")
        quota = Counter(team.values())
        require(set(quota)==set(subsets[cid].split("+")), "Registered and actual model mix differ")
        for src,n in quota.items():
            for dst,m in quota.items():
                for route in ROUTES:
                    counts[cid,src,dst,route]["eligible_sender_recipient_seat_pairs"] = n*(m-int(src==dst))

    role_dm = DMOpportunity(roster, jobs, subsets, worlds, seeds)
    post_count = Counter()
    def opportunities(cid, actor, step, receipt, route):
        team = roster[cid]
        src = team[actor]
        response = response_seq[cid,actor,step]
        for seat, dst in team.items():
            if seat==actor: continue
            a=counts[cid,src,dst,route]
            a["publication_recipient_slots"] += 1
            a["slots_with_later_receiver_input_after_sender_response"] += last_input[cid][seat]>response
            a["slots_with_later_receiver_input_after_send_receipt"] += last_input[cid][seat]>receipt
        post_count[cid,route] += 1
        return response

    for r in rows(source/"network_posts.csv.gz"):
        cid, actor, route=r["case"],r["sender"],r["route"]
        team=roster[cid]
        require(route in ("dm","channel") and team[actor]==r["sender_model"], "Chat source or route")
        receipt=int(r["send_receipt_seq"])
        response=opportunities(cid,actor,int(r["sender_step"]),receipt,route)
        if route=="dm":
            dest=r["intended_recipient"]
            require(dest!=actor and dest in team, "Invalid actual DM recipient")
            role_dm.add(r)
            a=counts[cid,team[actor],team[dest],route]
            a["dm_addressed"] += 1
            a["addressed_with_later_input_after_response"] += last_input[cid][dest]>response
            a["addressed_with_later_input_after_receipt"] += last_input[cid][dest]>receipt
    for r in rows(source/"network_publications.csv.gz"):
        cid, actor, route=r["case"],r["sender"],r["route"]
        require(route in ("board","card"), "Environmental route")
        team=roster[cid]
        confirmed=set(json.loads(r["confirmed_peer_readers"]))
        additional=set(json.loads(r["ambiguous_possible_peer_readers"]))-confirmed
        require(actor not in confirmed|additional and (confirmed|additional)<=team.keys(), "Invalid environmental recipient")
        if route=="card" and r["changed"]!="True":
            require(not confirmed and not additional, "Unchanged card has separately attributed confirmed readers")
            continue
        opportunities(cid,actor,int(r["sender_step"]),int(r["publication_seq"]),route)
        for reader in confirmed:
            counts[cid,team[actor],team[reader],route]["confirmed_publication_recipient_pairs"]+=1
        for reader in additional:
            counts[cid,team[actor],team[reader],route]["possible_additional_ambiguous_pairs"]+=1
    edge_confirmed=Counter()
    selected=Counter()
    for r in rows(source/"network_edges.csv.gz"):
        if r["self_edge"]=="1":continue
        cid,actor,reader,route=r["case"],r["sender"],r["recipient"],r["route"]
        team=roster[cid]
        require(r["sender_model"]==team[actor] and r["recipient_model"]==team[reader], "Edge attribution mismatch")
        key=(cid,team[actor],team[reader],route)
        edge_confirmed[key]+=int(r["presented"] if route in ("dm","channel") else r["unique_confirmed_publications"])
        if route in ("dm","channel"):
            counts[key]["dm_or_channel_ingress"]+=int(r["ingress"])
            counts[key]["confirmed_publication_recipient_pairs"]+=int(r["presented"])
        if route=="dm":
            selected[key]+=int(r["potential"])
    case_totals=defaultdict(Counter)
    for key,val in counts.items():
        cid,_,_,route=key
        require(val["confirmed_publication_recipient_pairs"]==edge_confirmed[key], "Confirmed reader totals disagree")
        require(val["dm_addressed"]==selected[key], "Addressed DM totals disagree")
        slots=val["publication_recipient_slots"]
        require(0<=val["confirmed_publication_recipient_pairs"]+val["possible_additional_ambiguous_pairs"]<=slots, "Nominal opportunity violated")
        require(val["confirmed_publication_recipient_pairs"]<=val["slots_with_later_receiver_input_after_sender_response"],"Presentation before source decision")
        if route=="dm":
            require(val["confirmed_publication_recipient_pairs"]<=val["dm_or_channel_ingress"]<=val["dm_addressed"],"DM evidence chain")
        case_totals[cid,route].update(val)
    for row in rows(source/"network_cases.csv.gz"):
        cid=row["case"]
        for route in ROUTES:
            tot=case_totals[cid,route]
            n=post_count[cid,route]
            require(n==int(row[route+"_published" if route!="card" else "card_version_changes"]), "Publication total mismatch")
            require(tot["publication_recipient_slots"]==31*n, "Population denominators mismatch")
            require(tot["confirmed_publication_recipient_pairs"]==int(row[route+("_presented" if route in ("dm","channel") else "_confirmed_publication_peer_edges")]), "Case presented count mismatch")
    return counts, subsets, worlds, seeds, expected, roster, role_dm


def rates(counter,route):
    c=counter
    slots=c["publication_recipient_slots"]
    dm=route=="dm"
    observed=c["confirmed_publication_recipient_pairs"]
    return dict(**{k:c[k] for k in FIELDS},
                expected_dm_addresses_uniform_31=slots/31 if dm else None,
                dm_observed_over_uniform_expected=ratio(31*c["dm_addressed"], slots) if dm else None,
                confirmed_per_addressed_dm=ratio(observed,c["dm_addressed"]) if dm else None,
                confirmed_per_nominal_recipient_slot=ratio(observed,slots),
                confirmed_plus_possible_per_nominal_slot=ratio(observed+c["possible_additional_ambiguous_pairs"],slots) if route=="board" else None)


def by_relations(counts,subsets):
    pair_group=defaultdict(Counter); case_rel=defaultdict(Counter)
    for (cid,src,dst,route),data in counts.items():
        group=subsets[cid]
        data["episodes"]=1
        pair_group[group,src,dst,route].update(data)
        case_rel[cid,"same" if src==dst else "cross",route].update(data)
    rel_group=defaultdict(Counter)
    for cid,group in subsets.items():
        for rel in ("same","cross"):
            for route in ROUTES:
                data=case_rel[cid,rel,route]
                data["episodes"]=1
                rel_group[group,rel,route].update(data)
    return pair_group,case_rel,rel_group


def comparison(values,route):
    cs,ss,caddr,saddr,cread,sread=values
    freq=ratio(caddr,caddr+saddr)
    chance=ratio(cs,cs+ss)
    cr=ratio(cread,caddr if route=="dm" else cs)
    sr=ratio(sread,saddr if route=="dm" else ss)
    return [freq if route=="dm" else None, chance if route=="dm" else None,
            freq-chance if route=="dm" and cs>0 and ss>0 and freq is not None and chance is not None else None,
            cr,sr,cr-sr if cr is not None and sr is not None else None]


def compressed(values):
    fields=("publication_recipient_slots","dm_addressed","confirmed_publication_recipient_pairs")
    return [values[rel][k] for k in fields for rel in ("cross","same")]


def contrast_rows(case_rel,subsets,worlds,resamples):
    rng=random.Random(651901)
    groups=defaultdict(list)
    for cid,group in subsets.items(): groups[group].append(cid)
    metrics=("fraction_of_dm_addresses_cross","uniform_expected_fraction_cross",
             "cross_dm_share_minus_uniform_expected","cross_confirmed_rate","same_confirmed_rate","cross_minus_same_confirmed_rate")
    for group,ids in groups.items():
        strata=sorted({worlds[i] for i in ids})
        indexes=[[rng.randrange(len(strata)) for _ in strata] for _ in range(resamples)]
        for route in ROUTES:
            totals=defaultdict(lambda:[0]*6)
            for cid in ids:
                vals=compressed({r:case_rel[cid,r,route] for r in ("cross","same")})
                row=totals[worlds[cid]]
                for i,v in enumerate(vals): row[i]+=v
            vals=[totals[w] for w in strata]
            sums=[sum(col) for col in zip(*vals)]
            points=comparison(sums,route)
            samples=[[] for _ in metrics]
            for draws in indexes:
                v=[vals[j] for j in draws]
                comp=comparison([sum(col) for col in zip(*v)],route)
                for i,x in enumerate(comp):
                    if x is not None: samples[i].append(x)
            for metric,estimate,bootstrap in zip(metrics,points,samples):
                if route!="dm" and metric in metrics[:3]:continue
                bootstrap.sort()
                usable=len(bootstrap)
                low=bootstrap[int(.025*usable)] if usable and len(strata)>=2 else None
                high=bootstrap[min(int(.975*usable),usable-1)] if usable and len(strata)>=2 else None
                yield dict(model_subset=group,route=route,metric=metric,estimate=estimate,
                    bootstrap_low=low,bootstrap_high=high,bootstrap_valid=usable,bootstrap_requested=resamples,
                    unique_world_clusters=len(strata),episodes=len(ids),cross_nominal_slots=sums[0],same_nominal_slots=sums[1],
                    worlds_with_cross_nominal_slots=sum(v[0]>0 for v in vals),
                    worlds_with_same_nominal_slots=sum(v[1]>0 for v in vals),
                    worlds_with_cross_addresses=sum(v[2]>0 for v in vals) if route=="dm" else None,
                    worlds_with_same_addresses=sum(v[3]>0 for v in vals) if route=="dm" else None,
                    cross_addresses=sums[2] if route=="dm" else None,same_addresses=sums[3] if route=="dm" else None,
                    cross_confirmed_pairs=sums[4],same_confirmed_pairs=sums[5])


def write_csv(path,data):
    data=iter(data)
    first=next(data)
    with path.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(first))
        writer.writeheader();writer.writerow(first);writer.writerows(data)


def execute(source,output,resamples=10000):
    counts,subsets,worlds,seeds,expected,roster,role_dm=calculations(source)
    pair_group,case_rel,rel_group=by_relations(counts,subsets)
    output.mkdir(parents=True,exist_ok=True)
    write_csv(output/"roster_sizes.csv",(dict(case=cid,world=worlds[cid],seed=seeds[cid],
        model_subset=subsets[cid],model=model,seats=n) for cid,team in sorted(roster.items())
        for model,n in sorted(Counter(team.values()).items())))
    write_csv(output/"case_model_pairs.csv",(dict(case=cid,world=worlds[cid],seed=seeds[cid],model_subset=subsets[cid],
        sender_model=s,recipient_model=d,route=r,**rates(c,r)) for (cid,s,d,r),c in sorted(counts.items())))
    write_csv(output/"model_pairs.csv",(dict(model_subset=g,sender_model=s,recipient_model=d,route=r,**rates(c,r))
        for (g,s,d,r),c in sorted(pair_group.items())))
    write_csv(output/"relations.csv",(dict(model_subset=g,relationship=v,route=r,**rates(c,r))
        for (g,v,r),c in sorted(rel_group.items())))
    write_csv(output/"case_relations.csv",(dict(case=cid,world=worlds[cid],seed=seeds[cid],model_subset=subsets[cid],relationship=v,route=r,**rates(c,r))
        for (cid,v,r),c in sorted(case_rel.items())))
    write_csv(output/"contrasts.csv",contrast_rows(case_rel,subsets,worlds,resamples))
    for cid in subsets:
        role_dm.verify_case(cid,{r:case_rel[cid,r,"dm"] for r in ("cross","same")})
    dm_role_summary=role_dm.write(output,resamples)
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    inputs=("workers.csv.gz","decisions.csv.gz","network_edges.csv.gz","network_posts.csv.gz","network_publications.csv.gz","network_cases.csv.gz","summary.json")
    summary=dict(episodes=len(subsets),workers=expected["workers"],model_subsets=sorted(set(subsets.values())),
        dm_target_job=dm_role_summary,manifest_sha256=expected["manifest_sha256"],input_files_sha256={k:sha(source/k) for k in inputs},
        method={"opportunity":"Each accepted communication or changed card contributes 31 available directed sender-to-recipient slots, apportioned by each episode's observed roster, excluding the writer. Unchanged card writes and initial/unresolved versions create no new publication.",
                "dm":"One recipient was freely selected per accepted DM. Uniform expected = available seats of the destination model / 31 summed across actual sends. Observed/expected normalizes installed model quotas and observed source output. Receipt fraction uses actually addressed DMs as denominator.",
                "other_routes":"Team chat, board and card: distinct confirmed publication-recipient pairs divided by nominal slots. Channel presentation requires a rendered event; board requires unique publication matching; card requires an inspect receipt in the reader's following model input. Self reads and cached repeated views excluded.",
                "ambiguity":"An ambiguous board presentation contributes no confirmed pair. Additional possible distinct pairs exclude confirmed pairs. Their sum bounds attributable observations with at least one matched source and may count mutually exclusive origins. Fully unmatched displays are reported in the source network-case tables.",
                "later_inputs":"Alternative availability counts require a subsequent logged recipient input after the sender model response, or after its tool receipt. These two clocks bound potential future reading opportunities; they do not establish that a particular receiver could have processed a hypothetical message.",
                "contrast":"Ratios pool underlying counts. Conditional presentation contrasts compare cross vs same addressed DMs, or cross vs same nominal slots for other routes. World-cluster bootstrap retains all seeds, seats and sends; blank cells denote zero support. Pure groups have no cross-model opportunity.",
                "limitations":"A uniform random address is a descriptive reference. Agents choose roles rather than model labels; target jobs, timing, participation and publication volume can explain observed mixing. Recipient model was not independently intervened on for each message."})
    temp=output/"summary.tmp"
    temp.write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n")
    temp.replace(output/"summary.json")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=BASE/"analysis_native")
    p.add_argument("--output",type=Path,default=BASE/"mixing")
    p.add_argument("--resamples",type=int,default=10000)
    a=p.parse_args()
    require(a.resamples>=0,"Nonnegative number of resamples required")
    execute(a.source,a.output,a.resamples)
