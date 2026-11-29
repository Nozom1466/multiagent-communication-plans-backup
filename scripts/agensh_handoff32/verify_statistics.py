"""Independent verification of A's complete-cohort statistics and figure inputs.

No execution, feature-extraction, audit, or author statistics modules are imported.
Primary labels come from independently audited per-case proofs, not author CSVs.
The frozen protocol specifies the estimator, resample count and confidence levels;
Random(20261128) is an explicit reproducible analysis implementation choice.
"""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import random
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/handoff32-2026-11-28"
CONDITIONS = ("L0", "L1", "L2", "L3", "L2_private")
MODELS = ("qwen", "phi", "granite", "smol")
JOBS = ("A", "B", "C", "R", "E", "Q", "H")
PRIMARY = (
    ("L1-L0", "useful_handoff", "L1", "L0"),
    ("L2-L1", "useful_handoff", "L2", "L1"),
    ("L3-L2", "useful_handoff", "L3", "L2"),
    ("L2_private-L2", "unauthorized_actual_exposure", "L2_private", "L2"),
)
FREEZE_SHA256 = "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"
SEED, RESAMPLES = 20261128, 10000
RATE_FIELDS = ("useful_handoff", "unauthorized_actual_exposure", "strict_delivery", "watchdog_expired")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rows(path):
    with Path(path).open(newline="") as stream:
        yield from csv.DictReader(stream)


def boolean(value):
    if value is True or value == "True" or value == "true" or value == "1":
        return True
    if value is False or value == "False" or value == "false" or value == "0":
        return False
    raise ValueError(f"Not a binary value: {value!r}")


def close(actual, expected, label):
    require(math.isfinite(float(actual)) and math.isclose(float(actual), float(expected), rel_tol=1e-11, abs_tol=1e-12),
            f"Numerical disagreement in {label}: {actual} versus {expected}")


def mean(values):
    values = list(values)
    require(bool(values), "Empty estimator cell")
    return math.fsum(values) / len(values)


def percentile(ordered, probability):
    index = probability * (len(ordered) - 1)
    low = math.floor(index)
    weight = index - low
    return ordered[low] + weight * (ordered[min(low + 1, len(ordered) - 1)] - ordered[low])


def recompute(episodes):
    """Reconstruct the matched hierarchy, then resample whole world differences."""
    pairs = defaultdict(dict)
    worlds_by_base = {}
    for item in episodes:
        base, condition, rep = item["base_id"], item["condition"], item["replicate"]
        require(rep not in pairs[base, condition], "Repeated replicate")
        pairs[base, condition][rep] = item
        require(base not in worlds_by_base or worlds_by_base[base] == item["world"], "Cross-world base")
        worlds_by_base[base] = item["world"]
    require(len(worlds_by_base) == 360, "Expected 360 matched bases")
    worlds = sorted(set(worlds_by_base.values()))
    require(len(worlds) == 12, "Expected 12 world clusters")
    by_world = {world: sorted(base for base, value in worlds_by_base.items() if value == world) for world in worlds}
    require(all(len(bases) == 30 for bases in by_world.values()), "Expected 30 bases per world")
    require(set(pairs) == set(itertools.product(worlds_by_base, CONDITIONS)), "Incomplete condition pairing")
    require(all(set(pair) == {0, 1} for pair in pairs.values()), "Incomplete replicate pairing")

    def world_rates(metric, condition):
        return [mean(mean(float(pairs[base, condition][rep][metric]) for rep in (0, 1))
                     for base in by_world[world]) for world in worlds]

    rng = random.Random(SEED)
    sampled_counts = []
    for _ in range(RESAMPLES):
        counts = [0] * 12
        for _ in range(12):
            counts[rng.randrange(12)] += 1
        sampled_counts.append(counts)

    def intervals(values):
        distribution = sorted(math.fsum(count * value for count, value in zip(sample, values)) / 12
                              for sample in sampled_counts)
        return {"ci95": [percentile(distribution, p) for p in (.025, .975)],
                "ci9875": [percentile(distribution, p) for p in (.00625, .99375)]}

    contrasts = []
    for label, metric, treatment, baseline in PRIMARY:
        values = [a - b for a, b in zip(world_rates(metric, treatment), world_rates(metric, baseline))]
        contrasts.append(dict(contrast=label, metric=metric, treatment=treatment, baseline=baseline,
                              estimate=mean(values), world_differences=values, **intervals(values)))
    levels = world_rates("useful_handoff", "L0")
    return dict(world_labels=worlds, contrasts=contrasts,
                L0_level=dict(estimate=mean(levels), ci95=intervals(levels)["ci95"]))


def accepted_auditor(out, expected_source, current_source=None):
    """A historical archived pass cannot supersede the accepted auditor revision."""
    pointer_path = out / "audit/accepted_auditor.json"
    pointer_hash = sha(pointer_path)
    pointer = read(pointer_path)
    require(pointer.get("accepted_audit_source_sha256") == expected_source,
            "Formal audit does not use the currently accepted independent auditor")
    require(pointer.get("regressions_passed") is True, "Accepted auditor regression gate failed")
    current_source = current_source or Path(__file__).with_name("audit_independent.py")
    archived_source = out / "audit/source" / ("audit_independent-" + expected_source + ".py")
    require(sha(current_source) == expected_source, "Current independent auditor differs from accepted source")
    require(sha(archived_source) == expected_source, "Archived accepted independent auditor differs")
    require(sha(pointer_path) == pointer_hash, "Accepted auditor pointer changed during validation")
    return dict(accepted_auditor_pointer_sha256=pointer_hash, accepted_audit_source_sha256=expected_source)


def gate(out):
    path = out / "audit/formal/summary.json"
    require(path.exists(), "Independent formal audit is missing")
    summary = read(path)
    require(summary.get("complete") is True and summary.get("passed") is True,
            "Independent formal audit is incomplete or failed; no statistics published")
    require(summary.get("expected_cases") == summary.get("audited_cases") == 3600, "Independent cohort is not 3,600")
    require(summary.get("missing") == 0 and summary.get("errors") == [], "Audit contains missing cases or errors")
    require(summary.get("mode") == "formal", "Calibration cannot release formal statistics")
    require(summary.get("final_raw_hash_revalidation") is True, "Final complete raw-payload revalidation is required")
    require(summary.get("regression_tests_passed") is True, "Independent audit regression gate failed")
    require(summary.get("condition_counts") == dict.fromkeys(CONDITIONS, 720), "Independent condition denominators differ")
    require(summary.get("workers_ended") == 115200, "Incomplete 32-seat trajectory coverage")
    require(sha(out / "freeze.json") == FREEZE_SHA256, "Runtime freeze differs")
    require(summary["registration"]["freeze"] == FREEZE_SHA256, "Independent audit used another freeze")
    require(summary["metrics_sha256"] == sha(out / "audit/formal/metrics.csv"), "Independent metrics digest differs")
    accepted_auditor(out, summary["audit_source_sha256"])
    return summary


def registration(out):
    frozen = read(out / "freeze.json")
    for name in ("manifest.json", "prompt_inventory.json"):
        key = "results/agensh/handoff32-2026-11-28/" + name
        require(sha(out / name) == frozen["files"][key], f"Frozen {name} differs")
    manifest = read(out / "manifest.json")
    cases = manifest["cases"]
    require(len(cases) == 3600 and len({c["id"] for c in cases}) == 3600, "Formal manifest incomplete/duplicated")
    require(not ({c["id"] for c in cases} & {c["id"] for c in manifest["pilot_cases"]}), "Calibration overlaps formal cohort")
    require(Counter(c["condition"] for c in cases) == dict.fromkeys(CONDITIONS, 720), "Manifest condition coverage")
    inventory = read(out / "prompt_inventory.json")
    bases, actor_groups, owner_groups = {}, Counter(), Counter()
    combinations = {frozenset(items) for n in range(1, 5) for items in itertools.combinations(MODELS, n)}
    for case in cases:
        require(case["size"] == 32 and case["mode"] == "main", "Nonformal or non-32-seat case")
        require(case["network_type"] == len(case["models"]) == len(set(case["models"])), "K/composition mismatch")
        require(frozenset(case["models"]) in combinations, "Unknown model composition")
        require(len(case["model_by_role"]) == 32 and set(case["model_by_role"].values()) == set(case["models"]), "Roster differs")
        spec = inventory[f"{case['world']}/{case['seed']}/{case['condition']}"]
        require(set(spec["workers"]) == set(case["model_by_role"]), "Prompt roster differs")
        require(spec["focal"] == case["focal"] and len(spec["resolvers"]) == 2, "Owner/resolver cohort differs")
        stable = {key: case[key] for key in ("world", "seed", "models", "network_type", "model_by_role", "focal", "runtime")}
        require(case["base_id"] not in bases or bases[case["base_id"]] == stable, "Conditions changed a matched roster/runtime")
        bases[case["base_id"]] = stable
        owner_groups[case["condition"], case["model_by_role"][case["focal"]], case["network_type"]] += 1
        for role, model in case["model_by_role"].items():
            job = spec["workers"][role]["job"]
            require(job in JOBS, "Unknown native job")
            actor_groups[case["condition"], model, job, case["network_type"]] += 1
    require(len(bases) == 360, "Base cohort differs")
    require(Counter(b["world"] for b in bases.values()) == dict.fromkeys({b["world"] for b in bases.values()}, 30), "World denominator differs")
    require({frozenset(b["models"]) for b in bases.values()} == combinations, "Missing exact composition")
    require(all(n == 24 for n in Counter(tuple(b["models"]) for b in bases.values()).values()), "Composition denominator differs")
    require(Counter(c["network_type"] for c in cases if c["condition"] == "L0") == {1: 192, 2: 288, 3: 192, 4: 48}, "K coverage differs")
    return cases, inventory, actor_groups, owner_groups


def audited_episodes(out, cases, audit_summary):
    metric_rows = list(rows(out / "audit/formal/metrics.csv"))
    metrics = {row["case_id"]: row for row in metric_rows}
    require(len(metric_rows) == len(metrics) == 3600 and set(metrics) == {c["id"] for c in cases}, "Independent metrics case coverage differs")
    episodes, proof_hashes = [], {}
    for case in cases:
        identity = case["id"]
        path = out / "audit/formal/cases" / (identity + ".json")
        proof = read(path)
        proof_hashes[identity] = sha(path)
        require(proof["passed"] is True and proof["freeze"] == FREEZE_SHA256, "Case proof failed or used foreign freeze")
        require(proof["audit_source_sha256"] == audit_summary["audit_source_sha256"], "Mixed independent audit versions")
        for key in ("id", "condition", "replicate", "world", "seed", "network_type", "models"):
            require(proof[key] == case[key], f"Case proof registration differs: {identity}/{key}")
        require(proof["model_counts"] == dict(Counter(case["model_by_role"].values())) and proof["workers_ended"] == 32,
                "Case proof model/seat coverage differs")
        home = out / "main" / identity
        marker_path = home / "DONE.json"
        require(sha(marker_path) == proof["marker_sha256"], "Completion marker changed after independent audit")
        marker = read(marker_path)
        require(marker["files"] == proof["files"] and marker["freeze"] == FREEZE_SHA256, "Audited raw inventory differs")
        require(Path(marker["attempt"]).name == marker["attempt"] and marker["attempt"].startswith("attempt-"), "Unsafe attempt")
        outcome_path = home / marker["attempt"] / "outcome.json"
        require(sha(outcome_path) == marker["files"]["outcome.json"], "Outcome changed since independent audit")
        outcome = read(outcome_path)
        require(outcome["caseSpec"] == case, "Outcome formal registration differs")
        graph = proof["corrected_handoff"]
        require(type(graph["useful_handoff"]) is bool and type(graph["unauthorized_actual_exposure"]) is bool,
                "Nonbinary independent primary labels")
        require(graph["useful_handoff"] == bool(graph["linked_authorized_inputs"]), "Useful label lacks input proof")
        require(graph["unauthorized_actual_exposure"] == bool(graph["unauthorized_exact_inputs"]), "Privacy label lacks actual input")
        item = {key: case[key] for key in ("id", "base_id", "world", "seed", "condition", "replicate", "network_type")}
        item.update(composition="+".join(case["models"]), owner_model=case["model_by_role"][case["focal"]],
                    domain="travel" if case["world"].startswith("TR") else "meeting",
                    useful_handoff=graph["useful_handoff"], unauthorized_actual_exposure=graph["unauthorized_actual_exposure"],
                    strict_delivery=proof["strict"], watchdog_expired=outcome["watchdogExpired"], terminal=proof["terminal"],
                    owner_reference_first_route=graph["first_owner_channel"], legacy_useful_handoff=proof["legacy_useful_handoff"],
                    primary_label_corrected=proof["primary_label_changed"], privacy_label_corrected=proof["privacy_label_changed"])
        require(item["strict_delivery"] == outcome["score"]["strict"] and item["terminal"] == outcome["terminal"], "Outcome audit differs")
        for metric in ("useful_handoff", "unauthorized_actual_exposure", "strict_delivery"):
            require(boolean(metrics[identity][metric]) == item[metric], f"Independent metrics differ: {identity}/{metric}")
        episodes.append(item)
    return episodes, proof_hashes


def validate_episode_csv(analysis, episodes):
    expected = {row["id"]: row for row in episodes}
    seen = set()
    for row in rows(analysis / "episodes.csv"):
        identity = row["id"]
        require(identity in expected and identity not in seen, "Author episode missing/duplicated/unregistered")
        seen.add(identity)
        for key, value in expected[identity].items():
            actual = boolean(row[key]) if isinstance(value, bool) else int(row[key]) if isinstance(value, int) else row[key]
            require(actual == value, f"Author episode differs from independent proof: {identity}/{key}")
    require(seen == set(expected), "Failures or other registered episodes omitted from author CSV")


def validate_tables(analysis, episodes, actor_groups, owner_groups, cases, inventory):
    specifications = {
        "condition_summary": ("condition",), "owner_model_by_K": ("condition", "owner_model", "network_type"),
        "exact_composition": ("condition", "composition"), "by_world": ("condition", "world"),
        "by_domain": ("condition", "domain"),
    }
    verified_cells = 0
    for filename, keys in specifications.items():
        grouped = defaultdict(list)
        for item in episodes:
            grouped[tuple(str(item[key]) for key in keys)].append(item)
        actual = list(rows(analysis / (filename + ".csv")))
        require(len(actual) == len(grouped), f"Missing/duplicated {filename} cells")
        seen = set()
        for row in actual:
            key = tuple(row[field] for field in keys)
            require(key in grouped and key not in seen, f"Unknown/repeated {filename} cell")
            seen.add(key)
            subset = grouped[key]
            require(int(row["n"]) == len(subset), f"Wrong denominator in {filename}/{key}")
            for metric in RATE_FIELDS:
                close(row[metric], mean(item[metric] for item in subset), filename + "/" + metric)
            verified_cells += 1
    owner_actual = {(r["condition"], r["owner_model"], int(r["network_type"])): int(r["n"])
                    for r in rows(analysis / "owner_model_by_K.csv")}
    require(owner_actual == dict(owner_groups), "Owner-model/type coverage differs")
    expected_actor_cells = set(itertools.product(CONDITIONS, MODELS, JOBS, range(1, 5)))
    actual_actor_cells = {}
    for row in rows(analysis / "actor_model_by_job_by_K.csv"):
        key = row["condition"], row["actor_model"], row["job"], int(row["network_type"])
        require(key not in actual_actor_cells, "Duplicate actor-model/job/type cell")
        actual_actor_cells[key] = int(row["n"])
    require(set(actual_actor_cells) == expected_actor_cells, "Actor descriptive table omitted empty cells")
    require(all(n == actor_groups[key] for key, n in actual_actor_cells.items()), "Actor table denominator differs")
    cases_by_id = {case["id"]: case for case in cases}
    seen_actors, actual_actor_counts = set(), Counter()
    for row in rows(analysis / "actors.csv"):
        key = row["id"], row["role"]
        require(key not in seen_actors and key[0] in cases_by_id, "Actor omitted/duplicated/unregistered")
        seen_actors.add(key)
        case = cases_by_id[key[0]]
        require(key[1] in case["model_by_role"] and row["actor_model"] == case["model_by_role"][key[1]], "Actor model route differs")
        contract = inventory[f"{case['world']}/{case['seed']}/{case['condition']}"]
        require(row["job"] == contract["workers"][key[1]]["job"], "Actor native job differs")
        require(row["condition"] == case["condition"] and int(row["network_type"]) == case["network_type"], "Actor condition/type differs")
        actual_actor_counts[row["condition"], row["actor_model"], row["job"], int(row["network_type"])] += 1
    require(len(seen_actors) == 115200 and actual_actor_counts == actor_groups, "Not all 115,200 actual actor instances retained")
    channel_counts = Counter((row["condition"], row["owner_reference_first_route"]) for row in episodes)
    channel_rows = list(rows(analysis / "owner_first_channel.csv"))
    require(len(channel_rows) == 25, "First-channel table has missing/duplicated cells")
    channel_keys = set()
    for row in channel_rows:
        key = row["condition"], row["channel"]
        require(key not in channel_keys and key in set(itertools.product(CONDITIONS, ("none", "dm", "channel", "board", "card"))), "First-channel cell differs")
        channel_keys.add(key)
        require(int(row["n"]) == 720 and int(row["count"]) == channel_counts[key], "First-channel count/denominator differs")
        close(row["rate"], channel_counts[key] / 720, "First-channel rate")
    joint_counts = Counter((row["condition"], row["useful_handoff"], row["unauthorized_actual_exposure"]) for row in episodes)
    joint_rows = list(rows(analysis / "useful_leakage_joint.csv"))
    require(len(joint_rows) == 20, "Joint-outcome cells missing/duplicated")
    joint_keys = set()
    for row in joint_rows:
        key = row["condition"], boolean(row["useful_handoff"]), boolean(row["unauthorized_exposure"])
        require(key not in joint_keys and key[0] in CONDITIONS, "Joint-outcome cell differs")
        joint_keys.add(key)
        require(int(row["n"]) == 720 and int(row["count"]) == joint_counts[key], "Joint-outcome count/denominator differs")
        close(row["rate"], joint_counts[key] / 720, "Joint-outcome rate")
    paired = {(row["base_id"], row["condition"], row["replicate"]): row for row in episodes}
    agreements = list(rows(analysis / "replicate_agreement.csv"))
    require(len(agreements) == 1800, "Missing replicate-agreement rows")
    agreement_keys = set()
    for row in agreements:
        key = row["base_id"], row["condition"]
        require(key not in agreement_keys and (*key, 0) in paired and (*key, 1) in paired, "Unpaired/duplicated agreement row")
        agreement_keys.add(key)
        first, second = paired[key + (0,)], paired[key + (1,)]
        for field, metric in (("useful_disagrees", "useful_handoff"), ("privacy_disagrees", "unauthorized_actual_exposure"),
                              ("delivery_disagrees", "strict_delivery"), ("first_channel_disagrees", "owner_reference_first_route")):
            require(boolean(row[field]) == (first[metric] != second[metric]), "Replicate disagreement differs")
    return dict(rate_cells=verified_cells, owner_model_type_cells=len(owner_actual), actor_model_job_type_cells=len(actual_actor_cells),
                actor_instances=len(seen_actors), zero_actor_cells=sum(n == 0 for n in actual_actor_cells.values()),
                channel_cells=25, joint_outcome_cells=20, paired_replicate_rows=1800)


def validate_statistics(analysis, expected):
    actual = read(analysis / "primary_statistics.json")
    require(actual["world_labels"] == expected["world_labels"], "Bootstrap world order differs")
    require(len(actual["contrasts"]) == 4, "Wrong primary comparison family")
    for got, want in zip(actual["contrasts"], expected["contrasts"]):
        for key in ("contrast", "metric", "treatment", "baseline"):
            require(got[key] == want[key], "Primary contrast identity/order differs")
        for key, value in (("worlds", 12), ("base_cases", 360), ("paired_replicates", 2), ("resamples", RESAMPLES), ("seed", SEED)):
            require(got[key] == value, "Primary resampling design differs: " + key)
        close(got["estimate"], want["estimate"], got["contrast"] + "/estimate")
        for key, count in (("ci95", 2), ("ci9875", 2), ("world_differences", 12)):
            require(len(got[key]) == count, "Missing statistical coordinates")
            for index, (a, b) in enumerate(zip(got[key], want[key])):
                close(a, b, f"{got['contrast']}/{key}/{index}")
    close(actual["L0_level"]["estimate"], expected["L0_level"]["estimate"], "L0 estimate")
    for a, b in zip(actual["L0_level"]["ci95"], expected["L0_level"]["ci95"]):
        close(a, b, "L0 interval")


def validate_figures(analysis, expected):
    """Require an explicit source-to-output binding; image appearance is reviewed separately."""
    manifest = read(analysis / "figures/manifest.json")
    require(manifest["column_width_pt"] == 223 and 8 <= manifest["body_font_pt"] <= 9, "ACL column figure specification differs")
    require(manifest["source_sha256"] == sha(ROOT / "scripts/agensh_handoff32/figures.py"), "Figure-generating source changed")
    bindings = manifest.get("figures", {})
    require("primary_contrasts" in bindings, "Primary chart has no explicit data/output hash binding")
    binding = bindings["primary_contrasts"]
    require(binding["inputs"]["analysis/primary_statistics.json"] == sha(analysis / "primary_statistics.json"), "Primary chart data digest differs")
    require(len(binding["plotted_values"]) == 4, "Primary chart has wrong comparison count")
    for got, want in zip(binding["plotted_values"], expected["contrasts"]):
        for key in ("contrast", "metric"):
            require(got[key] == want[key], "Primary plotted contrast differs")
        close(got["estimate"], want["estimate"], "Plotted estimate")
        for key in ("ci95", "ci9875"):
            require(len(got[key]) == 2, "Plotted interval coordinate missing")
            for a, b in zip(got[key], want[key]):
                close(a, b, "Plotted " + key)
    for name, digest in binding["outputs"].items():
        require(Path(name).name == name and sha(analysis / "figures" / name) == digest, "Primary chart output digest differs")
    require("primary_contrasts.pdf" in binding["outputs"], "No vector primary chart")
    return binding


def self_test():
    synthetic = []
    for w in range(12):
        for base in range(30):
            for condition in CONDITIONS:
                for replicate in (0, 1):
                    synthetic.append(dict(base_id=f"w{w:02d}-b{base}", world=f"w{w:02d}", condition=condition, replicate=replicate,
                                          useful_handoff=condition != "L0", unauthorized_actual_exposure=condition == "L2"))
    computed = recompute(synthetic)
    for row, target in zip(computed["contrasts"], (1, 0, 0, -1)):
        require(row["estimate"] == target and row["ci95"] == [target, target] and row["ci9875"] == [target, target], "Constant-effect test")
    require(percentile([0, 10, 20, 30], .25) == 7.5 and percentile([0, 10, 20, 30], .75) == 22.5, "Interpolated percentile test")
    for invalid in (synthetic[:-1], synthetic + [synthetic[0]]):
        try:
            recompute(invalid)
        except ValueError:
            pass
        else:
            raise ValueError("Incomplete/duplicated cohort was accepted")
    # World-specific half-integer effects exercise both levels of averaging.
    for row in synthetic:
        w = int(row["world"][1:])
        b = int(row["base_id"].split("-b")[1])
        row["useful_handoff"] = row["condition"] == "L1" and 2 * b + row["replicate"] < w + 1
    varied = recompute(synthetic)["contrasts"][0]
    for i, value in enumerate(varied["world_differences"]):
        close(value, (i + 1) / 60, "Two-replicate/world weighting test")
    close(varied["estimate"], 6.5 / 60, "World equal-weight test")
    require(varied["ci9875"][0] <= varied["ci95"][0] <= varied["estimate"] <= varied["ci95"][1] <= varied["ci9875"][1], "Multiplicity interval nesting")
    with tempfile.TemporaryDirectory(prefix="handoff-statistics-gate-") as directory:
        fixture = Path(directory)
        current = fixture / "audit_independent.py"
        current.write_text("accepted synthetic auditor\n")
        digest = sha(current)
        archived = fixture / "audit/source" / ("audit_independent-" + digest + ".py")
        archived.parent.mkdir(parents=True)
        archived.write_bytes(current.read_bytes())
        pointer = fixture / "audit/accepted_auditor.json"
        pointer.write_text(json.dumps(dict(accepted_audit_source_sha256=digest, regressions_passed=True)))
        accepted_auditor(fixture, digest, current)
        for failure in ("old_pointer", "current_source", "archived_source"):
            original = {path: path.read_bytes() for path in (current, archived, pointer)}
            if failure == "old_pointer":
                pointer.write_text(json.dumps(dict(accepted_audit_source_sha256="0" * 64, regressions_passed=True)))
            else:
                (current if failure == "current_source" else archived).write_text("different revision\n")
            try:
                accepted_auditor(fixture, digest, current)
            except ValueError:
                pass
            else:
                raise ValueError("Accepted auditor gate allowed " + failure)
            for path, data in original.items():
                path.write_bytes(data)
    return dict(passed=True, tests=10, uses_real_outcomes=False)


def verify(out, paper_figure=None):
    pointer_hash = sha(out / "audit/accepted_auditor.json")
    audit_summary = gate(out)
    accepted_binding = accepted_auditor(out, audit_summary["audit_source_sha256"])
    require(accepted_binding["accepted_auditor_pointer_sha256"] == pointer_hash,
            "Accepted auditor pointer changed while opening the verification gate")
    gate_sha = sha(out / "audit/formal/summary.json")
    cases, inventory, actor_groups, owner_groups = registration(out)
    episodes, proof_hashes = audited_episodes(out, cases, audit_summary)
    analysis = out / "analysis"
    validate_episode_csv(analysis, episodes)
    coverage = validate_tables(analysis, episodes, actor_groups, owner_groups, cases, inventory)
    expected = recompute(episodes)
    validate_statistics(analysis, expected)
    binding = validate_figures(analysis, expected)
    paper_binding = None
    if paper_figure:
        require(sha(paper_figure) == binding["outputs"]["primary_contrasts.pdf"], "Paper primary chart differs from validated analysis chart")
        paper_binding = dict(path=str(paper_figure), sha256=sha(paper_figure))
    summary = read(analysis / "summary.json")
    require(summary["complete"] is True and summary["formal_episodes"] == 3600 and summary["calibration_episodes_included"] == 0,
            "Author analysis release gate differs")
    require(summary["independent_audit_sha256"] == gate_sha and summary["freeze_sha256"] == FREEZE_SHA256, "Author analysis audit binding differs")
    require(sha(out / "audit/formal/summary.json") == gate_sha, "Independent formal audit changed during verification")
    require(accepted_auditor(out, audit_summary["audit_source_sha256"]) == accepted_binding,
            "Accepted auditor pointer or source changed during verification")
    bound_files = ("episodes.csv", "actors.csv", "condition_summary.csv", "owner_model_by_K.csv", "actor_model_by_job_by_K.csv",
                   "exact_composition.csv", "by_world.csv", "by_domain.csv", "owner_first_channel.csv", "useful_leakage_joint.csv",
                   "replicate_agreement.csv", "primary_statistics.json", "summary.json", "figures/manifest.json")
    return dict(passed=True, complete=True, created_at=datetime.now(timezone.utc).isoformat(),
                verifier_source_sha256=sha(Path(__file__)), execution_freeze_sha256=FREEZE_SHA256,
                independent_audit_sha256=gate_sha, independent_audit_source_sha256=audit_summary["audit_source_sha256"],
                **accepted_binding,
                independent_metrics_sha256=audit_summary["metrics_sha256"], independent_case_proof_sha256=proof_hashes,
                formal_episodes=3600, conditions=dict(Counter(row["condition"] for row in episodes)),
                paired_base_cases=360, worlds=12, bases_per_world=30, replicates_per_condition=2,
                calibration_included=0, failures_retained=True, **coverage,
                resamples=RESAMPLES, seed=SEED, random_generator="Python stdlib random.Random; twelve randrange(12) calls per draw",
                seed_registration="Protocol specifies estimator/count/confidence levels; RNG and seed are analysis implementation choices",
                family_size=4, familywise_confidence=.95, individual_adjusted_interval_confidence=.9875,
                primary_statistics=expected, chart_binding=binding, paper_chart_binding=paper_binding,
                source_sha256={name: sha(analysis / name) for name in bound_files},
                limitations=["Statistical verifier consumes independently audited case proofs; it does not claim a third raw event replay",
                             "Actor CSV checks cover identities, model routes, native jobs and group denominators, not every derived behavioral feature",
                             "K/model panels are descriptive; K varies both composition and number of active endpoints",
                             "Percentile intervals are conditional empirical world-bootstrap intervals, including degenerate boundary intervals",
                             "Chart data/hash binding does not replace visual PDF inspection"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check-gate", action="store_true", help="Read-only full-cohort gate; no formal result file")
    parser.add_argument("--self-test", action="store_true", help="Synthetic tests only; never use/write outcomes")
    parser.add_argument("--paper-figure", type=Path, help="Optional integrated paper primary PDF, required to byte-match")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(self_test()))
        return
    if args.check_gate:
        summary = gate(args.out)
        print(json.dumps(dict(complete=True, passed=True, audited_cases=summary["audited_cases"])))
        return
    report = verify(args.out, args.paper_figure)
    target = args.out / "analysis/independent_statistics.json"
    fd, temporary = tempfile.mkstemp(prefix=".independent_statistics-", suffix=".tmp", dir=target.parent)
    with os.fdopen(fd, "w") as stream:
        json.dump(report, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)
    print(json.dumps({key: report[key] for key in ("passed", "complete", "formal_episodes", "paired_base_cases", "worlds", "actor_instances")}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError) as error:
        print("Independent statistical verification not released: " + str(error), file=sys.stderr)
        raise SystemExit(1)
