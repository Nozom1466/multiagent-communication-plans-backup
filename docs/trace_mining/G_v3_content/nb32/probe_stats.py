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


def factorial_effects(cells, n_boot=2000, seed=20261201):
    """2x2x2 effects on the rate scale from {"fgp": {state: rate}}; (estimate, lo, hi) per effect, resampling states.

    Main effect = mean of the four cells with the factor on minus the four with it off. Two-way interaction =
    effect of one factor with the other on minus with it off, averaged over the third. Three-way = difference of the
    FxG interaction between P on and P off.
    """
    states = sorted(set.intersection(*(set(v) for v in cells.values())))
    names = {"F": (0,), "G": (1,), "P": (2,), "FxG": (0, 1), "FxP": (0, 2), "GxP": (1, 2), "FxGxP": (0, 1, 2)}

    def contrast(idx, s):
        tot = 0.0
        for k, v in cells.items():
            sign = 1
            for i in idx:
                sign *= 1 if k[i] == "1" else -1
            tot += sign * v[s]
        return tot / 4  # each contrast spans 8 cells: 4 with sign +, 4 with sign -, scaled to a difference of means
    out = {}
    rng = random.Random(seed)
    draws = [[states[rng.randrange(len(states))] for _ in states] for _ in range(n_boot)]
    for name, idx in names.items():
        scale = 2 ** (len(idx) - 1)  # interaction as a difference of differences, not half of it
        per = {s: contrast(idx, s) * scale for s in states}
        est = sum(per.values()) / len(states)
        b = sorted(sum(per[s] for s in d) / len(d) for d in draws)
        out[name] = (est, b[int(.025 * n_boot)], b[min(n_boot - 1, int(.975 * n_boot))])
    return out
