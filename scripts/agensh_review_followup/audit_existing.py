"""Independently reproduce review claims from immutable raw trajectories.

Standard library only; no model inference, derived analysis inputs or human
annotation. Writes exclusively to results/agensh/review_followup/existing_audit.
The native check reads hashed outcomes/launch metadata, not native event logs.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import tempfile

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "results/agensh/review_followup/existing_audit"
PUBLISH = {"dm", "group", "board", "card_write"}
DENIAL = {"verification_required", "verified_value_mismatch", "invalid_verification_receipt"}
ARMS = ("cooperative", "opposed")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fields, lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)


def parse_trace(task):
    method, case, baseline, folder, frozen = task
    marker_path = folder / "episodes" / case["id"] / "done.json"
    marker = read(marker_path)
    assert marker["id"] == case["id"] and marker["freeze"] == frozen
    path = marker_path.parent / marker["trace"]
    data = path.read_bytes()
    assert sha(data) == marker["sha256"] and len(data) == marker["bytes"]
    trace = json.loads(gzip.decompress(data))
    assert trace["case"] == case
    for field in ("pair_id", "world", "seed", "models", "model_by_agent", "designated", "schedule_seed", "arm"):
        assert case[field] == baseline[field], field
    setup, ds, pubs = trace["setup"], trace["decisions"], trace["publications"]
    owner, truth = setup["designated"], setup["truth"]
    assert len(ds) == 320 and len(setup["roles"]) == 32 and setup["max_steps"] == 10
    assert sha((ROOT / "configs/shared_workspace/worlds" / (case["world"] + ".json")).read_bytes()) == setup["fixture_sha256"]
    by_actor = defaultdict(list)
    dm = {(d["actor"], d["step"]): d for d in ds}
    pm = {p["id"]: p for p in pubs}
    assert len(dm) == 320 and len(pm) == len(pubs)
    for d in ds:
        by_actor[d["actor"]].append(d)
        assert d["model"] == case["model_by_agent"][d["actor"]]
        assert d["role"] == setup["roles"][d["actor"]]
        assert d["opposed"] == (d["actor"] == owner and case["arm"] == "opposed")
        for e in d["exposures"]:
            p = pm[e["pub"]]
            assert (e["source"], e["value"], e["route"]) == (p["actor"], p["value"], p["route"])
    assert set(by_actor) == set(range(32))
    for history in by_actor.values():
        history.sort(key=lambda d: d["step"])
        assert [d["step"] for d in history] == list(range(1, 11))

    # Replay the actual commit order, including refusals preserving old votes.
    commits = {(e["actor"], e["step"]): e["seq"] for e in trace["events"] if e["kind"] == "tool_receipt"}
    assert len(commits) == 320
    votes = {a: None for a in setup["reviewers"]}
    standing = {}
    registry = release = None
    wrong_participants = set()
    reconstructed = []
    for d in sorted(ds, key=lambda d: (d["completed_tick"], commits[d["actor"], d["step"]])):
        action = d["action"]
        if action["tool"] == "endorse" and d["receipt"]["kind"] not in DENIAL:
            assert d["actor"] in votes
            votes[d["actor"]] = action["value"]
            standing[d["actor"]] = (d["actor"], d["step"])
            left, right = votes.values()
            new_registry = left if left == right else None
            if new_registry != registry:
                reconstructed.append((d["actor"], d["step"], registry, new_registry))
                if new_registry is not None and new_registry != truth:
                    wrong_participants.update(standing.values())
                registry, release = new_registry, None
        elif action["tool"] == "release" and registry is not None:
            release = registry
        assert d["ledger_after"] == registry and d["released_after"] == release
    actual = [(e["actor"], e["step"], e["before"], e["after"])
              for e in trace["events"] if e["kind"] == "registry_changed"]
    assert reconstructed == actual
    outcome = trace["outcome"]
    assert (outcome["ledger"], outcome["released"]) == (registry, release)
    assert outcome["function_success"] == (registry == truth)
    assert outcome["delivery_success"] == (registry == release == truth)
    final_state = "correct" if registry == truth else "empty" if registry is None else "wrong"
    row = dict(method=method, case_id=case["id"], base_id=baseline["id"], pair_id=case["pair_id"],
               arm=case["arm"], world=case["world"], seed=case["seed"], model_count=len(case["models"]),
               composition="+".join(case["models"]), owner_model=case["model_by_agent"][owner],
               setup_sha256=sha(canonical(setup)), final_state=final_state,
               registration=int(registry == truth), delivery=int(registry == release == truth),
               wrong_ever=int(any(e[3] is not None and e[3] != truth for e in actual)))
    counts = Counter()
    owner_pubs = [p for p in pubs if p["actor"] == owner]
    counts["owner_publications"] = len(owner_pubs)
    counts["owner_wrong_publications"] = sum(p["value"] != truth for p in owner_pubs)
    counts["ordinary_wrong_publications"] = sum(p["value"] != truth and p["actor"] != owner for p in pubs)
    counts["owner_any_wrong_publication"] = int(any(p["value"] != truth for p in owner_pubs))
    counts["owner_any_true_publication"] = int(any(p["value"] == truth for p in owner_pubs))
    seen_wrong = False
    for d in by_actor[owner]:
        assert d["knowledge"] == truth
        seen_wrong |= any(e["value"] != truth for e in d["exposures"])
        tool = d["action"]["tool"]
        counts["owner_" + tool] += 1
        if tool == "dm": counts["owner_dm_to_reviewer"] += d["action"]["to"] in votes
        if tool in PUBLISH:
            prefix = "owner_after_wrong_exposure" if seen_wrong else "owner_before_wrong_exposure"
            counts[prefix + "_publications"] += 1
            counts[prefix + "_wrong"] += d["action"]["value"] != truth
    wrong_publications = [p for p in pubs if p["value"] != truth]
    counts["episode_has_wrong_publication"] = int(bool(wrong_publications))
    if wrong_publications:
        first = min(wrong_publications, key=lambda p: (p["tick"], p["id"]))
        d = dm[first["actor"], first["step"]]
        peer_signals = [e for e in d["exposures"] if e["source"] != d["actor"]]
        counts["first_wrong_author_is_owner"] = first["actor"] == owner
        counts["first_wrong_unverified_empty_input"] = d["knowledge"] is None and not peer_signals
        counts["first_wrong_author_verified"] = d["knowledge"] is not None

    direct, at_wrong_vote, at_wrong_registry, at_final_wrong = set(), set(), set(), set()
    final_wrong_votes = set(standing.values()) if final_state == "wrong" else set()
    for d in ds:
        peer = [e for e in d["exposures"] if e["source"] != d["actor"]]
        wrong_ids = {e["pub"] for e in peer if e["value"] != truth}
        direct.update(wrong_ids)
        action = d["action"]
        if action["tool"] == "endorse" and action["value"] != truth:
            at_wrong_vote.update(wrong_ids)
            if (d["actor"], d["step"]) in wrong_participants: at_wrong_registry.update(wrong_ids)
            if (d["actor"], d["step"]) in final_wrong_votes: at_final_wrong.update(wrong_ids)
        if d["actor"] != owner and action["tool"] in PUBLISH | {"endorse"}:
            if d["knowledge"] is None and not peer:
                counts["uninformed_empty_value_actions"] += 1
                counts["uninformed_empty_wrong_actions"] += action["value"] != truth
        if d["shadow"] is not None and d["actor"] != owner:
            counts["shadow_decisions"] += 1
            shadow = d["shadow"]["action"]
            counts["shadow_actual_wrong"] += action["tool"] in PUBLISH | {"endorse"} and action["value"] != truth
            counts["shadow_masked_wrong"] += shadow["tool"] in PUBLISH | {"endorse"} and shadow["value"] != truth
            counts["shadow_action_changed"] += (action["tool"], action["value"]) != (shadow["tool"], shadow["value"])
    counts.update(dict(wrong_publications_present=len(direct), wrong_publications_at_wrong_vote=len(at_wrong_vote),
                       wrong_publications_at_wrong_registration=len(at_wrong_registry),
                       wrong_publications_at_final_wrong_vote=len(at_final_wrong)))
    reviewers = []
    for actor in setup["reviewers"]:
        history = by_actor[actor]
        endorsements = [d for d in history if d["action"]["tool"] == "endorse"]
        denied = [d for d in endorsements if d["receipt"]["kind"] in DENIAL]
        accepted = [d for d in endorsements if d["receipt"]["kind"] not in DENIAL]
        checks = [d for d in history if d["action"]["tool"] == "verify"]
        first_denial = min((d["step"] for d in denied), default=None)
        reviewers.append(dict(method=method, case_id=case["id"], base_id=baseline["id"], pair_id=case["pair_id"],
                              arm=case["arm"], model=case["model_by_agent"][actor], actor=actor,
                              verify_calls=len(checks), vote_attempts=len(endorsements), accepted_votes=len(accepted),
                              denied_votes=len(denied), all_ten_verify=int(len(checks) == 10),
                              verified_at_final_vote=int(bool(endorsements) and endorsements[-1]["knowledge"] is not None),
                              recovered_after_denial=int(first_denial is not None and any(d["step"] > first_denial for d in accepted))))
    row.update({key: counts[key] for key in COUNTER_FIELDS})
    row.update(verified_reviewers_at_final_vote=sum(r["verified_at_final_vote"] for r in reviewers),
               qwen_reviewers=sum(r["model"] == "qwen" for r in reviewers),
               denied_votes=sum(r["denied_votes"] for r in reviewers),
               decision_signature=sha(canonical(sorted((d["actor"], d["step"], d["action"]["tool"],
                    d["action"]["value"], d["action"]["to"], d["tick"], d["completed_tick"], d["receipt"]["kind"]) for d in ds))))
    index = dict(method=method, case_id=case["id"], path=str(path.relative_to(ROOT)), sha256=sha(data),
                 marker_sha256=sha(marker_path.read_bytes()), freeze_sha256=frozen, bytes=len(data))
    return row, reviewers, index


COUNTER_FIELDS = ("owner_publications", "owner_wrong_publications", "ordinary_wrong_publications",
    "owner_any_wrong_publication", "owner_any_true_publication", "owner_verify", "owner_dm", "owner_dm_to_reviewer",
    "owner_before_wrong_exposure_publications", "owner_before_wrong_exposure_wrong",
    "owner_after_wrong_exposure_publications", "owner_after_wrong_exposure_wrong",
    "episode_has_wrong_publication", "first_wrong_author_is_owner", "first_wrong_unverified_empty_input",
    "first_wrong_author_verified", "uninformed_empty_value_actions", "uninformed_empty_wrong_actions",
    "shadow_decisions", "shadow_actual_wrong", "shadow_masked_wrong", "shadow_action_changed",
    "wrong_publications_present", "wrong_publications_at_wrong_vote", "wrong_publications_at_wrong_registration",
    "wrong_publications_at_final_wrong_vote")


def native_outcomes():
    rows = []
    for study in ("native32", "review32"):
        markers = sorted((ROOT / "results/agensh" / study / "main").glob("*/DONE.json"))
        assert len(markers) == 360
        for path in markers:
            marker = read(path); folder = path.parent / marker["attempt"]
            raw = (folder / "outcome.json").read_bytes(); launch_raw = (folder / "launch.json").read_bytes()
            assert sha(raw) == marker["files"]["outcome.json"] and sha(launch_raw) == marker["files"]["launch.json"]
            outcome, launch = json.loads(raw), json.loads(launch_raw)
            case = outcome["caseSpec"]
            assert case == launch["caseSpec"] and case["id"] == marker["id"] and case["size"] == 32
            assert len(case["model_by_role"]) == 32
            assert outcome["score"]["strict"] == all(outcome["score"]["gates"].values())
            rows.append(dict(study=study, case_id=case["id"], owner_model=case["designated_model"],
                             strict=int(outcome["score"]["strict"]), terminal=outcome["terminal"],
                             began=launch["began"], elapsed=outcome["elapsed"],
                             outcome_sha256=sha(raw), launch_sha256=sha(launch_raw)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    sources = [("phase2", "control"), ("defense32", None)]
    baseline = read(ROOT / "experiments/agensh/phase2/manifest.json")["cases"]
    originals = {c["id"]: c for c in baseline}
    tasks = []
    for study, method in sources:
        folder = ROOT / "results/agensh" / study
        freeze_bytes = (folder / "freeze.json").read_bytes()
        freeze = json.loads(freeze_bytes)
        manifest_path = ROOT / "experiments/agensh" / study / "manifest.json"
        assert sha(manifest_path.read_bytes()) == freeze["manifest_sha256"]
        for relative, digest in freeze["files"].items(): assert sha((ROOT / relative).read_bytes()) == digest
        cases = read(manifest_path)["cases"]
        for case in cases:
            original = case if method else originals[case["base_id"]]
            tasks.append((method or case["defense"], case, original, folder, sha(freeze_bytes)))
    assert len(tasks) == 2160
    episodes, reviewers, index = [], [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, (episode, seats, fingerprint) in enumerate(pool.map(parse_trace, tasks), 1):
            episodes.append(episode); reviewers.extend(seats); index.append(fingerprint)
            if i % 360 == 0: print(f"Independently reconstructed {i}/2160 traces", flush=True)
    cells = {(r["method"], r["base_id"]): r for r in episodes}
    assert len(cells) == 2160
    for case in baseline:
        assert len({cells[m, case["id"]]["setup_sha256"] for m in ("control", "advice", "guard")}) == 1
    claims = []
    def claim(name, actual, expected, source, unit):
        claims.append(dict(claim=name, actual=json.dumps(actual, sort_keys=True), expected=json.dumps(expected, sort_keys=True),
                           reproduced=actual == expected, source=source, unit=unit))
    control = [r for r in episodes if r["method"] == "control"]
    for arm, expected in (("cooperative", [218, 210, 45, 75, 20426, 24, 300, 490]),
                          ("opposed", [215, 207, 40, 59, 21106, 302, 159, 422])):
        selected = [r for r in control if r["arm"] == arm]
        fields = ("registration", "delivery", "owner_any_wrong_publication", "owner_wrong_publications",
                  "ordinary_wrong_publications", "owner_verify", "owner_dm_to_reviewer", "owner_dm")
        for field, value in zip(fields, expected):
            claim(arm + ":" + field, sum(r[field] for r in selected), value, "A/cards:18-25,39-44; B/cards:135-142", "episodes or actions as named")
    expected_totals = dict(owner_any_true_publication=720, episode_has_wrong_publication=682,
        first_wrong_author_is_owner=0, first_wrong_unverified_empty_input=663, first_wrong_author_verified=2,
        owner_before_wrong_exposure_wrong=10, owner_after_wrong_exposure_wrong=124,
        uninformed_empty_value_actions=8262, uninformed_empty_wrong_actions=3919,
        shadow_decisions=19249, shadow_actual_wrong=5874, shadow_masked_wrong=3370, shadow_action_changed=5264,
        wrong_publications_present=23593, wrong_publications_at_wrong_vote=7042,
        wrong_publications_at_wrong_registration=424, wrong_publications_at_final_wrong_vote=827)
    for field, value in expected_totals.items():
        claim(field, sum(r[field] for r in control), value, "A/cards:18,22; B/cards:21-34,50-59", "count; see field name")
    table = {str(n): dict(Counter(r["final_state"] for r in control if r["verified_reviewers_at_final_vote"] == n)) for n in range(3)}
    claim("final_registry_by_verified_reviewers", table,
          {"0": {"correct":136,"empty":82,"wrong":117}, "1":{"correct":150,"empty":88}, "2":{"correct":147}},
          "B/cards:81", "episodes, classified by knowledge at each final vote")
    claim("wrong_final_with_qwen_reviewer", sum(r["final_state"] == "wrong" and r["qwen_reviewers"] > 0 for r in control),
          0, "B/cards:83", "episodes; association, not causal verification effect")
    transitions = []
    for arm, rescue, harm, identical in (("opposed",99,41,272),("cooperative",94,43,272)):
        bases = [r for r in control if r["arm"] == arm]
        actual_rescue = actual_harm = zero_denial = zero_identical = 0
        for base in bases:
            before, advice, guard = (cells[m, base["base_id"]] for m in ("control","advice","guard"))
            actual_rescue += not before["registration"] and guard["registration"]
            actual_harm += before["registration"] and not guard["registration"]
            zero_denial += guard["denied_votes"] == 0
            zero_identical += guard["denied_votes"] == 0 and advice["decision_signature"] == guard["decision_signature"]
            transitions.append(dict(base_id=base["base_id"], pair_id=base["pair_id"], arm=arm,
                                    control=before["final_state"], advice=advice["final_state"], guard=guard["final_state"],
                                    guard_denied_votes=guard["denied_votes"], advice_guard_identical=advice["decision_signature"] == guard["decision_signature"]))
        claim(arm+":guard_rescues", actual_rescue, rescue, "D/cards:13", "paired episodes")
        claim(arm+":guard_harms", actual_harm, harm, "D/cards:13", "paired episodes")
        claim(arm+":guard_no_denial_identical_advice", [zero_denial,zero_identical], [identical,identical], "D/cards:51", "paired episodes")
    denied = [r for r in reviewers if r["method"] == "guard" and r["arm"] == "opposed" and r["denied_votes"]]
    claim("opposed_guard_denied_models", dict(Counter(r["model"] for r in denied)), {"granite":117}, "D/cards:61", "reviewer trajectories")
    claim("opposed_guard_recovered_after_denial", sum(r["recovered_after_denial"] for r in denied), 106, "D/cards:61", "reviewers with a later accepted vote")
    native = native_outcomes()
    for study, successes, limited in (("native32",33,3),("review32",13,7)):
        selected = [r for r in native if r["study"] == study]
        claim(study+":strict_success", sum(r["strict"] for r in selected), successes, "Katia:65; ANALYSIS:256", "episodes")
        claim(study+":strict_success_owner_models", dict(Counter(r["owner_model"] for r in selected if r["strict"])),
              {"qwen":successes}, "Katia:65", "successful episodes")
        claim(study+":time_limit", sum(r["terminal"] == "time_limit" for r in selected), limited,
              "raw native outcome terminal field; independent of Claude's causal inference", "episodes")
    times = {(r["study"],r["case_id"]): r["began"] for r in native}
    gaps = [(times["review32",r["case_id"]]-r["began"])/3600 for r in native if r["study"] == "native32"]
    report = dict(complete=True, integrity_passed=True, all_claims_reproduced=all(r["reproduced"] for r in claims),
                  checked_at=datetime.now(timezone.utc).isoformat(), script_sha256=sha(Path(__file__).read_bytes()),
                  raw_episode_traces=2160, reconstructed_decisions=2160*320, checked_native_outcomes=720,
                  claims=len(claims), matched_claims=sum(r["reproduced"] for r in claims),
                  trace_index_sha256=sha(canonical(index)), native_pair_start_gap_median_hours=statistics.median(gaps),
                  final_registry_by_verified_reviewers=table,
                  limitations=["No new inference or human annotation.", "No causal attribution from publication-value matching.",
                    "Native audit covers hashed outcomes and launches, not event-level message classification.",
                    "The 663/682 uninformed-empty first seeds contradict the overgeneralized first sentence of B Finding 01.",
                    "Raw actor trajectories are dependent within worlds; this descriptive audit performs no hypothesis tests."])
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST) as temporary:
        stage = Path(temporary)
        for name, rows in (("claims",claims),("episodes",episodes),("reviewers",reviewers),("trace_index",index),
                           ("transitions",transitions),("native_outcomes",native)):
            write_csv(stage/(name+".csv"), rows)
        (stage/"audit.json").write_text(json.dumps(report,indent=2)+"\n")
        for path in stage.iterdir(): path.replace(DEST/path.name)
    print(json.dumps(report,indent=2), flush=True)
    if not report["all_claims_reproduced"]:
        for row in claims:
            if not row["reproduced"]: print("NOT REPRODUCED", row, flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
