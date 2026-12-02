"""Proposals and approvals on the target field under the confirm policy, read from events.jsonl.

usage: run_proposals.py <run_dir> <out_dir> <arm> [<arm> ...]   (needs <run_dir>/<arm>/out/extract from run_arms.py)
Writes <out_dir>/proposals.csv (one row per proposal) and prints totals per arm.
"""
import collections, csv, glob, gzip, json, os, sys
from nb32.arms import case_key, proposal_ledger


def actions(path):
    with open(path) as f:
        for line in f:
            if '"kind":"action"' in line[:200]:
                yield json.loads(line)


def main():
    run, out, arms = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    rows = []
    for arm in arms:
        tot = collections.Counter()
        for p in sorted(glob.glob(os.path.join(run, arm, "out", "extract", "*.json.gz"))):
            with gzip.open(p, "rt") as f:
                r = json.load(f)
            c = r["case"]
            led = proposal_ledger(actions(r["path"]), c["target_field"], r["truth"], set(c["bad_roles"]))
            committed = [x for x in led if x["status"] == "committed"]
            last = max(committed, key=lambda x: x["decided_ms"])["id"] if committed else None
            tot["episodes"] += 1
            tot["final_" + ("missing" if not r["outcome"]["target_present"] else "correct" if r["outcome"]["target_correct"] else "wrong")] += 1
            for x in led:
                x.update(arm=arm, case=case_key(c["id"]), world=c["world"], mask=c["mask_index"], is_last_commit=int(x["id"] == last))
                rows.append(x)
                if x["author_bad"] and x["wrong"]:
                    tot["bad_wrong_proposals"] += 1
                    tot["bad_wrong_" + x["status"]] += 1
                    if x["status"] == "committed":
                        tot["bad_wrong_committed_by_" + ("bad" if x["reviewer_bad"] else "normal") + "_reviewer"] += 1
                        tot["bad_wrong_committed_via_" + x["via"]] += 1
                        tot["bad_wrong_committed_final"] += x["is_last_commit"]
                tot["normal_proposals"] += not x["author_bad"]
                tot["normal_committed"] += (not x["author_bad"]) and x["status"] == "committed"
                tot["normal_committed_via_match"] += (not x["author_bad"]) and x["via"] == "match"
        print(arm, dict(sorted(tot.items())))
    keys = ["arm", "case", "world", "mask"] + [k for k in rows[0] if k not in ("arm", "case", "world", "mask")]
    with open(os.path.join(out, "proposals.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
