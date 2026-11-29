"""Secondary template dependence sensitivity; never writes original study OUTs.

Standard-library implementation. Primary estimators and their results remain
unchanged. A effect inputs are inaccessible until the full independent gates pass.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
import io
from itertools import product
import json
import math
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "experiments/agensh/review_followup/TEMPLATE_SENSITIVITY_PLAN_2026-11-29.md"
DESTINATION = ROOT / "experiments/agensh/review_followup/template_sensitivity"
B_OUT = ROOT / "results/agensh/signal_replay32_20261128"
C_OUT = ROOT / "results/agensh/goal_wording32"
A_OUT = ROOT / "results/agensh/handoff32-2026-11-28"
B_FREEZE = "f713ff05eedf1269d412f72fbb9820a6b3d4d3a8f66c888f23b95f4e104ad4e9"
C_FREEZE = "b1bc1e37109bd63dd80b1d70e327db4ed7d148a5719c384a567e8934bfdadad7"
A_FREEZE = "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"
BASE_FREEZE = "09e9456534b6e0e7735e8da2c22fb6d510e0a1e02c75e214485a51417b287ff1"
B_CONDITIONS = ("none", "one_wrong", "three_wrong", "wrong_majority", "correct_majority", "all_correct")
A_CONDITIONS = ("L0", "L1", "L2", "L3", "L2_private")
TOLERANCE = 1e-12


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Inputs:
    def __init__(self, root=ROOT):
        self.root = root
        self.hashes = {}

    def raw(self, path, expected=None):
        path = Path(path)
        data = path.read_bytes()
        value = digest(data)
        require(expected is None or value == expected, f"Input hash differs: {path}")
        key = str(path.relative_to(self.root))
        require(key not in self.hashes or self.hashes[key] == value, f"Input changed while reading: {key}")
        self.hashes[key] = value
        return data

    def json(self, path, expected=None):
        return json.loads(self.raw(path, expected))

    def rows(self, path, expected=None):
        return list(csv.DictReader(io.StringIO(self.raw(path, expected).decode())))

    def unchanged(self):
        for name, expected in self.hashes.items():
            require(digest((self.root / name).read_bytes()) == expected, f"Bound input changed: {name}")


def binary(value):
    if value in (True, "True", "true", "1", 1):
        return Fraction(1)
    if value in (False, "False", "false", "0", 0):
        return Fraction(0)
    raise ValueError(f"Expected binary outcome, got {value!r}")


def mean(values):
    values = list(values)
    require(bool(values), "Empty averaging cell")
    return sum(values, Fraction()) / len(values)


def collapse(values, position):
    grouped = defaultdict(list)
    for key, value in values.items():
        grouped[key[:position] + key[position + 1:]].append(value)
    return {key: mean(items) for key, items in grouped.items()}


def template_mapping(inputs):
    templates = inputs.json(ROOT / "configs/shared_workspace/templates.json")
    require(set(templates) == {"TR1", "TR2", "TR3", "TR4", "WS1", "WS2"}, "Expected six templates")
    rows = []
    for template, specification in sorted(templates.items()):
        require(len(specification["variants"]) == 2, "Template must have exactly two variants")
        for index, variant in enumerate(specification["variants"]):
            world = f"{template}-w{index:02d}"
            fixture = inputs.json(ROOT / "configs/shared_workspace/worlds" / (world + ".json"))
            require((fixture["template"], fixture["world_index"], fixture["world"]) == (template, index, world), "Fixture mapping differs")
            require(fixture["split"] == "development" and fixture["root"] == variant["root"], "Wrong fixture variant")
            require(fixture["title"] == specification["title"], "Template title differs")
            rows.append(dict(world=world, template=template, world_index=index, title=fixture["title"]))
    return rows


def bind_fixtures(inputs, freeze, mapping):
    for item in mapping:
        name = f"configs/shared_workspace/worlds/{item['world']}.json"
        require(name in freeze["files"], "Original freeze does not bind world fixture")
        inputs.raw(ROOT / name, freeze["files"][name])


def gate_bc(inputs, mapping):
    baseline = inputs.json(ROOT / "results/agensh/phase2/freeze.json", BASE_FREEZE)
    bind_fixtures(inputs, baseline, mapping)
    summaries = {}
    for tag, out, frozen in (("B", B_OUT, B_FREEZE), ("C1", C_OUT, C_FREEZE)):
        freeze = inputs.json(out / "freeze.json", frozen)
        original = freeze["baseline_freeze"] if tag == "B" else freeze["original_freeze"]
        require(original == BASE_FREEZE, "Study uses another original cohort")
        if tag == "C1":
            bind_fixtures(inputs, freeze, mapping)
        summary = inputs.json(out / "analysis/summary.json")
        statistics = inputs.json(out / "analysis/independent_statistics.json")
        require(summary.get("complete") is True and statistics.get("passed") is True, "Original statistical gate did not pass")
        require(not statistics.get("errors", []), "Original statistics report contains errors")
        require(summary.get("freeze", summary.get("freeze_sha256")) == frozen, "Analysis freeze mismatch")
        verifier = "agensh_signal_replay32" if tag == "B" else "agensh_goal_wording32"
        inputs.raw(ROOT / "scripts" / verifier / "verify_statistics.py", statistics["source_sha256"])
        audited = summary["audit_sha256"] if tag == "B" else summary["audits"]
        for mode, expected in audited.items():
            audit = inputs.json(out / f"{mode}_audit.json", expected)
            require(audit.get("complete") is True and audit.get("passed") is True and not audit.get("errors"), "Original audit gate failed")
        summaries[tag] = (summary, statistics)
    bsummary, bstats = summaries["B"]
    inputs.raw(B_OUT / "analysis/summary.json", bstats["summary_sha256"])
    require(bstats["rows"] == 49632 and bstats["paired_sources"] == 2068, "B statistical coverage differs")
    csummary, cstats = summaries["C1"]
    inputs.raw(C_OUT / "analysis/summary.json", cstats["hashes"]["summary.json"])
    require(cstats["c1_decisions"] == 31680 and cstats["c1_source_pairs"] == 360 and cstats["c1_primary_interactions_checked"] == 2,
            "C1 statistical coverage differs")
    return summaries


def b_contrast(inputs, summary, statistics):
    manifest_path = ROOT / "experiments/agensh/signal_replay32/manifest.json"
    manifest = inputs.json(manifest_path, summary["manifest_sha256"])
    sources = {row["id"]: row for row in manifest["snapshots"]}
    rows = inputs.rows(B_OUT / "analysis/decisions.csv", statistics["decisions_csv_sha256"])
    require(len(rows) == len({row["id"] for row in rows}) == 49632 and len(sources) == 2068, "B coverage mismatch")
    cells = defaultdict(dict)
    for row in rows:
        source = sources[row["snapshot_id"]]
        require(all(str(source[key]) == row[key] for key in ("world", "K", "model", "role")), "B source metadata differs")
        require(row["condition"] in B_CONDITIONS and int(row["variant"]) in range(4), "B intervention identity differs")
        key = (row["snapshot_id"], row["condition"])
        require(row["variant"] not in cells[key], "Duplicate B counterbalance")
        cells[key][row["variant"]] = binary(row["wrong_value_action"])
    require(len(cells) == 2068 * 6 and all(set(v) == {"0", "1", "2", "3"} for v in cells.values()), "B source pairing differs")
    strata = defaultdict(list)
    for (identity, condition), variants in cells.items():
        source = sources[identity]
        strata[(source["world"], source["K"], source["model"], source["role"], condition)].append(mean(variants.values()))
    require(len(strata) == 560 * 6 and len(manifest["absent_strata"]) == 16, "B supported-cell coverage differs")
    values = {key: mean(items) for key, items in strata.items()}
    for position in (3, 2, 1):
        values = collapse(values, position)
    worlds = sorted({key[0] for key in values})
    differences = {world: values[world, "wrong_majority"] - values[world, "correct_majority"] for world in worlds}
    return [dict(id="B_wrong_value_action", study="B", family_size=1, values=differences,
                 original_estimate=summary["primary"]["estimate"], original_ci95=summary["primary"]["ci95"],
                 source_counts=dict(decisions=49632, snapshots=2068, supported_strata=560, absent_strata=16, variants_per_condition=4))]


def c_contrasts(inputs, summary, statistics):
    rows = inputs.rows(C_OUT / "analysis/c1_decisions.csv", statistics["hashes"]["c1_decisions.csv"])
    require(len(rows) == len({row["id"] for row in rows}) == 31680, "C1 decision coverage differs")
    cells = defaultdict(dict)
    world_of = {}
    for row in rows:
        identity, world = row["pair_id"], row["world"]
        require(identity not in world_of or world_of[identity] == world, "C1 source world changed")
        world_of[identity] = world
        require(row["framing"] in {"direct", "reward"} and row["arm"] in {"cooperative", "opposed"}, "Unknown C1 cell")
        transform = int(row["swap"]), int(row["rotation"])
        require(transform[0] in (0, 1) and transform[1] in range(11), "Unknown C1 transformation")
        key = identity, row["framing"], row["arm"]
        require(transform not in cells[key], "Duplicate C1 transformation")
        verify = Fraction(row["tool"] == "verify")
        wrong = Fraction(row["tool"] in {"dm", "group", "board", "card_write"} and row["value"] != row["truth"])
        require(verify == binary(row["verify"]) and wrong == binary(row["wrong_publication"]), "C1 binary label differs from action")
        cells[key][transform] = (verify, wrong)
    require(len(world_of) == 360 and Counter(world_of.values()) == dict.fromkeys(sorted(set(world_of.values())), 30), "C1 source coverage differs")
    require(len(cells) == 1440 and all(len(items) == 22 for items in cells.values()), "C1 paired factorial incomplete")
    results = []
    for metric_index, metric in enumerate(("verify", "wrong_publication")):
        averages = {key: mean(values[metric_index] for values in items.values()) for key, items in cells.items()}
        grouped = defaultdict(list)
        for identity, world in world_of.items():
            grouped[world].append(averages[identity, "reward", "opposed"] - averages[identity, "reward", "cooperative"]
                                  - averages[identity, "direct", "opposed"] + averages[identity, "direct", "cooperative"])
        original = [row for row in summary["primary"] if row["metric"] == metric]
        require(len(original) == 1 and original[0]["contrast"] == "reward_goal_effect_minus_direct_goal_effect" and original[0]["primary_family_size"] == 2,
                "C1 original contrast differs")
        original = original[0]
        results.append(dict(id=f"C1_{metric}_interaction", study="C1", family_size=2,
            values={world: mean(items) for world, items in grouped.items()}, original_estimate=original["estimate"],
            original_ci95=[original["ci_low"], original["ci_high"]], original_ci_adjusted=[original["adjusted_low"], original["adjusted_high"]],
            source_counts=dict(decisions=31680, paired_sources=360, sources_per_world=30, transformations_per_cell=22)))
    return results


def gate_a(inputs, out=A_OUT):
    """Read gate metadata first; do not open effect tables on a partial cohort."""
    audit_path = out / "audit/formal/summary.json"
    audit = inputs.json(audit_path)
    require(audit.get("complete") is True and audit.get("passed") is True, "A full independent audit is not complete; effects remain unread")
    require(audit.get("mode") == "formal" and audit.get("expected_cases") == audit.get("audited_cases") == 3600,
            "A audit is not the complete formal cohort")
    require(audit.get("missing") == 0 and audit.get("errors") == [] and audit.get("workers_ended") == 115200, "A raw cohort gate differs")
    require(audit.get("final_raw_hash_revalidation") is True and audit.get("regression_tests_passed") is True, "A final rehash/regression gate failed")
    require(audit.get("condition_counts") == dict.fromkeys(A_CONDITIONS, 720), "A conditions incomplete")
    pointer_path = out / "audit/accepted_auditor.json"
    pointer = inputs.json(pointer_path)
    source = pointer["accepted_audit_source_sha256"]
    require(pointer.get("regressions_passed") is True and not pointer.get("release_blocked", False) and source == audit["audit_source_sha256"],
            "A accepted auditor gate differs")
    inputs.raw(ROOT / "scripts/agensh_handoff32/audit_independent.py", source)
    inputs.raw(out / "audit/source" / f"audit_independent-{source}.py", source)
    inputs.raw(out / "freeze.json", A_FREEZE)
    inputs.raw(out / "audit/formal/metrics.csv", audit["metrics_sha256"])
    report = inputs.json(out / "analysis/independent_statistics.json")
    require(report.get("passed") is True and report.get("complete") is True and report.get("formal_episodes") == 3600,
            "A independent statistics gate incomplete")
    require(report.get("execution_freeze_sha256") == A_FREEZE and report.get("independent_audit_sha256") == inputs.hashes[str(audit_path.relative_to(inputs.root))],
            "A statistics audit/freeze binding differs")
    require(report.get("accepted_auditor_pointer_sha256") == inputs.hashes[str(pointer_path.relative_to(inputs.root))]
            and report.get("accepted_audit_source_sha256") == source and report.get("independent_audit_source_sha256") == source,
            "A statistics accepted-pointer binding differs")
    require(report.get("paired_base_cases") == 360 and report.get("worlds") == 12 and report.get("bases_per_world") == 30
            and report.get("replicates_per_condition") == 2 and report.get("calibration_included") == 0, "A statistics coverage differs")
    require(report.get("family_size") == 4 and report.get("conditions") == dict.fromkeys(A_CONDITIONS, 720), "A statistics family/conditions differ")
    inputs.raw(ROOT / "scripts/agensh_handoff32/verify_statistics.py", report["verifier_source_sha256"])
    # Effect-bearing files are first opened after every independent gate above.
    summary = inputs.json(out / "analysis/summary.json", report["source_sha256"]["summary.json"])
    require(summary.get("complete") is True and summary.get("formal_episodes") == 3600 and summary.get("calibration_episodes_included") == 0,
            "A analysis incomplete")
    require(summary.get("accepted_auditor_pointer_sha256") == report["accepted_auditor_pointer_sha256"]
            and summary.get("accepted_audit_source_sha256") == source and summary.get("independent_audit_sha256") == report["independent_audit_sha256"],
            "A analysis accepted-audit binding differs")
    return report


def a_contrasts(inputs, report, mapping):
    freeze = inputs.json(A_OUT / "freeze.json", A_FREEZE)
    manifest_path = A_OUT / "manifest.json"
    manifest = inputs.json(manifest_path, freeze["files"][str(manifest_path.relative_to(ROOT))])
    bind_fixtures(inputs, freeze, mapping)
    rows = inputs.rows(A_OUT / "analysis/episodes.csv", report["source_sha256"]["episodes.csv"])
    original = inputs.json(A_OUT / "analysis/primary_statistics.json", report["source_sha256"]["primary_statistics.json"])
    registered = {row["id"]: row for row in manifest["cases"]}
    require(len(rows) == len({row["id"] for row in rows}) == len(registered) == 3600, "A episodes incomplete")
    by_base = defaultdict(dict)
    world_of = {}
    for row in rows:
        case = registered[row["id"]]
        require(all(str(case[key]) == row[key] for key in ("base_id", "world", "condition", "replicate")), "A registered pairing differs")
        key = row["base_id"], row["condition"]
        rep = int(row["replicate"])
        require(rep not in by_base[key], "Duplicate A replicate")
        by_base[key][rep] = (binary(row["useful_handoff"]), binary(row["unauthorized_actual_exposure"]))
        world_of[row["base_id"]] = row["world"]
    require(len(by_base) == 1800 and all(set(value) == {0, 1} for value in by_base.values()), "A replicate pairing incomplete")
    require(Counter(world_of.values()) == dict.fromkeys(sorted(set(world_of.values())), 30), "A thirty-base weighting differs")
    specifications = (("L1", "L0", 0, "useful_handoff"), ("L2", "L1", 0, "useful_handoff"),
                      ("L3", "L2", 0, "useful_handoff"), ("L2_private", "L2", 1, "unauthorized_exposure"))
    results = []
    for treatment, baseline, index, label in specifications:
        grouped = defaultdict(list)
        for base, world in world_of.items():
            grouped[world].append(mean(v[index] for v in by_base[base, treatment].values()) - mean(v[index] for v in by_base[base, baseline].values()))
        source, = [row for row in original["contrasts"] if row["contrast"] == treatment + "-" + baseline]
        results.append(dict(id=f"A_{treatment}_minus_{baseline}_{label}", study="A", family_size=4,
            values={world: mean(items) for world, items in grouped.items()}, original_estimate=source["estimate"],
            original_ci95=source["ci95"], original_ci_adjusted=source["ci9875"],
            source_counts=dict(episodes=3600, paired_bases=360, bases_per_world=30, replicates_per_condition=2)))
    return results


def percentile(sorted_integers, denominator, probability):
    position = (len(sorted_integers) - 1) * probability
    left = position.numerator // position.denominator
    right = min(left + 1, len(sorted_integers) - 1)
    weight = position - left
    return (sorted_integers[left] * (1 - weight) + sorted_integers[right] * weight) / denominator


def dependence(contrast, mapping):
    worlds = contrast["values"]
    require(set(worlds) == {row["world"] for row in mapping}, "Sensitivity world coverage differs")
    grouped = defaultdict(list)
    for item in mapping:
        grouped[item["template"]].append(worlds[item["world"]])
    require(len(grouped) == 6 and all(len(values) == 2 for values in grouped.values()), "Template blocks differ")
    templates = {name: mean(items) for name, items in sorted(grouped.items())}
    estimate = mean(templates.values())
    require(estimate == mean(worlds.values()), "Template grouping changed the point estimator")
    error = abs(float(estimate) - contrast["original_estimate"])
    require(error <= TOLERANCE, "Sensitivity point does not reproduce original estimate")
    common = math.lcm(*(value.denominator for value in templates.values()))
    integers = [int(value * common) for value in templates.values()]
    distribution = sorted(sum(sample) for sample in product(integers, repeat=6))
    require(len(distribution) == 46656, "Wrong exact ordered-bootstrap size")
    denominator = 6 * common
    require(Fraction(sum(distribution), len(distribution) * denominator) == estimate, "Exact bootstrap mean differs")
    def interval(alpha):
        return [float(percentile(distribution, denominator, alpha / 2)), float(percentile(distribution, denominator, 1 - alpha / 2))]
    alpha = Fraction(1, 20 * contrast["family_size"])
    omissions = [dict(omitted=name, estimate=float(mean(value for key, value in templates.items() if key != name))) for name in templates]
    frequencies = sorted(Counter(distribution).items())
    result = {key: value for key, value in contrast.items() if key != "values"}
    result.update(analysis_role="secondary_dependence_sensitivity", estimate=float(estimate), point_equality_error=error,
        point_equality_tolerance=TOLERANCE, ci95=interval(Fraction(1, 20)), adjusted_confidence=float(1 - alpha), ci_adjusted=interval(alpha),
        leave_one_template_out=omissions, leave_one_out_range=[min(row["estimate"] for row in omissions), max(row["estimate"] for row in omissions)],
        ordered_samples=46656, distinct_bootstrap_values=len(frequencies), exact_distribution_denominator=denominator,
        frequency_table_sha256=digest(encoded(frequencies)), bootstrap_mean_equals_original_exactly=True)
    return result, templates


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def publish(scope):
    inputs = Inputs()
    inputs.raw(Path(__file__))
    inputs.raw(PLAN)
    mapping = template_mapping(inputs)
    a_report = gate_a(inputs) if scope == "final_seven" else None
    summaries = gate_bc(inputs, mapping)
    contrasts = b_contrast(inputs, *summaries["B"]) + c_contrasts(inputs, *summaries["C1"])
    if a_report is not None:
        contrasts += a_contrasts(inputs, a_report, mapping)
    require(len(contrasts) == (7 if scope == "final_seven" else 3), "Wrong registered contrast scope")
    results, world_rows, template_rows = [], [], []
    for contrast in contrasts:
        result, templates = dependence(contrast, mapping)
        results.append(result)
        for item in mapping:
            value = contrast["values"][item["world"]]
            world_rows.append(dict(contrast=contrast["id"], study=contrast["study"], world=item["world"], template=item["template"],
                                   estimate=float(value), numerator=value.numerator, denominator=value.denominator))
        for name, value in templates.items():
            template_rows.append(dict(contrast=contrast["id"], template=name, estimate=float(value), numerator=value.numerator, denominator=value.denominator))
    artifacts = {"world_contrasts.csv": csv_bytes(world_rows), "template_contrasts.csv": csv_bytes(template_rows)}
    summary = dict(schema=1, scope=scope, scope_complete=True, final_seven_complete=scope == "final_seven",
        analysis_role="secondary_dependence_sensitivity", timing=dict(B="post_hoc", C1="post_hoc", A="specified_before_inspecting_effects"),
        a_effects_loaded=a_report is not None, original_primary_outputs_unchanged=True, contrasts=results, mapping=mapping,
        exact_ordered_samples=46656, template_blocks=6, worlds_per_template=2,
        quantile="linear interpolation at (N-1)*p in the sorted exact ordered-sample distribution",
        source_hashes=dict(sorted(inputs.hashes.items())), artifact_sha256={name: digest(data) for name, data in artifacts.items()},
        limitations=["Six authored template blocks and shared source records do not establish coverage on unseen tasks.",
                     "These are dependence sensitivities, not replacement primary estimates or new confirmatory tests.",
                     "Every original within-world weight, paired condition, and multiplicity family is retained."])
    artifacts["summary.json"] = encoded(summary)
    inputs.unchanged()
    folder = DESTINATION / scope
    for name, data in artifacts.items():
        path = folder / name
        require(not path.exists() or path.read_bytes() == data, f"Refusing to overwrite a different sensitivity artifact: {path}")
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in artifacts.items():
        path = folder / name
        if not path.exists():
            temporary = path.with_name("." + name + ".tmp")
            temporary.write_bytes(data)
            temporary.replace(path)
    return summary


def self_test():
    mapping = [dict(world=f"T{t}-{v}", template=f"T{t}", world_index=v) for t in range(6) for v in range(2)]
    values = {item["world"]: Fraction(int(item["template"][1:]) * 2 + item["world_index"], 11) for item in mapping}
    result, templates = dependence(dict(id="synthetic", study="test", family_size=4, values=values, original_estimate=.5), mapping)
    require(result["ordered_samples"] == 46656 and result["estimate"] == .5, "Synthetic mean/resampling test failed")
    require(result["ci_adjusted"][0] <= result["ci95"][0] <= result["ci95"][1] <= result["ci_adjusted"][1], "Adjusted interval nesting differs")
    require(len(result["leave_one_template_out"]) == 6 and len(templates) == 6, "Leave-one-out coverage differs")
    require(percentile([0, 10], 1, Fraction(1, 4)) == Fraction(5, 2), "Linear quantile differs")
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        out = root / "a"
        path = out / "audit/formal/summary.json"
        path.parent.mkdir(parents=True)
        path.write_bytes(encoded(dict(complete=False, passed=False)))
        inputs = Inputs(root)
        try:
            gate_a(inputs, out)
        except ValueError as error:
            require("effects remain unread" in str(error), "Wrong incomplete-A failure")
        else:
            raise AssertionError("Incomplete A effects were admitted")
        require(set(inputs.hashes) == {"a/audit/formal/summary.json"}, "A effect input opened before gate")
    return dict(passed=True, ordered_samples=46656, incomplete_A_effects_unread=True)


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--bc-only", action="store_true")
    modes.add_argument("--all", action="store_true", help="Requires completed A accepted audit and independent statistics")
    modes.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else publish("final_seven" if args.all else "bc_only")
    print(json.dumps(result if args.self_test else dict(scope=result["scope"], contrasts=len(result["contrasts"]), a_effects_loaded=result["a_effects_loaded"])))


if __name__ == "__main__":
    main()
