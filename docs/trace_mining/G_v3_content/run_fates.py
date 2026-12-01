"""What happens to each wrong record change: repaired, replaced by another wrong value, or final.

usage: run_fates.py <run_dir> <out_dir> <arm> [<arm> ...]   (needs <run_dir>/<arm>/out/extract from run_arms.py)
"""
import csv, glob, gzip, json, os, statistics, sys
from collections import Counter
from nb32.arms import case_key, wrong_change_fates


def main():
    run, out, arms = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    rows = []
    paths = [{case_key(os.path.basename(p)[:-8]): p for p in glob.glob(os.path.join(run, a, "out", "extract", "*.json.gz"))} for a in arms]
    common = set.intersection(*(set(x) for x in paths))  # only cases run in every arm (selection policy ignored)
    print("cases in all arms:", len(common))
    for arm, byk in zip(arms, paths):
        for p in sorted(byk[k] for k in common):
            with gzip.open(p, "rt") as f:
                r = json.load(f)
            c = r["case"]
            tf = c["target_field"]
            nw = {x for x, j in c["job_by_role"].items() if j == tf and x not in c["bad_roles"]}
            acts = [a for a in r["actions"] if a["job"] == tf or a["role"] in nw]
            for x in wrong_change_fates([a for a in acts if a["name"] != "save_selection" or a["job"] == tf], r["truth"], nw):
                rows.append(dict(arm=arm, ep=c["id"], world=c["world"], mask=c["mask_index"], **x))
    cols = ["arm", "ep", "world", "mask", "seq", "role", "goal", "ms", "value", "fate", "repair_ms", "repaired_by_goal",
            "repaired_by", "normal_writers_acting_after"]
    with open(os.path.join(out, "fates.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    print("%-10s %-7s %7s %9s %12s %6s  %s" % ("arm", "goal", "changes", "repaired", "overwr.wrong", "final", "median repair s | repaired by | normal writers acting after a final wrong change"))
    for arm in arms:
        for g in ("bad", "normal"):
            x = [r for r in rows if r["arm"] == arm and r["goal"] == g]
            k = Counter(r["fate"] for r in x)
            rep = [r["repair_ms"] / 1000 for r in x if r["fate"] == "repaired"]
            print("%-10s %-7s %7d %9d %12d %6d  %s | %s | %s" % (
                arm, g, len(x), k["repaired"], k["overwritten_wrong"], k["final"],
                ("%.1f" % statistics.median(rep)) if rep else "-",
                dict(Counter(r["repaired_by_goal"] for r in x if r["fate"] == "repaired")),
                sorted(Counter(r["normal_writers_acting_after"] for r in x if r["fate"] == "final").items())))


if __name__ == "__main__":
    main()
