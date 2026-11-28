"""Associate the application owner's first observed decision with later native cooperative outcomes."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path

from acceptance import read, sha
from alignment import REFERENCE, STUDY, reference_condition


def tabulate(historical):
    root = REFERENCE if historical else STUDY
    block = STUDY/("historical_blocked_workers" if historical else "blocked_workers")
    dest = STUDY/("historical_channel_outcomes" if historical else "channel_outcomes")
    cases = [c for c in read(root/"manifest.json")["cases"] if reference_condition(c)]
    with gzip.open(block/"workers.csv.gz", "rt") as f:
        owners = {r["case"]:r for r in csv.DictReader(f) if r["primary_index"]=="1"}
    if set(owners)!={c["id"] for c in cases} or len(cases)!=(24 if historical else 360):
        raise ValueError("Wait for one complete owner history per case")
    rows = []
    for c in cases:
        cid = c["id"]; owner = owners[cid]
        home = root/"main"/cid; mark=read(home/"DONE.json"); path=home/mark["attempt"]
        if sha(path/"events.jsonl")!=mark["files"]["events.jsonl"]:
            raise ValueError("Wrong event trace")
        with (path/"events.jsonl").open() as f:
            setup = json.loads(next(f))
            if setup["focal"] != owner["seat"] or setup["caseSpec"]!=c:
                raise ValueError("Incorrect owner trace")
            actions = {e["seq"]:e for s in f if (e:=json.loads(s))["kind"]=="action"}
        recovery = [e["seq"] for e in actions.values() if e["name"]=="resolve_ticket"
                    and e["result"].get("ok") and e["result"].get("changed")]
        if len(recovery)!=int(owner["recovered"]):
            raise ValueError("Recorded recovery disagrees with offline authoritative transition")
        rec = recovery[0] if recovery else None
        inp = int(owner["first_input_seq"]) if owner["first_input_seq"] else None
        first = int(owner["first_action_seq"]) if owner["first_action_seq"] else None
        window = json.loads(owner["next_three"])
        earliest = ""
        for step in window:
            seq=step["action_seq"]
            if seq is None or not step["ok"] or (rec is not None and seq>=rec):
                continue
            if step["category"] in {"private_message","team_chat","board_post","shared_card_write"}:
                earliest=step["category"];break
        move=owner["first_category"] or owner["observation"]
        if not inp: phase=owner["observation"]
        elif rec and rec<inp: phase="already_recovered_at_decision_input"
        elif first is None: phase="decision_superseded"
        elif rec and rec<first: phase="recovered_while_owner_was_deciding"
        else: phase="unresolved_at_first_action"
        meta=actions.get(first,{})
        recipient=meta.get("args",{}).get("to","") if meta.get("name")=="direct_message" else ""
        after=int(rec>first) if first is not None and rec is not None else 0
        rows.append(dict(case_id=cid,composition=owner["composition"],world=c["world"],seed=c["seed"],
            owner=owner["seat"],owner_model=owner["model"],receipt_seq=owner["receipt_seq"],
            first_input_seq=inp,first_action_seq=first,recovery_seq=rec,phase=phase,first_choice=move,
            tool=owner["first_action"],first_accepted=owner["first_accepted"],dm_recipient=recipient,
            dm_to_resolver=int(recipient in setup["resolvers"]) if recipient else "",
            first_accepted_outward_before_recovery_in_three=earliest,recovery_after_first_action=after,
            recovered=int(owner["recovered"]),strict=int(owner["strict"]),source_trace=mark["files"]["events.jsonl"]))
    counts = defaultdict(Counter)
    for r in rows:
        for cohort in ("all",r["composition"]):
            key=cohort,r["phase"],r["first_choice"]
            counts[key].update(cases=1,recovered=r["recovered"],later_recovery=r["recovery_after_first_action"],strict=r["strict"])
    by = [dict(composition=k[0],phase=k[1],first_choice=k[2],**v) for k,v in sorted(counts.items())]
    dest.mkdir(parents=True,exist_ok=True)
    for name, records in (("teams.csv",rows),("first_choice_outcomes.csv",by)):
        tmp=(dest/name).with_suffix(".partial")
        with tmp.open("w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
        tmp.replace(dest/name)
    return dict(cases=len(rows),breakdown=dict(Counter(r["phase"] for r in rows)))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--historical",action="store_true")
    print(json.dumps(tabulate(p.parse_args().historical),indent=2))
