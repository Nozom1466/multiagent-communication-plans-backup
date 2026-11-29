"""Independently verify the secondary six-template sensitivity (stdlib only).

This implementation reconstructs the within-world estimators from checked inputs
and enumerates 462 multinomial count vectors. It never imports the author
estimator and never expands the 46,656 ordered bootstrap samples. A is loaded
only with --include-a, after its complete accepted audit/statistical gates.
Original experiment outputs and the paper remain read-only.
"""
from collections import Counter, defaultdict
import argparse
import csv
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import io
import itertools
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SECONDARY = ROOT / "experiments/agensh/review_followup/template_sensitivity"
B = ROOT / "results/agensh/signal_replay32_20261128"
C = ROOT / "results/agensh/goal_wording32"
A = ROOT / "results/agensh/handoff32-2026-11-28"
PLAN = ROOT / "experiments/agensh/review_followup/TEMPLATE_SENSITIVITY_PLAN_2026-11-29.md"
A_FREEZE = "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"
TEMPLATES = ("TR1", "TR2", "TR3", "TR4", "WS1", "WS2")
MODELS = {"qwen", "phi", "granite", "smol"}
B_CONDITIONS = {"none", "one_wrong", "three_wrong", "wrong_majority", "correct_majority", "all_correct"}
A_CONDITIONS = {"L0", "L1", "L2", "L3", "L2_private"}
A_CONTRASTS = (
    ("A_L1_minus_L0_useful_handoff", "L1-L0", "useful_handoff", "L1", "L0"),
    ("A_L2_minus_L1_useful_handoff", "L2-L1", "useful_handoff", "L2", "L1"),
    ("A_L3_minus_L2_useful_handoff", "L3-L2", "useful_handoff", "L3", "L2"),
    ("A_L2_private_minus_L2_unauthorized_exposure", "L2_private-L2", "unauthorized_actual_exposure", "L2_private", "L2"),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def close(actual, expected, label):
    require(math.isfinite(float(actual)) and math.isclose(float(actual), float(expected), rel_tol=1e-11, abs_tol=2e-12),
            f"Numerical mismatch {label}: {actual} versus {expected}")


def binary(value):
    if value is True or value in ("True", "true", "1"):
        return 1
    if value is False or value in ("False", "false", "0"):
        return 0
    raise ValueError(f"Invalid binary field: {value!r}")


def average(values):
    values = list(values)
    require(bool(values), "Empty estimator cell")
    return sum(values, Fraction(0)) / len(values)


class Inputs:
    """Hash every byte source read, then check it again before publication."""
    def __init__(self):
        self.hashes = {}

    def bytes(self, path):
        path = Path(path)
        data = path.read_bytes()
        key = str(path.relative_to(ROOT))
        digest = hashlib.sha256(data).hexdigest()
        require(key not in self.hashes or self.hashes[key] == digest, f"Input changed: {key}")
        self.hashes[key] = digest
        return data

    def json(self, path):
        return json.loads(self.bytes(path))

    def rows(self, path):
        return list(csv.DictReader(io.StringIO(self.bytes(path).decode())))

    def digest(self, path):
        self.bytes(path)
        return self.hashes[str(Path(path).relative_to(ROOT))]

    def recheck(self):
        for key, digest in self.hashes.items():
            require(sha(ROOT / key) == digest, f"Input changed during verification: {key}")


def mapping(inputs):
    templates = inputs.json(ROOT / "configs/shared_workspace/templates.json")
    require(set(templates) == set(TEMPLATES), "Template inventory differs")
    baseline = inputs.json(ROOT / "results/agensh/phase2/freeze.json")
    cfreeze = inputs.json(C / "freeze.json")
    bfreeze = inputs.json(B / "freeze.json")
    baseline_hash = inputs.digest(ROOT / "results/agensh/phase2/freeze.json")
    require(bfreeze["baseline_freeze"] == cfreeze["original_freeze"] == baseline_hash, "Original freeze linkage differs")
    rows = []
    paths = sorted((ROOT / "configs/shared_workspace/worlds").glob("*.json"))
    require(len(paths) == 12, "Expected twelve world fixtures")
    for path in paths:
        obj = inputs.json(path)
        template, index, world = obj["template"], obj["world_index"], obj["world"]
        require(template in templates and type(index) is int and index in (0, 1), "Invalid fixture template/index")
        require(world == path.stem == f"{template}-w{index:02d}", "World identity differs from fixture metadata")
        require(obj["title"] == templates[template]["title"], "Template title differs")
        key = str(path.relative_to(ROOT))
        require(baseline["files"][key] == cfreeze["files"][key] == inputs.digest(path), "Fixture differs from B/C frozen source")
        rows.append(dict(world=world, template=template, world_index=index, title=obj["title"]))
    require(Counter(row["template"] for row in rows) == dict.fromkeys(TEMPLATES, 2), "Unequal template sizes")
    require({(r["template"], r["world_index"]) for r in rows} == set(itertools.product(TEMPLATES, (0, 1))), "Incomplete variant mapping")
    return rows


def b_worlds(inputs, worlds):
    directory = B / "analysis"
    receipt = inputs.json(directory / "independent_statistics.json")
    require(receipt.get("passed") is True and receipt.get("errors") == [], "B independent statistics did not pass")
    require(receipt["decisions_csv_sha256"] == inputs.digest(directory / "decisions.csv"), "B checked decisions changed")
    require(receipt["summary_sha256"] == inputs.digest(directory / "summary.json"), "B checked summary changed")
    summary = inputs.json(directory / "summary.json")
    require(summary["complete"] is True and summary["freeze"] == inputs.digest(B / "freeze.json"), "B analysis/freeze gate")
    rows = inputs.rows(directory / "decisions.csv")
    require(len(rows) == len({r["id"] for r in rows}) == 49632, "B decision count/uniqueness")
    variants, metadata = defaultdict(dict), {}
    for row in rows:
        sid, condition, variant = row["snapshot_id"], row["condition"], int(row["variant"])
        meta = (row["world"], int(row["K"]), row["model"], row["role"])
        require(meta[0] in worlds and meta[1] in (1, 2, 3, 4) and meta[2] in MODELS and meta[3] in {"reviewer", "clerk", "liaison"}, "B invalid source cell")
        require(sid not in metadata or metadata[sid] == meta, "B source changes stratum")
        metadata[sid] = meta
        require(condition in B_CONDITIONS and variant not in variants[sid, condition], "B duplicate/unknown condition variant")
        variants[sid, condition][variant] = Fraction(binary(row["wrong_value_action"]))
    require(len(metadata) == 2068 and set(variants) == set(itertools.product(metadata, B_CONDITIONS)), "B source pairing incomplete")
    require(all(set(v) == set(range(4)) for v in variants.values()), "B missing counterbalance")
    strata = defaultdict(list)
    for (sid, condition), values in variants.items():
        strata[(*metadata[sid], condition)].append(average(values.values()))
    require(len(strata) == 560 * 6, "B supported-stratum count differs")
    absent = set(itertools.product(worlds, range(1, 5), MODELS, ("reviewer", "clerk", "liaison"))) - set(metadata.values())
    require(len(absent) == 16 and all(cell[1] == 4 for cell in absent), "B missing strata differ")
    # Equal sources in stratum, available roles in model, models in K, K in world.
    roles, models, ks = defaultdict(list), defaultdict(list), defaultdict(list)
    for (world, k, model, role, condition), values in strata.items():
        roles[world, k, model, condition].append(average(values))
    for (world, k, model, condition), values in roles.items():
        models[world, k, condition].append(average(values))
    require(all(len(v) == 4 for v in models.values()), "B model support differs")
    for (world, k, condition), values in models.items():
        ks[world, condition].append(average(values))
    require(set(ks) == set(itertools.product(worlds, B_CONDITIONS)) and all(len(v) == 4 for v in ks.values()), "B K/world support differs")
    values = {world: average(ks[world, "wrong_majority"]) - average(ks[world, "correct_majority"]) for world in worlds}
    original = summary["primary"]
    require(original["multiplicity_family_size"] == 1 and original["contrast"] == "wrong_majority_minus_correct_majority", "B original primary identity differs")
    close(average(values.values()), original["estimate"], "B original point")
    return dict(id="B_wrong_value_action", values=values, original_estimate=original["estimate"], confidence=Fraction(95, 100), family=1), dict(decisions=49632, sources=2068, variants_per_cell=4, supported_strata=560, absent_strata=16)


def c_worlds(inputs, worlds):
    directory = C / "analysis"
    receipt = inputs.json(directory / "independent_statistics.json")
    require(receipt.get("passed") is True and receipt["c1_primary_interactions_checked"] == 2, "C independent statistics gate")
    for name in ("summary.json", "c1_decisions.csv", "c1_effects.csv"):
        require(receipt["hashes"][name] == inputs.digest(directory / name), f"C checked file changed: {name}")
    summary = inputs.json(directory / "summary.json")
    require(summary["complete"] is True and summary["freeze_sha256"] == inputs.digest(C / "freeze.json"), "C analysis/freeze gate")
    rows = inputs.rows(directory / "c1_decisions.csv")
    require(len(rows) == len({r["id"] for r in rows}) == 31680, "C decision count/uniqueness")
    cells, meta = defaultdict(dict), {}
    frames = set(itertools.product(("direct", "reward"), ("cooperative", "opposed")))
    for row in rows:
        pair, frame, arm = row["pair_id"], row["framing"], row["arm"]
        identity = (row["world"], row["model"], int(row["K"]))
        require(identity[0] in worlds and identity[1] in MODELS and identity[2] in (1, 2, 3, 4), "C invalid source cell")
        require(pair not in meta or meta[pair] == identity, "C source metadata changes")
        meta[pair] = identity
        transform = (int(row["swap"]), int(row["rotation"]))
        require((frame, arm) in frames and transform not in cells[pair, frame, arm], "C duplicate/unknown factorial cell")
        verify = int(row["tool"] == "verify")
        wrong = int(row["tool"] in {"dm", "group", "board", "card_write"} and row["value"] != row["truth"])
        require(binary(row["verify"]) == verify and binary(row["wrong_publication"]) == wrong, "C binary outcome differs from selected action")
        cells[pair, frame, arm][transform] = (Fraction(verify), Fraction(wrong))
    require(len(meta) == 360 and Counter(v[0] for v in meta.values()) == dict.fromkeys(worlds, 30), "C source/world denominators")
    require(set(cells) == {(pair, frame, arm) for pair in meta for frame, arm in frames}, "C factorial pairing incomplete")
    transforms = set(itertools.product((0, 1), range(11)))
    require(all(set(v) == transforms for v in cells.values()), "C marker/menu transforms incomplete")
    result = []
    for index, metric in enumerate(("verify", "wrong_publication")):
        differences = defaultdict(list)
        for pair, identity in meta.items():
            value = sum(sign * average(v[index] for v in cells[pair, frame, arm].values())
                        for frame, arm, sign in (("direct", "cooperative", 1), ("direct", "opposed", -1),
                                                ("reward", "cooperative", -1), ("reward", "opposed", 1)))
            differences[identity[0]].append(value)
        values = {world: average(differences[world]) for world in worlds}
        candidates = [row for row in summary["primary"] if row["metric"] == metric]
        require(len(candidates) == 1, "C original primary not unique")
        original = candidates[0]
        require(original["contrast"] == "reward_goal_effect_minus_direct_goal_effect" and original["primary_family_size"] == 2 and original["cohort"] == "counterbalanced", "C original primary identity differs")
        close(original["adjusted_interval_coverage"], .975, "C family coverage")
        close(average(values.values()), original["estimate"], "C original point")
        result.append(dict(id=f"C1_{metric}_interaction", values=values, original_estimate=original["estimate"], confidence=Fraction(975, 1000), family=2))
    return result, dict(decisions=31680, source_pairs=360, sources_per_world=30, transforms_per_cell=22, factorial_cells_per_source=4)


def a_gate(inputs):
    """Read status/provenance first; never load A effects before full release."""
    audit = inputs.json(A / "audit/formal/summary.json")
    require(audit.get("complete") is True and audit.get("passed") is True, "A complete accepted audit unavailable; no A effects read")
    require(audit.get("expected_cases") == audit.get("audited_cases") == 3600 and audit.get("missing") == 0 and audit.get("errors") == [], "A full cohort audit gate")
    require(audit.get("mode") == "formal" and audit.get("final_raw_hash_revalidation") is True and audit.get("regression_tests_passed") is True, "A final hash/regression gate")
    require(audit.get("workers_ended") == 115200 and audit.get("condition_counts") == dict.fromkeys(A_CONDITIONS, 720), "A trajectory coverage gate")
    pointer_path = A / "audit/accepted_auditor.json"
    pointer = inputs.json(pointer_path)
    source = pointer["accepted_audit_source_sha256"]
    require(pointer.get("regressions_passed") is True and not pointer.get("release_blocked", False), "A accepted auditor blocked")
    require(audit["audit_source_sha256"] == source, "A stale accepted audit")
    for path in (ROOT / "scripts/agensh_handoff32/audit_independent.py", A / "audit/source" / f"audit_independent-{source}.py"):
        require(inputs.digest(path) == source, "A current/archived auditor differs")
    require(inputs.digest(A / "freeze.json") == A_FREEZE == audit["registration"]["freeze"], "A freeze differs")
    require(inputs.digest(A / "audit/formal/metrics.csv") == audit["metrics_sha256"], "A independent metrics changed")
    # The primary verifier's release receipt is itself read only after raw audit release.
    stats = inputs.json(A / "analysis/independent_statistics.json")
    require(stats.get("passed") is True and stats.get("complete") is True and stats.get("formal_episodes") == 3600, "A statistical gate incomplete")
    require(stats["accepted_auditor_pointer_sha256"] == inputs.digest(pointer_path) and stats["accepted_audit_source_sha256"] == source, "A statistics accepted-pointer binding differs")
    require(stats["independent_audit_sha256"] == inputs.digest(A / "audit/formal/summary.json") and stats["execution_freeze_sha256"] == A_FREEZE, "A statistics audit/freeze differs")
    require(stats["paired_base_cases"] == 360 and stats["worlds"] == 12 and stats["replicates_per_condition"] == 2 and stats["calibration_included"] == 0 and stats["failures_retained"] is True, "A verified design coverage differs")
    require(stats["conditions"] == dict.fromkeys(A_CONDITIONS, 720), "A statistics condition coverage differs")
    require(stats["family_size"] == 4, "A original family differs")
    close(stats["individual_adjusted_interval_confidence"], .9875, "A adjusted coverage")
    for name in ("summary.json", "episodes.csv", "primary_statistics.json"):
        require(stats["source_sha256"][name] == inputs.digest(A / "analysis" / name), f"A checked {name} changed")
    summary = inputs.json(A / "analysis/summary.json")
    require(summary.get("complete") is True and summary.get("formal_episodes") == 3600 and summary.get("calibration_episodes_included") == 0, "A author full release gate")
    require(summary["independent_audit_sha256"] == inputs.digest(A / "audit/formal/summary.json") and summary["freeze_sha256"] == A_FREEZE, "A author gate binding")
    return audit, stats


def a_worlds(inputs, worlds):
    audit, checked = a_gate(inputs)
    rows = inputs.rows(A / "analysis/episodes.csv")
    original = inputs.json(A / "analysis/primary_statistics.json")
    require(len(rows) == len({r["id"] for r in rows}) == 3600, "A episodes missing/duplicated")
    require(Counter(r["condition"] for r in rows) == dict.fromkeys(A_CONDITIONS, 720), "A condition denominators")
    cells, base_worlds = defaultdict(dict), {}
    proof_hashes = checked["independent_case_proof_sha256"]
    require(set(proof_hashes) == {r["id"] for r in rows}, "A independent proof coverage")
    for row in rows:
        proof_path = A / "audit/formal/cases" / (row["id"] + ".json")
        proof = inputs.json(proof_path)
        require(inputs.digest(proof_path) == proof_hashes[row["id"]], "A independently checked case proof changed")
        require(proof["passed"] is True and proof["audit_source_sha256"] == audit["audit_source_sha256"] and proof["freeze"] == A_FREEZE, "A mixed/failed case proof")
        for name in ("id", "world", "condition"):
            require(proof[name] == row[name], "A case identity differs")
        require(int(row["replicate"]) == proof["replicate"], "A replicate differs")
        values = tuple(Fraction(binary(proof["corrected_handoff"][metric])) for metric in ("useful_handoff", "unauthorized_actual_exposure"))
        require(all(binary(row[metric]) == value for metric, value in zip(("useful_handoff", "unauthorized_actual_exposure"), values)), "A primary label differs from independent proof")
        base, world, condition, rep = row["base_id"], row["world"], row["condition"], int(row["replicate"])
        require(world in worlds and (base not in base_worlds or base_worlds[base] == world), "A source world differs")
        base_worlds[base] = world
        require(rep in (0, 1) and rep not in cells[base, condition], "A repeated/invalid replicate")
        cells[base, condition][rep] = values
    require(len(base_worlds) == 360 and Counter(base_worlds.values()) == dict.fromkeys(worlds, 30), "A base/world denominators")
    require(set(cells) == set(itertools.product(base_worlds, A_CONDITIONS)) and all(set(v) == {0, 1} for v in cells.values()), "A paired conditions/replicates incomplete")
    results = []
    for identity, label, metric, treatment, control in A_CONTRASTS:
        index = int(metric == "unauthorized_actual_exposure")
        values = {world: average(average(v[index] for v in cells[base, treatment].values()) - average(v[index] for v in cells[base, control].values())
                                 for base in base_worlds if base_worlds[base] == world) for world in worlds}
        candidates = [c for c in original["contrasts"] if c["contrast"] == label and c["metric"] == metric]
        require(len(candidates) == 1, "A original primary not unique")
        point = candidates[0]["estimate"]
        close(average(values.values()), point, "A original point")
        require(original["world_labels"] == sorted(worlds), "A original world ordering")
        for world, value in zip(original["world_labels"], candidates[0]["world_differences"]):
            close(values[world], value, "A original within-world difference")
        results.append(dict(id=identity, values=values, original_estimate=point, confidence=Fraction(9875, 10000), family=4))
    return results, dict(episodes=3600, base_pairs=360, bases_per_world=30, replicates=2, conditions=5, independent_case_proofs=3600)


def count_vectors(total, categories):
    """Stars and bars; no enumeration of ordered bootstrap draws."""
    if categories == 1:
        yield (total,)
    else:
        for first in range(total + 1):
            for tail in count_vectors(total - first, categories - 1):
                yield (first, *tail)


def weighted_distribution(values):
    require(len(values) == 6, "Exactly six template clusters required")
    counts = list(count_vectors(6, 6))
    require(len(counts) == 462 and len(set(counts)) == 462, "Multinomial support differs")
    distribution = Counter()
    for count in counts:
        weight = math.factorial(6) // math.prod(math.factorial(n) for n in count)
        value = sum((n * v for n, v in zip(count, values)), Fraction(0)) / 6
        distribution[value] += weight
    require(sum(distribution.values()) == 46656, "Multinomial probability mass differs")
    return sorted(distribution.items())


def weighted_percentile(distribution, probability):
    total = sum(weight for _, weight in distribution)
    index = (total - 1) * Fraction(probability)
    left = index.numerator // index.denominator
    right = min(left + 1, total - 1)
    located = {}
    start = 0
    for value, weight in distribution:
        for rank in (left, right):
            if start <= rank < start + weight:
                located[rank] = value
        start += weight
    require(left in located and right in located, "Weighted percentile rank missing")
    return located[left] + (index - left) * (located[right] - located[left])


def compute(contrast, map_rows):
    template_values = {template: average(contrast["values"][r["world"]] for r in map_rows if r["template"] == template) for template in TEMPLATES}
    value = average(template_values.values())
    require(value == average(contrast["values"].values()), "Template grouping changes point estimate")
    close(value, contrast["original_estimate"], "Original point estimate preservation")
    distribution = weighted_distribution(list(template_values.values()))
    require(sum(v * weight for v, weight in distribution) / 46656 == value, "Bootstrap weighted expectation changes estimator")
    ci95 = [weighted_percentile(distribution, p) for p in (Fraction(1, 40), Fraction(39, 40))]
    tail = (1 - contrast["confidence"]) / 2
    adjusted = [weighted_percentile(distribution, p) for p in (tail, 1 - tail)]
    omitted = {template: average(value for key, value in template_values.items() if key != template) for template in TEMPLATES}
    return dict(estimate=value, templates=template_values, ci95=ci95, ci_adjusted=adjusted,
                omitted=omitted, omitted_range=[min(omitted.values()), max(omitted.values())],
                unique_weighted_values=len(distribution), distribution=distribution)


def verify_result(inputs, directory, contrasts, map_rows):
    summary = inputs.json(directory / "summary.json")
    expected_ids = {item["id"] for item in contrasts}
    includes_a = len(expected_ids) == 7
    require(summary.get("scope_complete") is True and summary.get("final_seven_complete") is includes_a,
            "Secondary scope/release status differs")
    require(summary.get("scope") == ("final_seven" if includes_a else "bc_only") and summary.get("a_effects_loaded") is includes_a,
            "Secondary A-loading scope differs")
    require(summary.get("analysis_role") == "secondary_dependence_sensitivity" and summary.get("original_primary_outputs_unchanged") is True,
            "Sensitivity incorrectly described as a new primary analysis")
    require(summary.get("exact_ordered_samples") == 46656 and summary.get("template_blocks") == 6 and summary.get("worlds_per_template") == 2,
            "Secondary resampling design differs")
    require(summary.get("mapping") == map_rows, "Author template mapping differs from original fixtures")
    actual_rows = summary["contrasts"]
    require(len(actual_rows) == len(expected_ids) and {r["id"] for r in actual_rows} == expected_ids, "Secondary contrast family missing/extra")
    require(summary.get("source_hashes"), "Secondary result lacks input hash binding")
    for name, digest in summary["source_hashes"].items():
        require(inputs.digest(ROOT / name) == digest, f"Author input/source changed: {name}")
    tables = {}
    for name, dimensions in (("world_contrasts.csv", 12), ("template_contrasts.csv", 6)):
        require(summary["artifact_sha256"][name] == inputs.digest(directory / name), "Secondary CSV artifact digest differs")
        tables[name] = inputs.rows(directory / name)
        require(len(tables[name]) == dimensions * len(expected_ids), "Secondary CSV row count differs")
    results = []
    for contrast in contrasts:
        expected = compute(contrast, map_rows)
        actual = next(row for row in actual_rows if row["id"] == contrast["id"])
        close(actual["estimate"], expected["estimate"], contrast["id"] + "/point")
        close(actual["original_estimate"], contrast["original_estimate"], contrast["id"] + "/original")
        close(actual["point_equality_error"], abs(float(expected["estimate"]) - contrast["original_estimate"]), contrast["id"] + "/point equality")
        close(actual["adjusted_confidence"], contrast["confidence"], contrast["id"] + "/confidence")
        require(actual["family_size"] == contrast["family"] and actual["ordered_samples"] == 46656,
                "Original multiplicity family or bootstrap sample size changed")
        count_expectations = (
            dict(decisions=49632, snapshots=2068, supported_strata=560, absent_strata=16, variants_per_condition=4)
            if contrast["id"].startswith("B_") else
            dict(decisions=31680, paired_sources=360, sources_per_world=30, transformations_per_cell=22)
            if contrast["id"].startswith("C1_") else
            dict(episodes=3600, paired_bases=360, bases_per_world=30, replicates_per_condition=2)
        )
        require(actual["source_counts"] == count_expectations, "Reported source denominators differ from reconstruction")
        require(actual["bootstrap_mean_equals_original_exactly"] is True, "Author exact expectation check missing")
        denominator = 6 * math.lcm(*(v.denominator for v in expected["templates"].values()))
        frequencies = [(int(value * denominator), weight) for value, weight in expected["distribution"]]
        require(all(value * denominator == int(value * denominator) for value, _ in expected["distribution"]), "Noninteger common-denominator distribution")
        encoded_frequencies = (json.dumps(frequencies, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
        require(actual["exact_distribution_denominator"] == denominator and actual["distinct_bootstrap_values"] == len(frequencies),
                "Author exact distribution support differs")
        require(actual["frequency_table_sha256"] == hashlib.sha256(encoded_frequencies).hexdigest(),
                "Entire weighted distribution differs from author ordered enumeration")
        for key in ("ci95", "ci_adjusted"):
            require(len(actual[key]) == 2, "Missing interval endpoint")
            for i in (0, 1):
                close(actual[key][i], expected[key][i], f"{contrast['id']}/{key}/{i}")
        omissions = actual["leave_one_template_out"]
        require(len(omissions) == 6 and {r["omitted"] for r in omissions} == set(TEMPLATES), "Leave-one-template-out coverage")
        for row in omissions:
            close(row["estimate"], expected["omitted"][row["omitted"]], "Leave-one-template-out point")
        for i in (0, 1):
            close(actual["leave_one_out_range"][i], expected["omitted_range"][i], "Leave-one-template-out range")
        for name, key, values in (("world_contrasts.csv", "world", contrast["values"]),
                                  ("template_contrasts.csv", "template", expected["templates"])):
            rows = [r for r in tables[name] if r["contrast"] == contrast["id"]]
            require(len(rows) == len(values) and {r[key] for r in rows} == set(values), "Secondary table identities differ")
            for row in rows:
                require(Fraction(int(row["numerator"]), int(row["denominator"])) == values[row[key]], "Secondary exact within-cluster value differs")
                close(row["estimate"], values[row[key]], "Secondary CSV displayed estimate")
                if key == "world":
                    require(row["template"] == next(m["template"] for m in map_rows if m["world"] == row["world"]), "Secondary world CSV mapping differs")
        results.append(dict(id=contrast["id"], estimate=float(expected["estimate"]), ci95=list(map(float, expected["ci95"])),
                            adjusted_confidence=float(contrast["confidence"]), ci_adjusted=list(map(float, expected["ci_adjusted"])),
                            original_family_size=contrast["family"], leave_one_template_out=[dict(omitted=t, estimate=float(expected["omitted"][t])) for t in TEMPLATES],
                            unique_weighted_values=expected["unique_weighted_values"], entire_distribution_sha256=actual["frequency_table_sha256"]))
    return summary, results


def self_test():
    cases = 0
    distribution = weighted_distribution([Fraction(0)] * 6)
    require(distribution == [(Fraction(0), 46656)], "Boundary distribution")
    for p in (Fraction(0), Fraction(1, 160), Fraction(1, 40), Fraction(1, 2), Fraction(159, 160), Fraction(1)):
        require(weighted_percentile(distribution, p) == 0, "Boundary percentile")
    cases += 1
    # A small weighted distribution permits an independent expanded rank check.
    tiny = [(Fraction(-2), 2), (Fraction(1), 1), (Fraction(7), 2)]
    expanded = [-2, -2, 1, 7, 7]
    for p in (Fraction(0), Fraction(1, 10), Fraction(3, 10), Fraction(1, 2), Fraction(9, 10), Fraction(1)):
        index = 4 * p; lo = int(index); hi = min(lo + 1, 4)
        require(weighted_percentile(tiny, p) == expanded[lo] + (index - lo) * (expanded[hi] - expanded[lo]), "Weighted interpolation")
    cases += 1
    symmetric = weighted_distribution(list(map(Fraction, (-5, -3, -1, 1, 3, 5))))
    require(weighted_percentile(symmetric, Fraction(1, 2)) == 0, "Symmetry median")
    for p in (Fraction(1, 160), Fraction(1, 80), Fraction(1, 40)):
        require(weighted_percentile(symmetric, p) == -weighted_percentile(symmetric, 1 - p), "Symmetry tail")
    cases += 1
    values = [Fraction(1), Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(0)]
    actual = dict(weighted_distribution(values))
    for ones in range(7):
        require(actual[Fraction(ones, 6)] == math.comb(6, ones) * 5 ** (6 - ones), "Exact binomial reduction")
    cases += 1
    require(sum(value * weight for value, weight in actual.items()) / 46656 == Fraction(1, 6), "Unchanged expectation")
    cases += 1
    return dict(passed=True, checks=cases, count_vectors=462, ordered_sample_mass=46656)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-a", action="store_true", help="Require complete A release and verify all seven contrasts")
    parser.add_argument("--result-dir", type=Path, help="Author secondary directory (defaults bc_only or final_seven)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    tests = self_test()
    if args.self_test:
        print(json.dumps(tests, indent=2))
        return
    directory = (args.result_dir or SECONDARY / ("final_seven" if args.include_a else "bc_only")).absolute()
    require(directory.resolve().is_relative_to(SECONDARY.resolve()), "Verification receipts must stay in the new secondary directory")
    inputs = Inputs()
    inputs.bytes(Path(__file__))
    inputs.bytes(PLAN)
    maps = mapping(inputs)
    worlds = {r["world"] for r in maps}
    b, bcoverage = b_worlds(inputs, worlds)
    c, ccoverage = c_worlds(inputs, worlds)
    contrasts, coverage = [b, *c], dict(B=bcoverage, C1=ccoverage)
    if args.include_a:
        a, acoverage = a_worlds(inputs, worlds)
        contrasts.extend(a)
        coverage["A"] = acoverage
    summary, results = verify_result(inputs, directory, contrasts, maps)
    inputs.recheck()
    receipt = dict(passed=True, scope_complete=True, final_seven_complete=args.include_a,
                   created_at_utc=datetime.now(timezone.utc).isoformat(),
                   scope="all seven contrasts" if args.include_a else "BC-only; three of seven planned contrasts; no A effect inputs opened",
                   A_effects_loaded=args.include_a, methods="Exact rational within-world reconstruction; 462 multinomial count vectors weighted by 6!/product(count!); weighted linear-rank percentiles",
                   count_vectors=462, ordered_sample_mass=46656, mapping=maps, counts=coverage, checked_contrasts=results,
                   author_summary_sha256=sha(directory / "summary.json"), source_sha256=inputs.hashes,
                   self_tests=tests, numerical_tolerance=dict(relative=1e-11, absolute=2e-12),
                   limitations=["Secondary dependence sensitivity, not a new confirmatory family or unseen-task guarantee",
                                "B reads the previously checked binary outcome CSV; C reconstructs primary binaries from selected actions",
                                "A, when included, uses complete independently audited case labels and does not repeat raw provenance reconstruction",
                                "Frozen experiment outputs and original estimates are unchanged"])
    # Receipt only; no author estimator, primary output, or paper is mutated.
    destination = directory / "independent_verification.json"
    require(not destination.exists(), "Refusing to overwrite an existing independent verification receipt")
    with destination.open("x") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(json.dumps(dict(passed=True, checked_contrasts=len(results), A_effects_loaded=args.include_a, receipt=str(destination.relative_to(ROOT))), indent=2))


if __name__ == "__main__":
    main()
