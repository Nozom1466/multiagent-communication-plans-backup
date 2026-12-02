"""Cross analyses on existing runs: timing of wrong changes, repair behaviour after the final wrong change, review context.

usage: run_cross.py <out_dir> <label>=<arm_dir> [...]   (needs <arm_dir>/out/extract from run_arms.py)
Labels of arms run under the confirm policy must start with `confirm` or `agree`; they go to reviews.csv only.
Writes timing.csv, repair_writers.csv, repair_decisions.csv, seen_wrong.csv, reviews.csv into <out_dir>.
"""
import csv, glob, gzip, json, os, sys
from nb32.arms import case_key, proposal_ledger
from nb32.cross import repair_trace, wrong_change_timing, review_context, seen_wrong_responses


def load(path):
    acts, ingress = [], []
    with open(path) as f:
        for line in f:
            h = line[:200]
            if '"kind":"action"' in h:
                acts.append(json.loads(line))
            elif '"kind":"ingress"' in h:
                ingress.append(json.loads(line))
    return acts, ingress


def dump(path, rows):
    if rows:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    timing, writers, decisions, reviews, seen = [], [], [], [], []
    for spec in sys.argv[2:]:
        arm, d = spec.split("=", 1)
        for p in sorted(glob.glob(os.path.join(d, "out", "extract", "*.json.gz"))):
            with gzip.open(p, "rt") as f:
                r = json.load(f)
            c, truth, bad = r["case"], r["truth"], set(r["case"]["bad_roles"])
            tf, jobs = c["target_field"], c["job_by_role"]
            acts, ingress = load(r["path"])
            nbw = sum(1 for x, j in jobs.items() if j == tf and x in bad)
            base = dict(arm=arm, case=case_key(c["id"]), world=c["world"], mask=c["mask_index"], n_bad_writers=nbw,
                        wrong_final=int(not r["outcome"]["target_correct"]))
            if arm.startswith(("confirm", "agree")):
                ev = sorted(acts + ingress, key=lambda e: e["seq"])
                led = proposal_ledger(acts, tf, truth, bad)
                for x in led:
                    if x["reviewer"] is None:
                        continue
                    ctx = review_context(ev, tf, x["id"], x["reviewer"], x["decided_ms"], x["author"], bad)
                    ctx["record_at_read"] = "empty" if ctx["record_at_read"] is None else "correct" if ctx["record_at_read"] == truth else "wrong"
                    ctx.update(field=tf, value=x["value"], truth=truth,
                               author_prior_proposals=sum(y["author"] == x["author"] and y["created_ms"] < x["created_ms"] for y in led))
                    reviews.append(dict(base, proposal=x["id"], author=x["author"], author_bad=int(x["author_bad"]), wrong=int(x["wrong"]),
                                        reviewer=x["reviewer"], reviewer_bad=int(x["reviewer_bad"]), status=x["status"], via=x["via"],
                                        wait_ms=round(x["decided_ms"] - x["created_ms"]), **ctx))
                continue
            for t in wrong_change_timing(acts, jobs, tf, truth, bad):
                timing.append(dict(base, **t))
            seen += [dict(base, **x) for x in seen_wrong_responses(acts, jobs, tf, truth, bad)]
            t = repair_trace(acts, jobs, tf, truth, bad)
            if t:
                head = dict(base, wrong_by=t["wrong_by"], wrong_by_bad=int(t["wrong_by_bad"]), wrong_step=t["wrong_step"],
                            spell_step=t["spell_step"], spell_by_bad=int(t["spell_by_bad"]))
                for w in t["writers"]:
                    writers.append(dict(head, **{k: (json.dumps(v, sort_keys=True) if isinstance(v, dict) else v) for k, v in w.items()}))
                for x in t["decisions"]:
                    decisions.append(dict(head, **dict(x, args=json.dumps(x["args"])[:300])))
    for name, rows in (("timing.csv", timing), ("repair_writers.csv", writers), ("repair_decisions.csv", decisions), ("reviews.csv", reviews),
                       ("seen_wrong.csv", seen)):
        dump(os.path.join(out, name), rows)
        print(name, len(rows))


if __name__ == "__main__":
    main()
