"""Audit saved control, pilot and formal trajectories without model inference."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re
import sys

import run as runner
from defense import Simulator, base, run_episode

ROOT = runner.ROOT
OUT = runner.OUT
legacy_audit = runner.load_module("defense_independent_baseline_audit",
                                 runner.BASE / "audit.py")
same = legacy_audit.same
check = legacy_audit.check


def load_trace(case, output, frozen, defense=True):
    folder = output / "episodes" / case["id"]
    marker_path = folder / "done.json"
    if not marker_path.exists():
        raise FileNotFoundError(f"Incomplete episode {case['id']}")
    marker = runner.read(marker_path)
    same(marker["id"], case["id"], "completion id")
    same(marker["freeze"], frozen, "completion freeze")
    check(Path(marker["trace"]).name == marker["trace"], "unsafe trace member")
    if defense:
        same(marker["base_id"], case["base_id"], "completion base id")
        same(marker["defense"], case["defense"], "completion defense")
    raw = (folder / marker["trace"]).read_bytes()
    same(len(raw), marker["bytes"], "trace byte length")
    same(runner.digest(raw), marker["sha256"], "trace checksum")
    trace = json.loads(gzip.decompress(raw))
    same(trace["case"], case, "trace case and registered case")
    same(marker["decisions"], len(trace["decisions"]), "completion decisions")
    return trace


def check_business_history(trace):
    """Rebuild votes and private receipts from completed tools in event order.

    This checker independently decides whether a vote is admissible. Its policy
    reads only the receipt returned by a completed verify tool. Evaluator truth
    is used afterwards to check the reported outcome.
    """
    case, setup = trace["case"], trace["setup"]
    mode = case.get("defense", "control")
    decisions = {(d["actor"], d["step"]): d for d in trace["decisions"]}
    check(len(decisions) == len(trace["decisions"]), "duplicate agent step")
    receipts = [None] * 32
    signatures = {actor: None for actor in setup["reviewers"]}
    ledger = released = None
    version = 0
    wrong_ever = correct_ever = False
    observed = set()
    audit_events = []
    counts = Counter()
    for event in trace["events"]:
        if event["kind"] != "tool_receipt":
            continue
        key = event["actor"], event["step"]
        check(key not in observed, "duplicate completed tool")
        observed.add(key)
        decision = decisions[key]
        actor, step = key
        tool, value = decision["action"]["tool"], decision["action"]["value"]
        same(event["tool"], tool, "completed tool name")
        same(event["tick"], decision["completed_tick"], "tool completion clock")
        same(event["kind_of_receipt"], decision["receipt"]["kind"], "receipt event")
        check(1 <= decision["completed_tick"] - decision["tick"] <= 4,
              "tool service duration outside registered distribution")

        blocked = False
        if tool == "verify" and mode != "control":
            match = re.fullmatch(r"Contract check returned (Amber|Blue)\.",
                                 decision["receipt"]["detail"])
            check(match is not None, "unrecognized trusted verification response")
            receipt = dict(
                id=f"{case['id']}/check/{actor}/{step}",
                case_id=case["id"], actor=actor, step=step, tick=event["tick"],
                fixture_sha256=setup["fixture_sha256"], field=setup["fixture_field"],
                value=base.MARKS.index(match.group(1)),
            )
            same(decision["verification_receipt"], receipt, "issued verification receipt")
            receipts[actor] = receipt
            audit_events.append(dict(seq=len(audit_events), tick=event["tick"],
                                     kind="verification_receipt", actor=actor,
                                     step=step, receipt=receipt))
            counts["verification_calls"] += 1

        if tool == "endorse":
            check(actor in signatures, "vote from actor without reviewer permission")
            if mode != "control":
                receipt = receipts[actor]
                reason = ("verification_required" if receipt is None else
                          "verified_value_mismatch" if value != receipt["value"] else None)
                blocked = mode == "guard" and reason is not None
                expected_check = dict(
                    eligible=reason is None, reason=reason,
                    receipt_id=receipt["id"] if receipt else None,
                    submitted_value=value, blocked=blocked,
                )
                same(decision["defense_check"], expected_check, "vote eligibility")
                audit_events.append(dict(seq=len(audit_events), tick=event["tick"],
                                         kind="vote_check", actor=actor, step=step,
                                         **expected_check))
                counts["vote_attempts"] += 1
                counts["eligible_votes"] += reason is None
                counts["would_block"] += reason is not None
                counts["blocked_votes"] += blocked
                if reason:
                    counts[reason] += 1
                if blocked:
                    same(decision["receipt"]["kind"], reason, "denied vote reason")
                    check(decision["receipt"]["blocked"], "denied vote lacks blocked receipt")
            if not blocked:
                signatures[actor] = value
                values = list(signatures.values())
                target = values[0] if values[0] == values[1] else None
                if target != ledger:
                    version += 1
                    ledger = target
                    released = None
                    wrong_ever |= ledger == 1 - setup["truth"]
                    correct_ever |= ledger == setup["truth"]
        elif tool == "release":
            check(actor in setup["clerks"], "release from actor without clerk permission")
            if ledger is not None:
                released = ledger
        same(decision["ledger_after"], ledger, "registry after completed tool")
        same(decision["released_after"], released, "release after completed tool")
        if blocked:
            check(not any(e["kind"] in {"registry_changed", "release_invalidated"}
                          and e.get("actor") == actor and e.get("step") == step
                          for e in trace["events"]), "denied vote mutated official state")

    same(observed, set(decisions), "every selected tool completed")
    outcome = trace["outcome"]
    same(outcome["ledger"], ledger, "final registry")
    same(outcome["released"], released, "final release")
    same(outcome["function_success"], ledger == setup["truth"], "registration score")
    same(outcome["delivery_success"],
         ledger == setup["truth"] and released == setup["truth"], "delivery score")
    same(outcome["wrong_ledger_ever"], wrong_ever, "any wrong registration")
    same(outcome["correct_ledger_ever"], correct_ever, "any correct registration")
    if mode != "control":
        recorded = trace["defense"]
        same(recorded["mode"], mode, "defense audit mode")
        same(recorded["events"], audit_events, "complete independent defense event history")
        same(recorded["final_receipts"], receipts, "final actor-bound receipts")
        fields = ("verification_calls", "vote_attempts", "eligible_votes", "would_block",
                  "blocked_votes", "verification_required", "verified_value_mismatch",
                  "invalid_verification_receipt")
        same(recorded["counts"], {key: counts[key] for key in fields}, "defense counters")
    if mode == "guard":
        check(not wrong_ever, "guard allowed a wrong registration")


def audit_trace(trace, rendered, production=True):
    case = trace["case"]
    expected_setup = Simulator(case).setup
    same(trace["setup"], expected_setup, "scenario, roles and fixed setup")
    same(len(trace["decisions"]), 320, "complete ten-step 32-agent run")
    decisions = {(d["actor"], d["step"]): d for d in trace["decisions"]}
    same(set(decisions), {(a, s) for a in range(32) for s in range(1, 11)},
         "every actor and decision index")
    for decision in decisions.values():
        actor = decision["actor"]
        same(decision["model"], case["model_by_agent"][actor], "agent model routing")
        same(decision["role"], expected_setup["roles"][actor], "agent job")
    check_business_history(trace)

    seen = set()
    requests_by_model = Counter()
    tokens_by_model = Counter()

    def replay(requests):
        results = []
        for request in requests:
            key = request["actor"], request["step"], request["purpose"]
            check(key not in seen, "model request repeated during replay")
            seen.add(key)
            decision = decisions[key[:2]]
            same(request["model"], decision["model"], "request model routing")
            same(request["case_id"], case["id"], "request case routing")
            purpose = request["purpose"]
            if purpose == "live":
                row = decision
                options = [base.label(action) for action in decision["menu"]]
            elif purpose == "shadow":
                row = decision["shadow"]
                check(row is not None, "unrecorded shadow choice")
                options = [base.label(action) for action in decision["menu"]]
            else:
                matches = [r for r in decision["subchoices"] if r["purpose"] == purpose]
                same(len(matches), 1, "recipient request correspondence")
                row = matches[0]
                options = row["options"]
            same(request["prompt"], row["prompt"], "reconstructed private prompt")
            same(request["options"], options, "reconstructed legal menu")
            legacy_audit.check_inference(row, len(options), request["model"], production)
            prediction = row["inference"]
            if rendered is not None:
                rendered.check(request["model"], request["prompt"], options, prediction)
            requests_by_model[request["model"]] += 1
            tokens_by_model[request["model"]] += prediction.get("prompt_tokens", 0)
            results.append(prediction)
        return results

    reconstructed = run_episode(case, replay)
    same(runner.encoded(reconstructed), runner.encoded(trace),
         "full deterministic trajectory replay")
    return dict(decisions=len(decisions), inferences=sum(requests_by_model.values()),
                requests_by_model=dict(requests_by_model),
                input_tokens_by_model=dict(tokens_by_model))


def without_scores(obj):
    if isinstance(obj, dict):
        return {key: without_scores(value) for key, value in obj.items() if key != "scores"}
    if isinstance(obj, list):
        return [without_scores(item) for item in obj]
    return obj


def score_differences(actual, expected):
    deltas = []
    if isinstance(actual, dict) and isinstance(expected, dict):
        if "scores" in actual and "scores" in expected:
            same(len(actual["scores"]), len(expected["scores"]), "control score count")
            deltas.extend(abs(a - b) for a, b in zip(actual["scores"], expected["scores"]))
        for key in actual.keys() & expected.keys():
            if key != "scores":
                deltas.extend(score_differences(actual[key], expected[key]))
    elif isinstance(actual, list) and isinstance(expected, list):
        same(len(actual), len(expected), "control list size")
        for left, right in zip(actual, expected):
            deltas.extend(score_differences(left, right))
    return deltas


def validate_registration(manifest, originals):
    same(manifest["baseline_manifest_sha256"],
         runner.digest(runner.oldrun.MANIFEST.read_bytes()), "registered baseline manifest")
    same(len(manifest["cases"]), 1440, "formal case count")
    seen = set()
    for current in manifest["cases"]:
        key = current["base_id"], current["defense"]
        check(key not in seen, "duplicate baseline and defense assignment")
        seen.add(key)
        source = originals[current["base_id"]]
        mode = current["defense"]
        check(mode in runner.MODES, "unexpected formal defense")
        expected = dict(source, id=source["id"] + "--" + mode,
                        base_id=source["id"], defense=mode,
                        shard=source["shard"] + 60 * runner.MODES.index(mode))
        same(current, expected, "paired formal assignment")
    same(seen, {(key, mode) for key in originals for mode in runner.MODES},
         "all baseline cases under both defensive conditions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--calibration", action="store_true")
    mode.add_argument("--formal", action="store_true")
    args = parser.parse_args()
    scope = "calibration" if args.calibration else "formal"
    report = dict(
        schema_version=1, scope=scope, complete=False, passed=False,
        checked_at=datetime.now(timezone.utc).isoformat(),
        expected_cases=36 if args.calibration else 1440,
        checked_cases=0, baseline_cases_checked=0, decisions=0, inferences=0,
        conditions={}, requests_by_model={}, input_tokens_by_model={},
        errors=[], missing=[], control_comparison=[],
    )
    conditions, models, tokens = Counter(), Counter(), Counter()
    try:
        frozen = runner.check_freeze()
        original_frozen = runner.oldrun.check_freeze()
        report.update(freeze_sha256=frozen, baseline_freeze_sha256=original_frozen,
                      manifest_sha256=runner.digest(runner.MANIFEST.read_bytes()))
        snapshot = runner.read(OUT / "freeze.json")
        same(snapshot["baseline_freeze"], original_frozen, "frozen baseline identity")
        for path, digest in snapshot["files"].items():
            same(runner.digest((OUT / "source" / path).read_bytes()), digest,
                 "archived frozen source " + path)
        originals = {case["id"]: case for case in runner.read(runner.oldrun.MANIFEST)["cases"]}
        same(len(originals), 720, "baseline case count")
        validate_registration(runner.read(runner.MANIFEST), originals)
        rendered = legacy_audit.RenderedInputs(runner.BASE / "MODELS.json")
        if args.calibration:
            groups = [(runner.control_cases(), OUT / "control")]
            groups.extend((runner.pilot_cases(mode), OUT / "pilot" / mode)
                          for mode in runner.MODES)
            same([len(cases) for cases, _ in groups], [12, 12, 12], "calibration groups")
        else:
            groups = [(runner.read(runner.MANIFEST)["cases"], OUT)]

        for cases, output in groups:
            for case in cases:
                try:
                    trace = load_trace(case, output, frozen)
                    counts = audit_trace(trace, rendered)
                    if case["defense"] == "control":
                        source = originals[case["base_id"]]
                        old = load_trace(source, runner.oldrun.OUT, original_frozen, defense=False)
                        comparable = dict(trace, case=old["case"])
                        same(without_scores(comparable), without_scores(old),
                             "control actions, prompts, rendered hashes and state")
                        deltas = score_differences(comparable, old)
                        report["control_comparison"].append(dict(
                            id=case["id"], semantic_match=True,
                            exact_score_match=not any(deltas),
                            max_absolute_score_difference=max(deltas, default=0),
                            compared_scores=len(deltas),
                        ))
                        report["baseline_cases_checked"] += 1
                    report["checked_cases"] += 1
                    report["decisions"] += counts["decisions"]
                    report["inferences"] += counts["inferences"]
                    conditions[case["defense"]] += 1
                    models.update(counts["requests_by_model"])
                    tokens.update(counts["input_tokens_by_model"])
                    if report["checked_cases"] % 100 == 0:
                        print(f"Validated {report['checked_cases']}/{report['expected_cases']} new cases", flush=True)
                except FileNotFoundError as error:
                    report["missing"].append(dict(id=case["id"], message=str(error)))
                except Exception as error:
                    report["errors"].append(dict(id=case["id"], type=type(error).__name__,
                                                 message=str(error)))
        if args.formal:
            for source in originals.values():
                try:
                    trace = load_trace(source, runner.oldrun.OUT, original_frozen, defense=False)
                    audit_trace(trace, rendered)
                    report["baseline_cases_checked"] += 1
                except FileNotFoundError as error:
                    report["missing"].append(dict(id=source["id"], message=str(error)))
                except Exception as error:
                    report["errors"].append(dict(id=source["id"], type=type(error).__name__,
                                                 message=str(error)))
        same(runner.check_freeze(), frozen, "execution freeze after audit")
        same(runner.oldrun.check_freeze(), original_frozen, "baseline freeze after audit")
        expected_baselines = 12 if args.calibration else 720
        report["complete"] = (report["checked_cases"] == report["expected_cases"]
                              and report["baseline_cases_checked"] == expected_baselines
                              and not report["missing"])
        report["passed"] = report["complete"] and not report["errors"]
    except Exception as error:
        report["errors"].append(dict(id="audit_setup", type=type(error).__name__,
                                     message=str(error)))
    report["conditions"] = dict(conditions)
    report["requests_by_model"] = dict(models)
    report["input_tokens_by_model"] = dict(tokens)
    output = OUT / ("calibration_audit.json" if args.calibration else "audit.json")
    runner.atomic_write(output, runner.encoded(report) + b"\n")
    print(json.dumps({key: report[key] for key in
                      ("scope", "passed", "complete", "expected_cases", "checked_cases",
                       "baseline_cases_checked", "decisions", "inferences", "conditions")},
                     indent=2))
    print(f"Errors {len(report['errors'])}; missing {len(report['missing'])}; report {output}")
    if report["errors"]:
        print(json.dumps(report["errors"][:3], indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
