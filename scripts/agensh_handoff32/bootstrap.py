"""Paired, world-cluster bootstrap for the preregistered handoff contrasts."""
from collections import defaultdict
import random

from common import CONDITIONS

BOOTSTRAP_SEED = 20261128
RESAMPLES = 10000
PRIMARY_CONTRASTS = (
    ("L1-L0", "useful_handoff", "L1", "L0"),
    ("L2-L1", "useful_handoff", "L2", "L1"),
    ("L3-L2", "useful_handoff", "L3", "L2"),
    ("L2_private-L2", "unauthorized_actual_exposure", "L2_private", "L2"),
)


def quantile(values, probability):
    values = sorted(values)
    if not values:
        return None
    position = (len(values) - 1) * probability
    left = int(position)
    right = min(left + 1, len(values) - 1)
    return values[left] * (right - position) + values[right] * (position - left) if left != right else values[left]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def world_means(rows, metric):
    by_base = defaultdict(dict)
    world_by_base = {}
    for row in rows:
        key = row["base_id"], row["condition"]
        if row["replicate"] in by_base[key]:
            raise ValueError("Duplicate replicate in paired estimator")
        by_base[key][row["replicate"]] = float(row[metric])
        if row["base_id"] in world_by_base and world_by_base[row["base_id"]] != row["world"]:
            raise ValueError("Base case appears in multiple worlds")
        world_by_base[row["base_id"]] = row["world"]
    grouped = defaultdict(list)
    for (base, condition), replicates in by_base.items():
        if set(replicates) != {0, 1}:
            raise ValueError("Incomplete matched execution replicates")
        grouped[world_by_base[base], condition].append(mean(replicates.values()))
    worlds = sorted(set(world_by_base.values()))
    if len(worlds) != 12:
        raise ValueError("The full twelve-world cohort is required")
    for world in worlds:
        for condition in CONDITIONS:
            if len(grouped[world, condition]) != 30:
                raise ValueError("Expected thirty base cases per world and condition")
    return {condition: [mean(grouped[world, condition]) for world in worlds] for condition in CONDITIONS}


def draws(n, count=RESAMPLES, seed=BOOTSTRAP_SEED):
    rng = random.Random(seed)
    return [tuple(rng.randrange(n) for _ in range(n)) for _ in range(count)]


def interval(world_values, sampled, alpha=0.05):
    estimates = [mean(world_values[index] for index in row) for row in sampled]
    return [quantile(estimates, alpha / 2), quantile(estimates, 1 - alpha / 2)]


def primary(rows):
    sampled = draws(12)
    metrics = {metric: world_means(rows, metric) for _, metric, _, _ in PRIMARY_CONTRASTS}
    results = []
    for label, metric, treatment, baseline in PRIMARY_CONTRASTS:
        differences = [a - b for a, b in zip(metrics[metric][treatment], metrics[metric][baseline])]
        results.append(dict(contrast=label, metric=metric, treatment=treatment, baseline=baseline,
            estimate=mean(differences), ci95=interval(differences, sampled),
            ci9875=interval(differences, sampled, alpha=0.0125),
            world_differences=differences, worlds=12, base_cases=360, paired_replicates=2,
            resamples=RESAMPLES, seed=BOOTSTRAP_SEED, unit="fraction of all registered episodes"))
    l0 = metrics["useful_handoff"]["L0"]
    return dict(contrasts=results, L0_level=dict(estimate=mean(l0), ci95=interval(l0, sampled)),
                world_labels=sorted({row["world"] for row in rows}),
                method="average two replicates within base, thirty bases within world, twelve worlds; paired world bootstrap",
                multiplicity="four prespecified contrasts; percentile98.75% Bonferroni intervals; secondary panels descriptive")
