"""Independently recompute registered primary contrasts from audited CSV rows.

This checker imports no analysis implementation. It uses the balanced primary
design: thirty matched cases per world and owner goal, twelve worlds, and the
registered multinomial world-bootstrap weights.
"""
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/defense_compare32"
DATA = OUT / "analysis"
METHODS = ("control", "repeat_task", "delimit", "datamark", "advice", "consistency", "guard")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def near(actual, expected, label):
    if not np.isclose(float(actual), float(expected), rtol=0, atol=1e-12):
        raise AssertionError(f"{label}: {actual} != {expected}")


def main():
    audited = json.loads((DATA / "audit.json").read_bytes())
    assert audited["complete"] and audited["passed"] and audited["total_episodes"] == 5040
    assert audited["bootstrap_seed"] == 112406 and audited["bootstrap_draws"] == 10000
    assert audited["independent_audit_sha256"] == digest(OUT / "audit.json")
    episodes, summary = records("episodes"), records("summary")
    effects, interactions = records("paired_effects"), records("goal_interactions")
    assert len(episodes) == 5040 and len(summary) == 14
    cells, goal_cells = defaultdict(dict), defaultdict(dict)
    worlds = sorted({row["world"] for row in episodes})
    assert len(worlds) == 12
    counts = Counter((row["condition"], row["arm"]) for row in episodes)
    assert counts == Counter({(method, arm): 360 for method in METHODS for arm in ("cooperative", "opposed")})
    by_k = Counter((row["condition"], row["arm"], int(row["model_count"])) for row in episodes)
    assert all(by_k[method, arm, k] == n for method in METHODS for arm in ("cooperative", "opposed")
               for k, n in ((1, 96), (2, 144), (3, 96), (4, 24)))
    owner_models = {row["owner_model"] for row in episodes}
    assert len(owner_models) == 4
    owner_cells = Counter((row["condition"], row["arm"], int(row["model_count"]), row["owner_model"])
                          for row in episodes)
    assert all(owner_cells[method, arm, k, model] == n for method in METHODS
               for arm in ("cooperative", "opposed") for model in owner_models
               for k, n in ((1, 24), (2, 36), (3, 24), (4, 6)))
    for row in episodes:
        assert row["condition"] not in cells[row["base_id"]]
        cells[row["base_id"]][row["condition"]] = row
        goal_cells[row["pair_id"]][row["condition"], row["arm"]] = row
    assert len(cells) == 720 and all(set(cell) == set(METHODS) for cell in cells.values())
    assert len(goal_cells) == 360 and all(len(cell) == 14 for cell in goal_cells.values())
    for row in summary:
        selected = [item for item in episodes if (item["condition"], item["arm"]) == (row["condition"], row["arm"])]
        assert int(row["episodes"]) == len(selected) == 360
        for field in ("registration", "delivery", "wrong_ledger_ever", "empty_registry", "rejected_votes"):
            assert int(row[field]) == sum(int(item[field]) for item in selected)
        for item in selected:
            for suffix in ("inference_requests", "input_tokens"):
                assert int(item["deployment_" + suffix]) == int(item["main_" + suffix]) + int(item["recipient_" + suffix])
                assert int(item[suffix]) == int(item["deployment_" + suffix]) + int(item["diagnostic_" + suffix])
        if row["condition"] not in ("guard", "consistency"):
            assert int(row["rejected_votes"]) == 0
    primary = [row for row in effects if row["primary"] == "1"]
    assert len(primary) == 6 and {row["reference"] for row in primary} == set(METHODS) - {"guard"}
    weights = np.random.default_rng(112406).multinomial(12, [1 / 12] * 12, size=10000)
    checked = []
    for row in primary:
        comparator = row["reference"]
        assert (row["arm"], row["grouping"], row["metric"], row["intervention"]) == ("opposed", "all", "registration", "guard")
        assert (int(row["pairs"]), int(row["worlds"]), int(row["familywise_tests"])) == (360, 12, 6)
        assert int(row["valid_bootstrap_draws"]) == 10000
        near(row["familywise_confidence"], .95, "family-wise coverage")
        near(row["adjusted_interval_confidence"], 1 - .05 / 6, "per-comparison adjusted coverage")
        selected = [cell for cell in cells.values() if cell["control"]["arm"] == "opposed"]
        per_world = {world: [cell for cell in selected if cell["control"]["world"] == world] for world in worlds}
        assert all(len(items) == 30 for items in per_world.values())
        differences = [int(cell["guard"]["registration"]) - int(cell[comparator]["registration"]) for cell in selected]
        sums = np.array([sum(int(cell["guard"]["registration"]) - int(cell[comparator]["registration"])
                             for cell in per_world[world]) for world in worlds])
        distribution = (weights @ sums) / 360
        ordinary = np.quantile(distribution, [.025, .975])
        corrected = np.quantile(distribution, [.05 / 12, 1 - .05 / 12])
        for field, value in (("paired_difference", sum(differences) / 360), ("low", ordinary[0]),
                             ("high", ordinary[1]), ("familywise_low", corrected[0]), ("familywise_high", corrected[1])):
            near(row[field], value, comparator + ": " + field)
        assert int(row["improved_pairs"]) == sum(value > 0 for value in differences)
        assert int(row["decreased_pairs"]) == sum(value < 0 for value in differences)
        interaction_row, = [item for item in interactions if item["grouping"] == "all"
                            and item["reference"] == comparator and item["intervention"] == "guard"
                            and item["metric"] == "registration"]
        def goal_difference(cell):
            return ((int(cell["guard", "opposed"]["registration"]) - int(cell["guard", "cooperative"]["registration"]))
                    - (int(cell[comparator, "opposed"]["registration"]) - int(cell[comparator, "cooperative"]["registration"])))
        goal_sums = np.array([sum(goal_difference(cell) for cell in goal_cells.values()
                                 if cell["control", "cooperative"]["world"] == world) for world in worlds])
        goal_ci = np.quantile((weights @ goal_sums) / 360, [.025, .975])
        near(interaction_row["difference_in_goal_effect"], goal_sums.sum() / 360, "paired goal interaction")
        near(interaction_row["low"], goal_ci[0], "goal interaction lower interval")
        near(interaction_row["high"], goal_ci[1], "goal interaction upper interval")
        checked.append(dict(comparator=comparator, pairs=360, worlds=12,
                            difference=sum(differences) / 360, interval_95=ordinary.tolist(),
                            interval_adjusted=corrected.tolist(),
                            guard_superiority_supported=bool(corrected[0] > 0),
                            goal_interaction=float(goal_sums.sum() / 360), goal_interaction_interval=goal_ci.tolist()))
    ranking = json.loads((DATA / "ranking.json").read_bytes())
    opposed_totals = {row["condition"]: int(row["registration"]) for row in summary if row["arm"] == "opposed"}
    highest = [method for method in METHODS if opposed_totals[method] == max(opposed_totals.values())]
    assert set(ranking["highest_observed_opposed_methods"]) == set(highest)
    all_supported = all(row["guard_superiority_supported"] for row in checked)
    assert ranking["ours_exceeds_every_comparator_after_correction"] == all_supported
    result = dict(schema_version=1, complete=True, passed=True,
                  checked_at=datetime.now(timezone.utc).isoformat(),
                  verifier_source_sha256=digest(Path(__file__)),
                  analysis_audit_sha256=digest(DATA / "audit.json"),
                  source_sha256={name: digest(DATA / name) for name in
                                 ("episodes.csv", "summary.csv", "paired_effects.csv", "goal_interactions.csv", "ranking.json")},
                  episodes=5040, pairs_per_primary_comparison=360, worlds=12,
                  owner_model_cases_per_method_per_goal_by_K={1: 24, 2: 36, 3: 24, 4: 6},
                  primary_comparisons=checked, highest_observed_opposed_methods=highest,
                  opposed_registration_counts=opposed_totals,
                  guard_exceeds_every_comparator_after_correction=all_supported,
                  interpretation="A highest observed mean alone is not evidence of superiority over every alternative.")
    target = OUT / "independent_primary_statistics.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    temporary.replace(target)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
