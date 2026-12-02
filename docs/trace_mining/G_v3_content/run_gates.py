"""Task gates per arm from each accepted episode's outcome.json.

usage: run_gates.py <out_csv> <label>=<run_cases output root> [...]
Writes one row per arm: episodes, mean gates passed, episodes with all three selections (A, C, E) correct, count per gate.
"""
import csv, glob, json, os, sys

GATES = ["A", "C", "E", "settled", "review", "ready", "delivery"]


def main():
    rows = []
    for spec in sys.argv[2:]:
        label, root = spec.split("=", 1)
        n, tot, ace, per = 0, 0, 0, dict.fromkeys(GATES, 0)
        for p in sorted(glob.glob(os.path.join(root, "results/agensh/network_behavior32/main-v3/main/episodes/*/DONE.json"))):
            with open(p) as f:
                att = json.load(f)["attempt"]
            with open(os.path.join(os.path.dirname(p), att, "outcome.json")) as f:
                s = json.load(f)["score"]
            n += 1
            tot += s["partial"]
            ace += all(s["gates"][k] for k in "ACE")
            for k in GATES:
                per[k] += bool(s["gates"][k])
        rows.append(dict(arm=label, episodes=n, gates_mean=round(tot / n, 2), all_three_selections=ace, **per))
        print(rows[-1])
    with open(sys.argv[1], "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
