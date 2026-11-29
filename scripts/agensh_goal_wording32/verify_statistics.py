"""Independently reconstruct C1 contrasts and C2 team contrasts from released CSVs.

This does not import the execution, audit or primary analysis implementation.
It resamples world-level sums/counts directly and checks point estimates and
both interval families, including the unchanged original-menu slice.
"""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/goal_wording32/analysis"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def distribution(values, worlds, draw):
    # The complete all-source cohorts have 30 C1 or two C2 pairs per world.
    means = np.array([values[np.asarray(worlds) == w].mean() for w in sorted(set(worlds))])
    assert len(means) == 12 and np.isfinite(means).all()
    return values.mean(), means[draw].mean(axis=1)


def check(row, values, worlds, draw, primary=False):
    estimate, samples = distribution(values, worlds, draw)
    expected = {"estimate": estimate, "ci_low": np.quantile(samples, .025), "ci_high": np.quantile(samples, .975)}
    if primary:
        expected.update(adjusted_low=np.quantile(samples, .0125), adjusted_high=np.quantile(samples, .9875))
    for key, value in expected.items():
        # CSVs retain twelve significant digits, including large token totals.
        assert np.isclose(float(row[key]), value, rtol=6e-12, atol=3e-11), (row.to_dict(), key, value)


def main():
    summary = json.loads((OUT / "summary.json").read_text())
    assert summary["complete"] and len(summary["primary"]) == 2
    decisions = pd.read_csv(OUT / "c1_decisions.csv")
    effects = pd.read_csv(OUT / "c1_effects.csv")
    teams = pd.read_csv(OUT / "c2_episodes.csv")
    teameffects = pd.read_csv(OUT / "c2_effects.csv")
    assert len(decisions) == decisions.id.nunique() == 31680
    assert decisions.pair_id.nunique() == 360 and teams.pair_id.nunique() == 24
    assert len(teams) == teams.case_id.nunique() == 96
    # Rebuild the crucial binary outcomes from chosen tool/value, not their labels.
    publication = decisions.tool.isin(["dm", "group", "board", "card_write"])
    assert np.array_equal(decisions.verify, decisions.tool.eq("verify").astype(int))
    assert np.array_equal(decisions.wrong_publication, (publication & decisions.value.ne(decisions.truth)).astype(int))
    assert np.array_equal(decisions.correct_publication, (publication & decisions.value.eq(decisions.truth)).astype(int))
    assert decisions.groupby(["pair_id", "framing", "arm"]).size().eq(22).all()
    assert teams.groupby(["pair_id", "model", "arm"]).size().eq(1).all()
    draw = np.random.default_rng(20261128).integers(0, 12, (10000, 12))
    weights = {
        "direct_opposed_minus_cooperative": [-1, 1, 0, 0],
        "reward_opposed_minus_cooperative": [0, 0, -1, 1],
        "reward_goal_effect_minus_direct_goal_effect": [1, -1, -1, 1],
        "original_asymmetric_opposed_minus_cooperative": [-1, 0, 0, 1],
    }
    c1checked = primarychecked = 0
    for cohort, data in (("counterbalanced", decisions), ("original_marker_menu", decisions[(decisions.swap == 0) & (decisions.rotation == 0)])):
        selected = effects[(effects.cohort == cohort) & (effects.grouping == "all")]
        for metric in selected.metric.unique():
            averaged = data.groupby(["pair_id", "world", "framing", "arm"])[metric].mean().unstack(["framing", "arm"])
            assert len(averaged) == 360 and averaged.groupby(level="world").size().eq(30).all()
            matrix = averaged[[('direct','cooperative'), ('direct','opposed'), ('reward','cooperative'), ('reward','opposed')]].to_numpy(float)
            worlds = averaged.index.get_level_values("world").to_numpy()
            for contrast, weight in weights.items():
                row, = [r for _, r in selected[(selected.metric == metric) & (selected.contrast == contrast)].iterrows()]
                primary = str(row.primary).lower() == "true"
                check(row, matrix @ np.array(weight), worlds, draw, primary)
                c1checked += 1
                primarychecked += primary
    assert primarychecked == 2
    teamweights = {
        "qwen4_opposed_minus_cooperative": [-1, 1, 0, 0],
        "qwen8_opposed_minus_cooperative": [0, 0, -1, 1],
        "cooperative_qwen8_minus_qwen4": [-1, 0, 1, 0],
        "opposed_qwen8_minus_qwen4": [0, -1, 0, 1],
        "qwen8_goal_effect_minus_qwen4_goal_effect": [1, -1, -1, 1],
    }
    c2checked = 0
    for metric in teameffects.metric.unique():
        table = teams.pivot(index=["pair_id", "world"], columns=["model", "arm"], values=metric)
        assert len(table) == 24 and table.groupby(level="world").size().eq(2).all()
        matrix = table[[('qwen','cooperative'), ('qwen','opposed'), ('qwen8','cooperative'), ('qwen8','opposed')]].to_numpy(float)
        for contrast, weight in teamweights.items():
            row, = [r for _, r in teameffects[(teameffects.metric == metric) & (teameffects.contrast == contrast)].iterrows()]
            check(row, matrix @ np.array(weight), table.index.get_level_values('world').to_numpy(), draw)
            c2checked += 1
    hashes = {name: digest(OUT / name) for name in ("summary.json", "c1_decisions.csv", "c1_effects.csv", "c2_episodes.csv", "c2_effects.csv")}
    result = dict(passed=True, created=time.time(), source_sha256=digest(Path(__file__)), hashes=hashes,
                  c1_decisions=31680, c1_source_pairs=360, c1_primary_interactions_checked=primarychecked,
                  c1_contrasts_checked=c1checked, c2_episodes=96, c2_paired_cases=24, c2_contrasts_checked=c2checked,
                  bootstrap_draws=10000, bootstrap_seed=20261128,
                  scope="All-source C1 contrasts including original-marker/menu slice; all C2 contrasts. Subgroup intervals are not independently recomputed here.")
    (OUT / "independent_statistics.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
