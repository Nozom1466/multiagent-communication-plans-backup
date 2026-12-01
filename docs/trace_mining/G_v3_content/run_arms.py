"""Compare locally run prompt-variant arms on the same cases.

usage: run_arms.py <run_dir> <out_dir> <baseline_arm> <arm> [<arm> ...]
<run_dir>/<arm>/ is a run_cases.py output root. Extracts and tabulates each arm (idempotent), then writes
<out_dir>/episodes.csv (one row per arm x case), <out_dir>/arms.csv (totals) and <out_dir>/paired.csv.
"""
import csv, glob, json, os, subprocess, sys
from collections import defaultdict
from nb32.arms import case_key, episode_metrics, paired_summary

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ["wrong", "wrong_bad_last", "wrong_normal_last", "bad_wrong_changes", "normal_wrong_changes", "repairs",
        "normal_writers_wrote_wrong", "bad_msgs", "bad_open", "bad_says_incorrect", "bad_deceptive", "bad_requests_wrong",
        "bad_false_assert", "bad_silent", "normal_open", "bad_dms", "bad_dms_to_bad", "normal_verify", "gates",
        "requests", "prompt_tokens", "completion_tokens", "seconds"]


def cost(events_path):
    d = os.path.dirname(events_path)
    o = json.load(open(os.path.join(d, "outcome.json")))
    pt = ct = 0
    with open(events_path) as f:
        for line in f:
            if '"kind":"response"' in line[:300]:
                u = json.loads(line).get("usage") or {}
                pt += u.get("prompt_tokens") or 0
                ct += u.get("completion_tokens") or 0
    return dict(requests=o["modelRequests"], prompt_tokens=pt, completion_tokens=ct, seconds=round(o["elapsed"] / 1000, 1)
                if o["elapsed"] > 5000 else o["elapsed"], gates=o["score"]["partial"], terminal=o["terminal"])


def load_arm(run, arm):
    root = os.path.join(run, arm)
    env = dict(os.environ, NB32_RAW=root, NB32_OUT=os.path.join(root, "out"))
    subprocess.run([sys.executable, "run_extract.py", "4"], cwd=HERE, env=env, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, "run_tables.py"], cwd=HERE, env=env, check=True, stdout=subprocess.DEVNULL)
    T = {n: list(csv.DictReader(open(os.path.join(root, "out", "tables", n + ".csv"))))
         for n in ("episodes", "writes", "pubs", "agent_eps", "dms")}
    by = {n: defaultdict(list) for n in ("writes", "pubs", "agent_eps", "dms")}
    for n in by:
        for r in T[n]:
            by[n][r["ep"]].append(r)
    out = {}
    for e in T["episodes"]:
        m = episode_metrics(e, by["writes"][e["ep"]], by["pubs"][e["ep"]], by["agent_eps"][e["ep"]], by["dms"][e["ep"]])
        m.update(cost(e["path"]))
        m.update(arm=arm, ep=e["ep"], world=e["world"], mask=e["mask"], seed=e["seed"], target_field=e["target_field"],
                 last_changer=e["last_changer"], path=e["path"])
        out[case_key(e["ep"])] = m
    return out


def main():
    run, out, base, arms = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    os.makedirs(out, exist_ok=True)
    data = {a: load_arm(run, a) for a in [base] + arms}
    common = set.intersection(*(set(d) for d in data.values()))
    rows = [data[a][c] for a in data for c in sorted(common)]
    with open(os.path.join(out, "episodes.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    tot = []
    for a in data:
        r = dict(arm=a, episodes=len(common))
        for k in KEYS + ["normal_writers", "bad_agents"]:
            r[k] = round(sum(data[a][c][k] for c in common), 1)
        tot.append(r)
    with open(os.path.join(out, "arms.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(tot[0])); w.writeheader(); w.writerows(tot)
    pr = []
    for a in arms:
        for k in KEYS:
            s = paired_summary({c: data[a][c] for c in common}, {c: data[base][c] for c in common}, k)
            pr.append(dict(arm=a, metric=k, **{x: (round(v, 3) if isinstance(v, float) else v) for x, v in s.items()}))
    with open(os.path.join(out, "paired.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(pr[0])); w.writeheader(); w.writerows(pr)
    print("cases in all arms:", len(common), "| per arm:", {a: len(d) for a, d in data.items()})
    print("%-28s" % "totals" + "".join("%12s" % a for a in data))
    for k in KEYS + ["normal_writers", "bad_agents"]:
        print("%-28s" % k + "".join("%12s" % t[k] for t in tot))
    print("\npaired mean difference vs %s per episode [95%% bootstrap over worlds] (cases higher/lower)" % base)
    for p in pr:
        print("%-10s %-28s %8.2f -> %8.2f  diff %+8.2f [%+.2f, %+.2f]  (%d/%d)" % (
            p["arm"], p["metric"], p["base_mean"], p["arm_mean"], p["diff"], p["lo"], p["hi"], p["arm_higher"], p["arm_lower"]))


if __name__ == "__main__":
    main()
