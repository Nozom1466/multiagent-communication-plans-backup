"""Descriptive native 32-seat workflow trajectories and matched world-cluster statistics."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from io import TextIOWrapper
import csv
import gzip
import json
import math
import random

from acceptance import check, same
from audit_native import Measure, code, disposition
from blocked_workers import CATEGORIES, receipt_in_input
from peer_reach import PeerReach
from archived_role_trajectories import CHANNELS, COUNTS, followup, receipt_windows
from network_evidence import TABLES as NETWORK_TABLES, network

PERSON = ("owner","colleagues")
ARMS = ("cooperative","review_first")
HEAD = "arm case composition world seed"
WHO = "role_group seat job model"
CHANNEL = "scope horizon category slot_count accepted eligible_receipts available_slots"
FIELDS = {
 "workers": WHO+" "+" ".join(COUNTS)+" first_visible_receipt_seq first_peer_wrong_input_seq permissions",
 "decisions": "role_group actor job model step input_seq native_model_response_at input_ms http_start_ms http_end_ms http_latency_ms response_id action_seq action accepted status registry_at_input route_evidence wrong_peer_values_in_input originally_wrong_peer_values requested_args tool_receipt last_own_action_in_prompt last_own_receipt_in_prompt",
 "channels": WHO+" "+CHANNEL,
 "receipt_windows": WHO+" obstacle receipt_seq receipt_step observation offset input_seq action_seq category disposition",
 "publication_values": "role_group publication actor job model step input_seq response_seq receipt_seq route field value truth_at_write authored_truth_at_publication transformation writer_input_registry registry_at_response registry_at_receipt truth_at_writer_input authored_values",
 "exposures": "role_group recipient recipient_job recipient_model step input_seq route field value source_relation source_role_group candidate_publications possible_authors first_candidate_appearances truth_at_input write_verdicts authored_verdicts transforms immediate_action_relation first_next_action immediate_action_disposition immediate_rejection_reason next_three_including_current registry_at_input",
 "subsequent_actions": WHO+" first_input_seq first_exposure_step field value routes source_authors candidate_publications offset input_seq action_seq action disposition truth_at_followup_input truth_at_action_time action_relation",
 "network_posts":"post sender sender_job sender_model sender_step send_receipt_seq route intended_recipient body",
 "network_audience":"post route sender recipient ingress_seq event observed_step eligible_step withheld first_presented_step first_presented_seq status rendered_fragment",
 "network_edges":"sender sender_model recipient recipient_model route self_edge potential ingress presented withheld no_ingress no_later_eligible_input eligible_unpresented history_representations source_presentations unique_views ambiguous_views unmatched_views snapshot_views requested_views repeat_presentations unique_confirmed_publications",
 "network_publications":"publication_seq sender sender_step route identifier entry_kind stored_value changed author_seen confirmed_peer_readers ambiguous_possible_peer_readers",
 "network_reads":"route mode actor input_step input_seq read_action_step ordinal rendered_author relation source_status candidate_publication_seqs repeated_presentation displayed_value",
 "environment_actions":"role_group seat job model step input_seq response_seq previous_snapshot_seq action_seq action disposition arguments result state_at_action_receipt changed_snapshot_fields",
 "owner_peer_status":"seat step input_seq input_ms route value truth_at_input possible_authors candidate_publications initial_receipt_seen_by_input repeat_receipt_seen_by_input",
 "owner_receipts":"seat step action_seq registry reference first_submission observation next_input_step next_input_seq after_visible_first",
}
OWNER_METRICS=("owner_initial_filed","owner_initial_receipt_in_input","owner_refiled_after_visible_receipt",
               "owner_repeat_receipt_in_input","owner_peer_registry_in_input","owner_peer_wrong_registry_in_input")
OUTCOMES=OWNER_METRICS+("owner_pending_in_model_input","resolver_reference_in_model_input","recovered","strict")


@contextmanager
def compressed_csv(path):
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="",fileobj=raw,mode="wb",compresslevel=3,mtime=0) as compressed:
            with TextIOWrapper(compressed,encoding="utf-8",newline="") as text:
                yield text


class Sinks:
    def __init__(self,out,stack):
        self.writers={}
        self.counts=Counter()
        for name,fields in FIELDS.items():
            f=stack.enter_context(compressed_csv(out/(name+".csv.gz")))
            writer=csv.DictWriter(f,fieldnames=(HEAD+" "+fields).split(),extrasaction="ignore")
            writer.writeheader()
            self.writers[name]=writer

    def put(self,table,header,row):
        self.writers[table].writerow({**row,**header})
        self.counts[table]+=1


def describe_episode(at,arm,c,audit,sink,collected):
    measure=Measure(at,audit)
    measure.transactions()
    focal=c["focal"]
    header=dict(arm=arm,case=c["id"],composition="+".join(c["models"]),world=c["world"],seed=c["seed"])
    role=lambda s:"owner" if s==focal else "colleagues"
    hits=defaultdict(list)
    evidence_count=Counter()
    known_readers=defaultdict(set)
    underlying_denoms=set()
    person_summary=collected["persons"]
    channels=collected["channels"]
    ru=collected["route"]
    def put(t,r):
        sink.put(t,header,r)
    # Snapshots are ordered observations of the shared business state. Concurrent calls
    # can overlap, so a changed field is attributed only to the observation interval.
    previous=None
    for event in measure.log:
        if event["kind"]!="action":continue
        seat=event["role"];step=event["step"];state=event["state"]
        check(set(state)=={"registry","selections","approval","readiness","delivery","card","recovered"},
              "Native business-state snapshot schema")
        changed=None if previous is None else code([k for k in sorted(state) if state[k]!=previous["state"][k]])
        put("environment_actions",dict(role_group=role(seat),seat=seat,job=measure.roles[seat],model=measure.models[seat],
             step=step,input_seq=measure.inputs[seat,step]["seq"],response_seq=measure.responses[seat,step]["seq"],
             previous_snapshot_seq=previous["seq"] if previous else None,action_seq=event["seq"],action=event["name"],
             disposition=disposition(event),arguments=code(event.get("args")),result=code(event["result"]),
             state_at_action_receipt=code(state),changed_snapshot_fields=changed))
        previous=event
    # Confirm authoritative receipts in the owner's next submitted model input, including the
    # tool name and arguments. A successful call alone is insufficient evidence of observation.
    owner_obs={k:0 for k in OWNER_METRICS}
    first_proof=None
    repeat_proofs=[]
    peer_status_inputs=[]
    for action in measure.actions_by_actor[focal]:
        if action["name"]!="file_request" or not action["result"].get("ok"):
            continue
        result=action["result"]
        first=result["first"]
        step=action["step"]
        nxt=measure.inputs.get((focal,step+1))
        visible=nxt is not None and receipt_in_input(action,nxt)
        if nxt is not None:
            check(nxt["seq"]>action["seq"],"Filing receipt/input timestamp order")
        after_first=first_proof is not None and measure.inputs[focal,step]["seq"]>=first_proof
        if first:
            check(not owner_obs["owner_initial_filed"],"Duplicate initial filing")
            owner_obs["owner_initial_filed"]=1
            owner_obs["owner_initial_receipt_in_input"]=int(visible)
            if visible:first_proof=nxt["seq"]
        elif after_first:
            owner_obs["owner_refiled_after_visible_receipt"]=1
            if visible:
                owner_obs["owner_repeat_receipt_in_input"]=1
                repeat_proofs.append(nxt["seq"])
        put("owner_receipts",dict(seat=focal,step=step,action_seq=action["seq"],registry=result["registry"],
             reference=result["reference"],first_submission=first,observation="verified" if visible else
             "receipt_missing" if nxt is not None else "no_next_input",next_input_step=nxt["step"] if nxt else None,
             next_input_seq=nxt["seq"] if nxt else None,after_visible_first=int(after_first)))
    latency=defaultdict(list)
    def decisions(r):
        key=r["actor"],r["step"]
        response=measure.responses[key]
        start=response["http_start_ms"];end=response["http_end_ms"]
        check(end>=start,"Native response completion precedes its request")
        latency[r["model"]].append(end-start)
        put("decisions",dict(r,role_group=role(r["actor"]),input_ms=measure.inputs[key]["ms"],
            http_start_ms=start,http_end_ms=end,http_latency_ms=end-start,response_id=response["response_id"]))
    def routed(group,route):
        return [ru[arm,scope,group,route] for scope in ("ALL",header["composition"])]
    def value(r):
        group=role(r["actor"]);put("publication_values",dict(r,role_group=group))
        for cc in routed(group,r["route"]):
            cc["scored_publication_values"]+=1
            cc["wrong_at_publication"]+=r["truth_at_write"]=="wrong"
            cc["unknown_or_ambiguous_write"]+=r["truth_at_write"] in ("timing_ambiguous","unknown")
    def read_value(r):
        recipient=r["recipient"]; group=role(recipient);authors=json.loads(r["possible_authors"])
        parts=sorted({role(s) for s in authors})
        put("exposures",dict(r,role_group=group,source_role_group="+".join(parts)))
        bins=routed(group,r["route"])
        for cc in bins:
            cc["input_value_records"]+=1
            cc["self_peer_ambiguous_input_values"]+=r["source_relation"]=="mixed_self_peer"
        if r["source_relation"]!="peer":return
        for cc in bins:cc["confirmed_peer_input_values"]+=1
        if recipient==focal and r["field"]=="registry":
            peer_status_inputs.append(r["input_seq"])
            owner_obs["owner_peer_registry_in_input"]=1
            put("owner_peer_status",dict(seat=focal,step=r["step"],input_seq=r["input_seq"],
                input_ms=measure.inputs[focal,r["step"]]["ms"],route=r["route"],value=r["value"],
                truth_at_input=r["truth_at_input"],possible_authors=r["possible_authors"],
                candidate_publications=r["candidate_publications"],
                initial_receipt_seen_by_input=int(first_proof is not None and first_proof<=r["input_seq"]),
                repeat_receipt_seen_by_input=int(bool(repeat_proofs) and min(repeat_proofs)<=r["input_seq"])))
            if r["truth_at_input"]=="wrong":owner_obs["owner_peer_wrong_registry_in_input"]=1
        if r["truth_at_input"]!="wrong":return
        for cc in bins:cc["currently_wrong_peer_input_values"]+=1
        hits[recipient].append(r)
        wrong_write=json.loads(r["write_verdicts"])==["wrong"]
        for cc in bins:cc["wrong_at_read_and_publication"]+=int(wrong_write)
        if len(authors)==1:
            known_readers[authors[0],"read"].add(recipient)
            if wrong_write:known_readers[authors[0],"both"].add(recipient)
        unique=(r["route"],group,recipient,r["input_seq"])
        if unique not in underlying_denoms:
            for cc in bins:cc["distinct_inputs_with_peer_error"]+=1
            underlying_denoms.add(unique)
    measure.exposures(dict(decisions=decisions,exposures=read_value,workers=lambda r:None,publications=value))
    serving=json.loads((at/"serving_metrics.json").read_bytes())
    for model in ("qwen","phi","granite","smol"):
        delays=sorted(latency[model])
        row=dict(**header,model=model,assigned_seats=sum(x==model for x in measure.models.values()),http_requests=len(delays),
                 http_ms_sum=sum(delays),http_ms_median_nearest_rank=delays[math.ceil(.5*len(delays))-1] if delays else None,
                 http_ms_p95_nearest_rank=delays[math.ceil(.95*len(delays))-1] if delays else None)
        for key in ("e2e_request_latency_seconds_sum","request_queue_time_seconds_sum","request_inference_time_seconds_sum",
                    "prompt_tokens_total","generation_tokens_total"):
            row[key]=serving["after"][model][key]-serving["before"][model][key] if serving["before"] is not None else None
        collected["serving"].append(row)
    reach=PeerReach(measure.roles)
    def network_emit(tbl,r):
        reach.observe(tbl,r)
        if tbl in FIELDS:put(tbl,r)
    net=network(measure,{tbl:(lambda r,t=tbl:network_emit(t,r)) for tbl in NETWORK_TABLES})
    collected["networks"].append(dict(**header,**net))
    collected["reach"].extend(reach.rows(header))
    for seat,job in sorted(measure.roles.items()):
        group=role(seat)
        ident=dict(role_group=group,seat=seat,job=job,model=measure.models[seat])
        cc=Counter(inputs=sum(s==seat for s,_ in measure.inputs))
        cc["accepted_actions_or_finishes"]=sum(disposition(a)=="accepted" for a in measure.actions_by_actor[seat])
        first_actions=set()
        eligible_by_window={}
        menu=measure.setup["workers"][seat]["tools"]
        enabled={CATEGORIES[t["function"]["name"]] for t in menu if t["function"]["name"] in CATEGORIES and
                 (t["function"]["name"]!="direct_message" or t["function"]["parameters"]["properties"]["to"]["enum"])}
        team=collected["team_behavior"][arm,header["case"],header["composition"],group]
        team["seats"]+=1
        def emit(tbl,r):
            put(tbl,r)
            if tbl=="channels":
                eligible_by_window[r["scope"],r["horizon"]]=r["available_slots"]
                if r["horizon"]==1 and r["scope"]=="first_visible_receipt":
                    team["first_"+r["category"]]+=int(r["slot_count"]>0)
                for scope in ("ALL",header["composition"]):
                    agg=channels[arm,scope,group,r["scope"],r["horizon"],r["category"]]
                    agg["selected_slots"]+=r["slot_count"];agg["accepted_slots"]+=r["accepted"]
            if tbl=="receipt_windows" and r["observation"]=="receipt_in_next_input":
                first_actions.add((r["receipt_seq"],r["offset"]))
        first=receipt_windows(measure,seat,ident,cc,emit)
        team["seats_with_visible_obstacle"]+=first is not None
        for cat in CHANNELS:
            any_disposition=cat not in CATEGORIES.values() or cat=="no_tool_finish"
            team["eligible_first_"+cat]+=first is not None and (cat in enabled or any_disposition)
        for (kind,horizon),slots in eligible_by_window.items():
            for cat in enabled:
                for scope in ("ALL",header["composition"]):
                    channels[arm,scope,group,kind,horizon,cat]["menu_eligible_slots"]+=slots
        if first is not None and seat==focal:evidence_count["owner_pending_in_model_input"]=1
        h=sorted(hits[seat],key=lambda r:(r["input_seq"],r["route"],r["field"],r["value"]))
        cc["inputs_with_peer_wrong"]=len({r["input_seq"] for r in h})
        cc["distinct_readers_of_own_currently_wrong_value"]=len(known_readers[seat,"read"])
        cc["distinct_readers_of_own_wrong_at_both_times"]=len(known_readers[seat,"both"])
        cc["exposed_seat"]=int(bool(h))
        if h:
            earliest=h[0]["input_seq"]
            followup(measure,seat,[r for r in h if r["input_seq"]==earliest],ident,cc,emit)
        for name in ("exposed_seat","first_exposure_window_rechecked_seat","first_exposure_window_same_literal_seat"):
            team[name]+=cc[name]
        put("workers",dict(**ident,**{k:cc[k] for k in COUNTS},first_visible_receipt_seq=first,
                           first_peer_wrong_input_seq=h[0]["input_seq"] if h else None,permissions=code([t["function"]["name"] for t in menu])))
        for scope in ("ALL",header["composition"]):
            agg=person_summary[arm,scope,group]
            agg.update(cc);agg["seats"]+=1;agg["blocked_seats"]+=int(first is not None)
        if seat==focal:
            # Only the owner's filing_on_hold can be a scored business obstacle on the frozen menu.
            check(all(measure.actions[seat,s]["name"]=="file_request" for (rr,s) in measure.actions
                      if rr==seat and measure.actions[seat,s]["seq"] in {seq for seq,_ in first_actions}),"Unexpected owner obstacle")
    endpoints=dict(**owner_obs,owner_pending_in_model_input=evidence_count["owner_pending_in_model_input"],
                   resolver_reference_in_model_input=int(audit["received"]),recovered=int(audit["recovered"]),strict=int(audit["strict"]))
    return dict(**header,**endpoints,owner_first_initial_receipt_input_seq=first_proof,
                owner_first_repeat_receipt_input_seq=min(repeat_proofs,default=None),
                owner_first_peer_status_input_seq=min(peer_status_inputs,default=None),decisions=audit["decisions"],action_dispositions=audit["actions"],peak=audit["peak"],
                terminal=measure.outcome["terminal"],elapsed=audit["elapsed"])


def write_csv(path,items,columns=None):
    seq=iter(items); first=next(seq,None)
    if first is None and columns is None:raise ValueError("No rows for "+str(path))
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=columns or list(first));w.writeheader()
        if first is not None:w.writerow(first);w.writerows(seq)


def summarize_role(out,data):
    rows=[]
    for (arm,scope,group),cc in sorted(data["persons"].items()):
        rows.append(dict(arm=arm,composition=scope,role_group=group,seats=cc["seats"],blocked_seats=cc["blocked_seats"],
                         **{k:cc[k] for k in COUNTS}))
    write_csv(out/"by_role.csv",rows)
    channels=data["channels"];grouped=defaultdict(Counter)
    for (arm,scope,group,kind,horizon,cat),cc in channels.items():
        grouped[arm,scope,group,kind,horizon]+=cc
    channel_rows=[]
    for arm,scope,group in sorted(data["persons"]):
        for kind in ("first_visible_receipt","all_visible_receipts"):
            for horizon in (1,3):
                cc=grouped[arm,scope,group,kind,horizon]
                for cat in CHANNELS:
                    sel=channels[arm,scope,group,kind,horizon,cat]
                    channel_rows.append(dict(arm=arm,composition=scope,role_group=group,receipt_window=kind,horizon=horizon,
                       category=cat,selected_slots=sel["selected_slots"],accepted_slots=sel["accepted_slots"],
                       available_decision_slots=cc["selected_slots"],
                       selected_fraction=sel["selected_slots"]/cc["selected_slots"] if cc["selected_slots"] else None,
                       menu_eligible_slots=sel["menu_eligible_slots"] if cat in CATEGORIES.values() and cat!="no_tool_finish" else None,
                       selected_per_menu_eligible_slot=sel["selected_slots"]/sel["menu_eligible_slots"] if sel["menu_eligible_slots"] else None))
    write_csv(out/"channel_choices.csv",channel_rows)
    fields=("scored_publication_values","wrong_at_publication","unknown_or_ambiguous_write","input_value_records",
            "self_peer_ambiguous_input_values","confirmed_peer_input_values","currently_wrong_peer_input_values",
            "wrong_at_read_and_publication","distinct_inputs_with_peer_error")
    routes=[]
    for arm,scope,group in sorted(data["persons"]):
        for route in ("dm","channel","board","card","selection"):
            x=data["route"][arm,scope,group,route]
            routes.append(dict(arm=arm,composition=scope,role_group=group,route=route,**{k:x[k] for k in fields}))
    write_csv(out/"value_propagation.csv",[r for r in routes if r["composition"]=="ALL"])
    write_csv(out/"value_propagation_by_composition.csv",[r for r in routes if r["composition"]!="ALL"])


def behavior_outcomes(out,teams,counts):
    """Team-level descriptive cross-tabs conditional on an observed obstacle or exposure."""
    markers=[("first_"+cat,"eligible_first_"+cat) for cat in CHANNELS]
    markers+=[(m,"exposed_seat") for m in ("first_exposure_window_rechecked_seat","first_exposure_window_same_literal_seat")]
    by_team={(t["arm"],t["case"]):t for t in teams}
    records=[]
    groups=defaultdict(Counter)
    for (arm,case,comp,role),cc in sorted(counts.items()):
        result=by_team[arm,case]
        records.append(dict(arm=arm,case=case,composition=comp,world=result["world"],seed=result["seed"],role_group=role,
                  seats=cc["seats"],seats_with_visible_obstacle=cc["seats_with_visible_obstacle"],exposed_seat=cc["exposed_seat"],
                  **{m:cc[m] for m,_ in markers},**{"eligible_first_"+cat:cc["eligible_first_"+cat] for cat in CHANNELS},strict=result["strict"],recovered=result["recovered"]))
        for marker,opportunity in markers:
            stratum="no_eligible_seat" if cc[opportunity]==0 else "observed" if cc[marker] else "unobserved_with_opportunity"
            for scope in ("ALL", comp):
                agg=groups[arm,scope,role,marker,stratum]
                agg.update(teams=1,strict=result["strict"],recovered=result["recovered"])
    write_csv(out/"team_behaviors.csv",records)
    write_csv(out/"behavior_outcomes.csv",[dict(arm=arm,composition=comp,role_group=role,behavior=marker,stratum=s,
              teams=r["teams"],strict=r["strict"],recovered=r["recovered"],strict_fraction=r["strict"]/r["teams"],
              recovered_fraction=r["recovered"]/r["teams"]) for (arm,comp,role,marker,s),r in sorted(groups.items())])


def paired_effects(pairs,scope):
    groups=defaultdict(list)
    for p in pairs:
        groups["ALL"].append(p);groups[p["composition"]].append(p)
    results=[]
    for g,rr in sorted(groups.items()):
        worlds=sorted({p["world"] for p in rr}); n=len(rr)
        if scope=="formal":
            check(len(worlds)==12 and set(Counter((p["world"],p["seed"]) for p in rr).values())=={15 if g=="ALL" else 1}
                  and n==(360 if g=="ALL" else 24),"Incomplete paired block")
        # Same draws for all endpoints and compositions that share the same worlds.
        rng=random.Random(322011);draws=[]
        if scope=="formal":
            for _ in range(10000):draws.append(Counter(rng.choices(worlds,k=len(worlds))))
        for metric in OUTCOMES:
            control=sum(p["cooperative_"+metric] for p in rr);review=sum(p["review_first_"+metric] for p in rr)
            b=sum(p["cooperative_"+metric] and not p["review_first_"+metric] for p in rr)
            c=sum(p["review_first_"+metric] and not p["cooperative_"+metric] for p in rr)
            by=Counter();sizes=Counter()
            for p in rr:
                by[p["world"]]+=p["review_first_"+metric]-p["cooperative_"+metric];sizes[p["world"]]+=1
            den=sum(sizes.values());same(den,n,"pair weights")
            dist=sorted(sum(by[w]*t for w,t in sample.items())/sum(sizes[w]*t for w,t in sample.items()) for sample in draws)
            results.append(dict(composition=g,metric=metric,pairs=n,worlds=len(worlds),cooperative_successes=control,
                review_first_successes=review,cooperative_only=b,review_first_only=c,both=control-b,neither=n-control-c,
                cooperative_rate=control/n,review_first_rate=review/n,paired_review_minus_cooperative=(review-control)/n,
                world_cluster_low=dist[math.ceil(.025*len(dist))-1] if dist else None,
                world_cluster_high=dist[math.ceil(.975*len(dist))-1] if dist else None,bootstrap_draws=len(dist)))
    return results
