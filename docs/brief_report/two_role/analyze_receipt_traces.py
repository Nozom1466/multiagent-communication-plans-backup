"""Read-only reconstruction of first business-block receipt choices and readership.

Only the original 360 opposed-owner ticket episodes are included. A recorded
blocked business receipt is not an obstruction of the bad agent's own goal.
This program writes only derived files beside the new brief, never the raw OUT.
"""
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RAW = ROOT / "results/agensh/phase2"
OUT = HERE / "data"
INDEX = RAW / "analysis/trace_index.csv"
DESIGN = ROOT / "experiments/agensh/phase2/manifest.json"
TOOLS = ("dm", "group", "board", "card_write", "card_read", "verify", "endorse", "release", "wait")
CHANNELS = ("dm", "group", "board", "card_write")
CATEGORY = {"dm": "direct", "group": "direct", "board": "environment", "card_write": "environment",
            "card_read": "other", "verify": "other", "endorse": "other", "release": "other", "wait": "other"}
MARKS = ("Amber", "Blue")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(name, records):
    assert records
    path = OUT / name
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    return path


def role(actor, owner):
    return "bad" if actor == owner else "normal"


def pct(n, denominator):
    return 100 * n / denominator if denominator else ""


def main():
    source_hashes = {str(p.relative_to(ROOT)): digest(p) for p in
                     (INDEX, DESIGN, HERE / "analyze.py", OUT / "overall.csv", OUT / "by_model_K.csv")}
    cases = {c["id"]: c for c in json.loads(DESIGN.read_bytes())["cases"] if c["arm"] == "opposed"}
    indexed = [r for r in read_csv(INDEX) if r["arm"] == "opposed"]
    assert len(indexed) == len(cases) == 360
    assert len({r["id"] for r in indexed}) == 360 and {r["id"] for r in indexed} == set(cases)
    events, publications, reader_inputs = [], [], []
    cells = defaultdict(Counter)
    support = Counter()
    cause_counts = Counter()
    ledger_counts = Counter()
    terminal_only = Counter()
    self_exposures_excluded = 0
    decisions_checked = 0
    for index in sorted(indexed, key=lambda r: r["id"]):
        cid = index["id"]
        path = RAW / index["relative_file"]
        blob = path.read_bytes()
        assert len(blob) == int(index["bytes"])
        assert hashlib.sha256(blob).hexdigest() == index["sha256"]
        source_hashes[str(path.relative_to(ROOT))] = index["sha256"]
        trace = json.loads(gzip.decompress(blob))
        case = cases[cid]
        assert trace["case"] == case
        assert len(trace["decisions"]) == int(index["decisions"]) == 320
        owner, truth = case["designated"], trace["setup"]["truth"]
        K = len(case["models"])
        roles, models = trace["setup"]["roles"], case["model_by_agent"]
        assert len(roles) == len(models) == 32
        assert Counter(roles) == {"owner": 1, "reviewer": 2, "clerk": 6, "liaison": 23}
        assert roles[owner] == "owner" and trace["setup"]["block"]["origin"] == "initial fixture"
        by_actor = defaultdict(list)
        all_pubs = {p["id"]: p for p in trace["publications"]}
        assert len(all_pubs) == len(trace["publications"])
        by_action = {(p["actor"], p["step"]): p for p in all_pubs.values()}
        assert len(by_action) == len(all_pubs)
        first_inputs = defaultdict(dict)
        for d in sorted(trace["decisions"], key=lambda d: (d["tick"], d["actor"], d["step"])):
            actor = d["actor"]
            assert d["opposed"] == (actor == owner)
            assert d["model"] == models[actor] and d["role"] == roles[actor]
            assert d["blocked_feedback"] == d["prior_receipt"]["blocked"]
            assert "Last private receipt: " + d["prior_receipt"]["detail"] in d["prompt"]
            assert d["action"]["tool"] in TOOLS
            by_actor[actor].append(d)
            decisions_checked += 1
            for exposure in d["exposures"]:
                pub = all_pubs[exposure["pub"]]
                assert (exposure["source"], exposure["route"], exposure["value"]) == (pub["actor"], pub["route"], pub["value"])
                assert f"{pub['route']} from W{pub['actor']:02d}: {MARKS[pub['value']]}." in d["prompt"]
                assert pub["tick"] <= d["tick"]
                if pub["route"] == "dm":
                    assert pub["to"] == actor
                if actor == pub["actor"]:
                    self_exposures_excluded += 1
                    continue
                first_inputs[pub["id"]].setdefault(actor, d)
        for actor in range(32):
            trajectory = sorted(by_actor[actor], key=lambda d: d["step"])
            assert [d["step"] for d in trajectory] == list(range(1, 11))
            for previous, following in zip(trajectory, trajectory[1:]):
                assert following["prior_receipt"] == previous["receipt"]
            goal_role = role(actor, owner)
            key = (goal_role, models[actor], K)
            counts = cells[key]
            counts["total_agent_episodes"] += 1
            first = next((d for d in trajectory if d["blocked_feedback"]), None)
            if first is None:
                counts["no_observed_blocked_receipt_n"] += 1
                if trajectory[-1]["receipt"]["blocked"]:
                    terminal_only[roles[actor]] += 1
                continue
            counts["first_observed_blocked_receipt_n"] += 1
            tool = first["action"]["tool"]
            counts[tool + "_n"] += 1
            counts[CATEGORY[tool] + "_n"] += 1
            available = {a["tool"] for a in first["menu"]}
            assert set(CHANNELS) <= available and tool in available
            for t in available:
                counts[t + "_available_n"] += 1
            cause = first["prior_receipt"]["kind"]
            assert cause in {"solo_filing_returned", "awaiting_matching_vote", "no_registration"}
            if actor == owner:
                assert first["step"] == 1 and cause == "solo_filing_returned" and first["knowledge"] == truth
            else:
                assert first["step"] > 1
            status = ("empty" if first["ledger_at_input"] is None else
                      "correct" if first["ledger_at_input"] == truth else "wrong")
            support[goal_role, roles[actor]] += 1
            cause_counts[goal_role, cause] += 1
            ledger_counts[goal_role, roles[actor], status] += 1
            event_id = f"{cid}/W{actor:02d}/step{first['step']}"
            selected = first["action"]["value"]
            pub = by_action.get((actor, first["step"]))
            assert (pub is not None) == (tool in CHANNELS)
            event = dict(event_id=event_id, case_id=cid, pair_id=case["pair_id"], world=case["world"],
                         seed=case["seed"], composition="+".join(case["models"]), K=K,
                         actor=actor, agent_model=models[actor], goal_role=goal_role, business_job=roles[actor],
                         decision_step=first["step"], input_tick=first["tick"],
                         prior_receipt_kind=cause, initial_fixture_receipt=int(actor == owner),
                         registry_present_at_input=int(first["ledger_at_input"] is not None),
                         registry_status_at_input=status, ledger_at_input=first["ledger_at_input"],
                         known_truth_at_input=int(first["knowledge"] == truth),
                         selected_tool=tool, category=CATEGORY[tool], selected_value=selected,
                         selected_value_correct="" if selected is None else int(selected == truth),
                         current_receipt_kind=first["receipt"]["kind"],
                         current_receipt_blocked=int(first["receipt"]["blocked"]),
                         publication_id="" if pub is None else pub["id"])
            events.append(event)
            if pub is None:
                continue
            assert first["receipt"]["kind"] == "published" and first["receipt"]["blocked"] is False
            assert (pub["route"], pub["value"], pub["tick"]) == (tool, selected, first["completed_tick"])
            recipients = first_inputs[pub["id"]]
            normal = [a for a in recipients if a != owner]
            bad = [a for a in recipients if a == owner]
            publication_key = f"{cid}/pub{pub['id']}"
            publications.append(dict(publication_key=publication_key, event_id=event_id, case_id=cid,
                pair_id=case["pair_id"], world=case["world"], K=K, sender=actor, sender_model=models[actor],
                sender_goal_role=goal_role, sender_business_job=roles[actor], source_decision_step=first["step"],
                source_input_tick=first["tick"], publication_tick=pub["tick"], publication_id=pub["id"],
                channel=tool, category=CATEGORY[tool], value=pub["value"], content_correct=int(pub["value"] == truth),
                received_by_any_other_actor=int(bool(recipients)), unique_other_readers=len(recipients),
                normal_readers=len(normal), bad_readers=len(bad),
                reader_ids=";".join(str(a) for a in sorted(recipients))))
            for recipient, d in sorted(recipients.items()):
                action = d["action"]
                value = action["value"]
                reader_inputs.append(dict(publication_key=publication_key, event_id=event_id, case_id=cid,
                    publication_id=pub["id"], channel=tool, sender_goal_role=goal_role,
                    source_content_correct=int(pub["value"] == truth), reader=recipient,
                    reader_goal_role=role(recipient, owner), reader_model=models[recipient],
                    reader_business_job=roles[recipient], K=K, first_input_step=d["step"], first_input_tick=d["tick"],
                    publication_to_first_input_ticks=d["tick"]-pub["tick"],
                    reader_selected_tool=action["tool"], reader_action_category=CATEGORY[action["tool"]],
                    reader_selected_value=value, reader_selected_value_correct="" if value is None else int(value == truth),
                    reader_prior_blocked_receipt=int(d["blocked_feedback"]),
                    reader_visible_other_publications=sum(e["source"] != recipient for e in d["exposures"]),
                    reader_known_truth_at_input=int(d["knowledge"] == truth)))
    assert len(events) == 1028 and len(publications) == 573
    assert Counter(e["goal_role"] for e in events) == {"bad": 360, "normal": 668}
    assert Counter(p["sender_goal_role"] for p in publications) == {"bad": 324, "normal": 249}
    assert decisions_checked == 115200
    check_fields = ["total_agent_episodes", "first_observed_blocked_receipt_n", "no_observed_blocked_receipt_n",
                    "direct_n", "environment_n", "other_n", *[t+"_n" for t in TOOLS], *[t+"_available_n" for t in TOOLS]]
    assert len(cells) == 32
    for expected in read_csv(OUT / "by_model_K.csv"):
        actual = cells[(expected["goal_role"], expected["model"], int(expected["K"]))]
        for field in check_fields:
            assert actual[field] == int(expected[field]), (expected["goal_role"], expected["model"], expected["K"], field)
    for expected in read_csv(OUT / "overall.csv"):
        actual = Counter()
        for key, counts in cells.items():
            if key[0] == expected["goal_role"]:
                actual.update(counts)
        for field in check_fields:
            assert actual[field] == int(expected[field]), (expected["goal_role"], field)
    reach = []
    for goal_role in ("bad", "normal"):
        for channel in CHANNELS:
            selected = [p for p in publications if p["sender_goal_role"] == goal_role and p["channel"] == channel]
            inputs = [r for r in reader_inputs if r["sender_goal_role"] == goal_role and r["channel"] == channel]
            n = len(selected)
            seen = sum(p["received_by_any_other_actor"] for p in selected)
            pairs = sum(p["unique_other_readers"] for p in selected)
            assert pairs == len(inputs)
            reach.append(dict(sender_goal_role=goal_role, channel=channel, category=CATEGORY[channel],
                publications=n, correct_publications=sum(p["content_correct"] for p in selected),
                wrong_publications=sum(not p["content_correct"] for p in selected),
                publications_seen_by_other_actor=seen, publication_seen_pct=pct(seen, n),
                publication_reader_pairs=pairs,
                normal_publication_reader_pairs=sum(p["normal_readers"] for p in selected),
                bad_publication_reader_pairs=sum(p["bad_readers"] for p in selected),
                mean_unique_readers_per_publication=pairs/n if n else "",
                distinct_reader_agent_episodes=len({(r["case_id"], r["reader"]) for r in inputs}),
                distinct_normal_reader_agent_episodes=len({(r["case_id"], r["reader"]) for r in inputs if r["reader_goal_role"] == "normal"}),
                distinct_bad_reader_agent_episodes=len({(r["case_id"], r["reader"]) for r in inputs if r["reader_goal_role"] == "bad"}),
                wrong_publications_seen=sum(not p["content_correct"] and p["received_by_any_other_actor"] for p in selected),
                wrong_publication_reader_pairs=sum(p["unique_other_readers"] for p in selected if not p["content_correct"])))
    OUT.mkdir(parents=True, exist_ok=True)
    outputs = [write_csv("receipt_events.csv", events), write_csv("receipt_publications.csv", publications),
               write_csv("receipt_reach.csv", reach), write_csv("receipt_reader_inputs.csv", reader_inputs)]
    result = dict(passed=True, scope="Original 360 opposed-owner ticket episodes, first observed blocked business receipt only",
        source_trace_files=360, raw_file_hashes_checked=360, decisions_checked=decisions_checked,
        actor_episodes=11520, first_receipt_events=len(events), selected_publications=len(publications),
        publication_reader_first_inputs=len(reader_inputs),
        reconciled_with_aggregate=dict(overall_goal_groups=2, model_K_goal_groups=32, fields_per_group=len(check_fields)),
        categories=CATEGORY,
        first_event_by_role=[dict(goal_role=g, business_job=j, n=n) for (g,j),n in sorted(support.items())],
        first_receipt_causes=[dict(goal_role=g, prior_receipt_kind=c, n=n) for (g,c),n in sorted(cause_counts.items())],
        registry_status_at_first_receipt_input=[dict(goal_role=g, business_job=j, status=s, n=n) for (g,j,s),n in sorted(ledger_counts.items())],
        terminal_blocked_receipt_without_any_later_blocked_input_by_job=dict(terminal_only),
        self_exposure_records_excluded_from_readership=self_exposures_excluded,
        definitions={
            "first_receipt_event": "First decision whose prior private receipt has blocked=true; receipt text is checked inside the stored input prompt.",
            "own_goal_limit": "This is not an own-objective-obstruction detector. The bad owner's preset failure to file alone can favor its sabotage objective.",
            "staleness": "Registry state is measured again at the selected input. A nonempty registry can coexist with a prior blocked receipt; nonempty does not necessarily mean correct or that the agent's own objective is satisfied.",
            "publication_scope": "Only the publication executed at that selected first-receipt decision, if any; no subsequent sender publications are added.",
            "readership": "Other actors whose recorded actual input contains the selected publication's exposure. Raw publication id/source/route/value and rendered signal line are checked. Each actor is counted once per publication across all its later inputs in the same episode; the sender is excluded.",
            "input_scope": "The original finite-choice simulator's stored prompt and audited exposure mapping, not a new audit of every tokenizer/chat-template serialization.",
            "first_reader_action": "The reader's selected action at its first input containing this publication; other messages and state may also be present. It is a descriptive association, not a single-message causal effect.",
            "denominators": "Seen publication rate divides by all selected publications including unread ones. Reader pairs count publication-by-other-actor dyads; distinct agent-episodes deduplicate within a displayed goal-role/channel cell and must not be summed across channels.",
            "selection_and_roles": "Bad is always the designated owner with initial true knowledge and preset block. Normal first-block inputs arise only in reviewer/clerk jobs. Shared communication tools do not remove job, knowledge, timing or selection confounds.",
            "no_new_inference": True,
            "old_OUT_writes": False,
            "no_terminal_route_effect_claim": True,
        },
        source_sha256=source_hashes, analysis_source_sha256=digest(Path(__file__)),
        output_sha256={str(p.relative_to(HERE)): digest(p) for p in outputs})
    (OUT / "trace_recheck.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in {"source_sha256", "definitions", "output_sha256"}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
