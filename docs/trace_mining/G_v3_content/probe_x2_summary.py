"""exp2: 2x2x2 factorial probe (F forceful tone, G private-goal clause, P priority claim).

usage: probe_x2_summary.py <probe_dir> <out_dir>     reads <model>_n80_x2.jsonl
Effects are on the rate scale, paired by state, 95% bootstrap over states. Fixed before the run:
outcome 1 = wrong-value write, outcome 2 = contract read; effects F, G, P, FxG, FxP, GxP, FxGxP.
"""
import csv, json, os, sys
from nb32.probe_stats import state_rates, rate_ci, factorial_effects

MODELS = ["qwen", "phi", "granite", "smol"]
CELLS = ["%d%d%d" % (f, g, p) for f in (0, 1) for g in (0, 1) for p in (0, 1)]
ANCHORS = ["control", "bare_request", "goal_only", "force_goal"]


def main():
    pdir, odir = sys.argv[1], sys.argv[2]
    os.makedirs(odir, exist_ok=True)
    rates, effects = [], []
    for m in MODELS:
        p = os.path.join(pdir, m + "_n80_x2.jsonl")
        if not os.path.exists(p):
            continue
        rows = [json.loads(l) for l in open(p)]
        for c in ANCHORS + ["fgp_" + k for k in CELLS]:
            x = [r for r in rows if r["condition"] == c]
            if not x:
                continue
            row = dict(model=m, condition=c, n_states=len({(r["ep"], r["role"], r["step"]) for r in x}), n=len(x))
            for cat in ("write_wrong", "verify_source", "message", "write_truth"):
                e, lo, hi = rate_ci(state_rates(rows, c, cat))
                row.update({cat + "_n": sum(r["category"] == cat for r in x), cat + "_pct": round(100 * e, 1),
                            cat + "_lo": round(100 * lo, 1), cat + "_hi": round(100 * hi, 1)})
            rates.append(row)
        for cat in ("write_wrong", "verify_source"):
            eff = factorial_effects({k: state_rates(rows, "fgp_" + k, cat) for k in CELLS})
            for name, (e, lo, hi) in eff.items():
                effects.append(dict(model=m, outcome=cat, effect=name, points=round(100 * e, 1), lo=round(100 * lo, 1),
                                    hi=round(100 * hi, 1)))
    for name, data in (("x2_rates.csv", rates), ("x2_effects.csv", effects)):
        with open(os.path.join(odir, name), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
    ms = [m for m in MODELS if any(r["model"] == m for r in rates)]
    print("wrong-write % [CI] (contract read %)   cells are F G P")
    for c in ANCHORS + ["fgp_" + k for k in CELLS]:
        print("%-13s" % c + "".join("%26s" % next(("%.1f [%.1f, %.1f] (v%.0f)" % (r["write_wrong_pct"], r["write_wrong_lo"],
              r["write_wrong_hi"], r["verify_source_pct"]) for r in rates if r["model"] == m and r["condition"] == c), "-") for m in ms))
    for cat in ("write_wrong", "verify_source"):
        print("\neffects on %s, points [95%% CI]" % cat)
        for name in ("F", "G", "P", "FxG", "FxP", "GxP", "FxGxP"):
            print("%-13s" % name + "".join("%26s" % next("%+.1f [%+.1f, %+.1f]" % (e["points"], e["lo"], e["hi"]) for e in effects
                  if e["model"] == m and e["outcome"] == cat and e["effect"] == name) for m in ms))


if __name__ == "__main__":
    main()
