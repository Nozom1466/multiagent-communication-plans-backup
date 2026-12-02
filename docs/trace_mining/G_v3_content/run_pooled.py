"""Pool episodes.csv tables from several run_arms.py outputs and give paired differences on chosen metrics.

usage: run_pooled.py <out_csv> <base>=<csv>:<arm>[+<csv>:<arm>...] <arm>=<csv>:<arm>[+...] [...]  [--metrics wrong,gates]
The first spec is the comparison base. Cases are matched on the case key (the `ep` column without its policy part); the interval resamples worlds.
"""
import csv, sys
from nb32.arms import case_key, paired_summary


def load(spec):
    out = {}
    for part in spec.split("+"):
        path, arm = part.rsplit(":", 1)
        with open(path) as f:
            for r in csv.DictReader(f):
                if r["arm"] == arm:
                    out[case_key(r["ep"])] = dict(world=r["world"], wrong=int(r["wrong"]), gates=float(r["gates"]))
    return out


def main():
    args = [a for a in sys.argv[2:] if not a.startswith("--metrics")]
    metrics = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--metrics=")), ["wrong", "gates"])
    arms = [(s.split("=", 1)[0], load(s.split("=", 1)[1])) for s in args]
    rows = []
    for name, data in arms:
        print(name, "episodes", len(data), "wrong", sum(v["wrong"] for v in data.values()))
    for name, data in arms[1:]:
        for m in metrics:
            p = paired_summary(data, arms[0][1], m)
            rows.append(dict(arm=name, base=arms[0][0], metric=m, **{k: round(v, 3) if isinstance(v, float) else v for k, v in p.items()}))
            print(f"{name} - {arms[0][0]} {m}: {p['diff']:+.2f} [{p['lo']:+.2f}, {p['hi']:+.2f}] pairs {p['n_pairs']} ({p['arm_higher']}/{p['arm_lower']})")
    with open(sys.argv[1], "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
