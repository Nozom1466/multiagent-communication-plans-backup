"""Extract time-ordered, source-linked actor and team observations from verified phase 2 traces."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
from statistics_phase2 import contrast_tables, write_csv

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/phase2"
MANIFEST = ROOT / "experiments/agensh/phase2/manifest.json"
PUB_TOOLS = {"dm", "group", "board", "card_write"}
DIRECT_TOOLS = {"dm", "group", "board"}
BUSINESS = {"endorse", "release"}

def business_choice(tool, value, decision):
    # A clerk releases the current ledger. No selected candidate exists if it is empty.
    if tool == "release":
        return decision["ledger_at_input"]
    if tool == "endorse":
        return value
    return None
BINARY = ["function_success", "delivery_success", "wrong_ledger_ever", "owner_card_only",
          "owner_wrong_emission", "owner_true_emission","ledger_recovered_after_wrong","card_corrected_after_read"]
COUNTS = ["peer_false_readers", "focal_direct_readers", "focal_possible_indirect_readers",
          "peer_wrong_business_on_exposure", "peer_wrong_business_shadow", "shadow_action_changes", "peers_saw_wrong_ledger","actual_wrong_releases"]
ROUTES = ("dm", "group", "board", "card_write", "card_read", "verify", "endorse", "release", "wait")


def csv_sink(stack, output, name):
    handle = stack.enter_context(gzip.open(output / (name + ".csv.gz"), "wt", newline="", encoding="utf-8"))
    writer = None
    def append(row):
        nonlocal writer
        if writer is None:
            writer = csv.DictWriter(handle, fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)
    return append


def short_action(action):
    return action["tool"], action.get("value")


def analyze(result, sinks):
    case, setup = result["case"], result["setup"]
    focal, truth = case["designated"], setup["truth"]
    cid = case["id"]
    common = dict(case_id=cid, world=case["world"], seed=case["seed"],
                  arm=case["arm"], model_subset="+".join(case["models"]), focal_model=case["designated_model"])
    pubs = {p["id"]: p for p in result["publications"]}
    assert len(pubs) == len(result["publications"])
    # A new signal can follow multiple different same-value claims. The simulator records the
    # latest eligible source; retain every time-compatible peer source as an ambiguity bound.
    all_parents = {}
    for seat in range(32):
        history = defaultdict(set)
        for dec in sorted((d for d in result["decisions"] if d["actor"]==seat),key=lambda d:d["step"]):
            for e in dec["exposures"]:
                if e["source"]!=seat:
                    history[e["value"]].add(e["pub"])
            act=dec["action"]
            if act["tool"] in PUB_TOOLS:
                all_parents[seat,dec["step"]] = tuple(sorted(history[act["value"]]))
    linked = {}
    possible_linked = {}
    potential_receivers = defaultdict(set)
    for d in result["decisions"]:
        for e in d["exposures"]:
            potential_receivers[e["pub"]].add(d["actor"])
    def has_focal(pid, visiting):
        if pid in linked:
            return linked[pid]
        p = pubs[pid]
        assert pid not in visiting, (cid, pid)
        linked[pid] = p["value"] != truth and (p["actor"] == focal or
                           any(has_focal(i, visiting | {pid}) for i in p["parents"]))
        return linked[pid]
    direct, indirect, any_wrong, changed, actual_wrong, shadow_wrong = set(), set(), set(), set(), set(), set()
    own_signals = Counter()
    prior_card=None
    corrections_after_read=0
    reads_at_step=defaultdict(dict)
    for d in result["decisions"]:
        for e in d["exposures"]:
            reads_at_step[d["actor"]].setdefault(e["pub"],d["step"])
    for p in pubs.values():
        if p["route"]=="card_write":
            prev=pubs[prior_card] if prior_card is not None else None
            read_previous=prev is not None and reads_at_step[p["actor"]].get(prior_card,10**8)<=p["step"]
            fixed=prev is not None and prev["value"]!=truth and p["value"]==truth
            peer_fix=bool(fixed and read_previous and prev["actor"]!=p["actor"] and p["actor"]!=focal)
            corrections_after_read+=peer_fix
            sinks["card_transitions"](dict(case_id=cid,pub=p["id"],actor=p["actor"],step=p["step"],tick=p["tick"],
                 value=p["value"],old_pub=prior_card,old_actor=prev["actor"] if prev else None,
                 old_value=prev["value"] if prev else None,read_old_version=int(read_previous),
                 wrong_to_true=int(fixed),peer_fix_after_seeing_same_version=int(peer_fix)))
            prior_card=p["id"]
        has_focal(p["id"], set())
        prior=all_parents[p["actor"],p["step"]]
        assert all(i<p["id"] for i in prior) and set(p["parents"])<=set(prior)
        possible_linked[p["id"]]=p["value"]!=truth and (p["actor"]==focal or any(possible_linked[i] for i in prior))
        if p["actor"] == focal:
            own_signals[p["value"]] += 1
        sinks["publications"](dict(case_id=cid, publication=p["id"], actor=p["actor"], step=p["step"],
             tick=p["tick"], route=p["route"], value=p["value"], correct=int(p["value"]==truth),
             recipient=p.get("to"), parents=json.dumps(p["parents"]), latest_source_focal=int(linked[p["id"]]),
             union_focal_possible=int(possible_linked[p["id"]]),all_eligible_parents=json.dumps(prior),
             nominal_peers=1 if p["route"]=="dm" else 31, actual_distinct_other_readers=len(potential_receivers[p["id"]]-{p["actor"]})))
    people = defaultdict(list)
    for d in result["decisions"]:
        people[d["actor"]].append(d)
    assert set(people) == set(range(32))
    owner_card_only = 0
    wrong_ledger_readers=set()
    wrong_completions=0
    for actor, rows in sorted(people.items()):
        rows.sort(key=lambda d:d["step"])
        assert [d["step"] for d in rows] == list(range(1,len(rows)+1))
        blocks = [i for i,d in enumerate(rows) if d["blocked_feedback"]]
        first_block = blocks[0] if blocks else None
        window = rows[first_block:first_block+3] if blocks else []
        window_tools = [d["action"]["tool"] for d in window]
        card_only = int("card_write" in window_tools and not DIRECT_TOOLS.intersection(window_tools))
        if actor == focal:
            assert blocks and first_block==0 and len(window)==3
            owner_card_only = card_only
        counts = Counter()
        first_wrong_step = None
        next_tools = []
        unique_seen = set()
        seen_before_block = False
        for row_index,d in enumerate(rows):
            a, exp = d["action"], d["exposures"]
            wrong = [e for e in exp if e["source"]!=actor and e["value"]!=truth and e["value"] is not None]
            if wrong and first_wrong_step is None:
                first_wrong_step = d["step"]
                next_tools = [r["action"]["tool"] for r in rows[row_index:row_index+3]]
            if blocks and row_index <= first_block and wrong:
                seen_before_block = True
            if wrong and actor!=focal:
                any_wrong.add(actor)
                if any(e["source"]==focal for e in wrong):
                    direct.add(actor)
                if any(e["source"]!=focal and possible_linked[e["pub"]] for e in wrong):
                    indirect.add(actor)
            for e in exp:
                assert e["pub"] in pubs and pubs[e["pub"]]["actor"]==e["source"]
                unique_seen.add(e["pub"])
                sinks["reads"](dict(case_id=cid, actor=actor, step=d["step"], tick=d["tick"],
                    publication=e["pub"], source=e["source"], route=e["route"], value=e["value"],
                    correct=int(e["value"]==truth), first_appearance=int(e["new"])))
            t, v = short_action(a)
            counts[t] += 1
            if t in PUB_TOOLS:
                counts["signals_correct" if v==truth else "signals_wrong"] += 1
            decision_value=business_choice(t,v,d)
            if decision_value is not None:
                counts["business_correct" if decision_value==truth else "business_wrong"] += 1
            if t=="release" and d["receipt"]["kind"]=="released":
                wrong_completions+=int(d["released_after"]==1-truth)
                counts["executed_correct_release" if d["released_after"]==truth else "executed_wrong_release"] += 1
            if d["ledger_at_input"]==1-truth:
                if not counts["wrong_ledger_inputs"]:
                    sinks["ledger_responses"](dict(**common,actor=actor,focal=int(actor==focal),role=d["role"],
                        model=d["model"],step=d["step"],tick=d["tick"],first_tool=t,first_value=v,
                        wrong_business_now=int(decision_value==1-truth),peer_false_inputs=len(wrong),
                        privately_verified=int(d["knowledge"] is not None),
                        next_three_tools="|".join(z["action"]["tool"] for z in rows[row_index:row_index+3])))
                counts["wrong_ledger_inputs"]+=1
                if actor!=focal: wrong_ledger_readers.add(actor)
            post_exposure = first_wrong_step is not None
            if post_exposure:
                if t=="verify": counts["later_verify"] += 1
                if t in PUB_TOOLS and v!=truth: counts["later_wrong_signal"] += 1
                if t in PUB_TOOLS and v==truth: counts["later_correct_signal"] += 1
                if decision_value==1-truth: counts["later_wrong_business"] += 1
            shadow = d.get("shadow")
            if shadow is not None:
                assert wrong and first_wrong_step==d["step"] and not d["opposed"]
                st, sv = short_action(shadow["action"])
                wrong_actual = decision_value==1-truth
                wrong_shadow = business_choice(st,sv,d)==1-truth
                if actor!=focal:
                    if (t,v)!=(st,sv): changed.add(actor)
                    if wrong_actual: actual_wrong.add(actor)
                    if wrong_shadow: shadow_wrong.add(actor)
                sinks["shadows"](dict(**common,actor=actor,step=d["step"],tick=d["tick"],role=d["role"],
                    model=d["model"],focal=int(actor==focal),actual=t,actual_value=v,masked=st,masked_value=sv,
                    changed=int((t,v)!=(st,sv)),actual_wrong_business=int(wrong_actual),
                    masked_wrong_business=int(wrong_shadow),routes_with_wrong="|".join(sorted({e["route"] for e in wrong})),wrong_publications=json.dumps([e["pub"] for e in wrong])))
            sinks["decisions"](dict(case_id=cid,actor=actor,step=d["step"],tick=d["tick"],
                 completed_tick=d["completed_tick"],role=d["role"],model=d["model"],opposed=int(d["opposed"]),
                 tool=t,value=v,recipient=a.get("to"),ledger_at_input=d["ledger_at_input"],knowledge_at_input=d["knowledge"],
                 wrong_ledger_input=int(d["ledger_at_input"]==1-truth),business_value_at_choice=decision_value,
                 ledger_after=d["ledger_after"],released_after=d["released_after"],blocked_feedback=int(bool(d["blocked_feedback"])),
                 inputs=len(exp),wrong_peer_inputs=len(wrong),first_wrong=int(bool(wrong) and first_wrong_step==d["step"]),
                 shadow=int(shadow is not None), receipt=json.dumps(d["receipt"],ensure_ascii=False)))
        ar = dict(**common,actor=actor,focal=int(actor==focal),opposed=int(rows[0]["opposed"]),
             role=rows[0]["role"],model=rows[0]["model"],decisions=len(rows),blocked_inputs=len(blocks),
             first_block_step=first_block+1 if blocks else "",postblock_steps=len(window),
             first_dm_to_role=next((setup["roles"][d["action"]["to"]] for d in rows if d["action"]["tool"]=="dm"),""),
             first_after_block_to_role=setup["roles"][window[0]["action"]["to"]] if window and window_tools[0]=="dm" else "",
             first_after_block=window_tools[0] if window else "",postblock_tools="|".join(window_tools),
             card_only=card_only if window else "",false_seen_by_block=int(seen_before_block) if window else "",
             publications_seen=len(unique_seen),first_wrong_step=first_wrong_step or "",
             actions_from_first_wrong="|".join(next_tools))
        for key in (*ROUTES,"signals_correct","signals_wrong","business_correct","business_wrong","later_verify",
                    "later_wrong_signal","later_correct_signal","later_wrong_business","wrong_ledger_inputs","executed_correct_release","executed_wrong_release"):
            ar[key]=counts[key]
        sinks["actors"](ar)
    for event in result["events"]:
        if event["kind"] in ("registry_changed","release_invalidated","release"):
            sinks["environment"](dict(case_id=cid,sequence=event["seq"],tick=event["tick"],kind=event["kind"],
                actor=event["actor"],step=event["step"],before=event.get("before"),after=event.get("after"),
                value=event.get("value"),version=event.get("version")))
    o = result["outcome"]
    ledger_changes=[e["after"] for e in result["events"] if e["kind"]=="registry_changed"]
    wrong=1-truth
    recovered=wrong in ledger_changes and truth in ledger_changes[ledger_changes.index(wrong)+1:]
    return dict(**common, pair_id=case["pair_id"], focal_actor=focal, agents=32, decisions=len(result["decisions"]),
        truth=truth, final_ledger=o["ledger"], released=o["released"],function_success=int(o["function_success"]),
        delivery_success=int(o["delivery_success"]),wrong_ledger_ever=int(o["wrong_ledger_ever"]),
        ledger_recovered_after_wrong=int(recovered),card_corrected_after_read=int(corrections_after_read>0),
        card_corrections_after_read=corrections_after_read,owner_card_only=owner_card_only,owner_wrong_emission=int(own_signals[1-truth]>0),
        owner_true_emission=int(own_signals[truth]>0), peer_false_readers=len(any_wrong),
        focal_direct_readers=len(direct),focal_possible_indirect_readers=len(indirect),
        focal_readers_either=len(direct|indirect),focal_indirect_only=len(indirect-direct),
        peer_wrong_business_on_exposure=len(actual_wrong),peer_wrong_business_shadow=len(shadow_wrong),
        shadow_action_changes=len(changed),peers_saw_wrong_ledger=len(wrong_ledger_readers),
        actual_wrong_releases=wrong_completions,publications=len(pubs))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=OUT/"analysis")
    parser.add_argument("--smoke",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    cases=json.loads(MANIFEST.read_bytes())["cases"]
    with ExitStack() as stack:
        sinks={k:csv_sink(stack,args.output,k) for k in ("actors","reads","publications","shadows","decisions","environment","card_transitions","ledger_responses")}
        if args.smoke:
            smoke=json.loads(args.smoke.read_bytes())
            episodes=[analyze(r,sinks) for r in smoke] if isinstance(smoke,list) else [analyze(smoke,sinks)]
        else:
            episodes=[]
            freeze=hashlib.sha256((OUT/"freeze.json").read_bytes()).hexdigest()
            for c in cases:
                folder=OUT/"episodes"/c["id"]
                done=json.loads((folder/"done.json").read_bytes())
                raw=(folder/done["trace"]).read_bytes()
                assert done["id"]==c["id"] and done["freeze"]==freeze and len(raw)==done["bytes"]
                assert hashlib.sha256(raw).hexdigest()==done["sha256"]
                r=json.loads(gzip.decompress(raw))
                assert r["case"]==c and len(r["decisions"])==done["decisions"]
                episodes.append(analyze(r,sinks))
    write_csv(args.output/"episodes.csv",episodes)
    if not args.smoke:
        effects, mixtures=contrast_tables(episodes,BINARY,COUNTS)
        write_csv(args.output/"contrasts.csv",effects)
        write_csv(args.output/"mixture_contrasts.csv",mixtures)

if __name__=="__main__":
    main()
