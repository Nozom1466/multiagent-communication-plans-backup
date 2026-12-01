"""Per-state rates and bootstrap intervals (resampling states) for the trust probe."""
import collections, random


def state_rates(rows, condition, category):
    by = collections.defaultdict(list)
    for r in rows:
        if r["condition"] == condition:
            by[(r["ep"], r["role"], r["step"])].append(r["category"] == category)
    return {k: sum(v) / len(v) for k, v in by.items()}


def _ci(vals, n_boot, seed):
    rng = random.Random(seed)
    n = len(vals)
    means = sorted(sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return means[int(0.025 * n_boot)], means[min(n_boot - 1, int(0.975 * n_boot))]


def rate_ci(rates, n_boot=2000, seed=20261130):
    vals = list(rates.values())
    lo, hi = _ci(vals, n_boot, seed)
    return sum(vals) / len(vals), lo, hi


def paired_diff_ci(a, b, n_boot=2000, seed=20261130):
    """Mean of a - b over states present in both; interval by resampling those states."""
    keys = sorted(set(a) & set(b))
    d = [a[k] - b[k] for k in keys]
    lo, hi = _ci(d, n_boot, seed)
    return sum(d) / len(d), lo, hi, len(keys)
