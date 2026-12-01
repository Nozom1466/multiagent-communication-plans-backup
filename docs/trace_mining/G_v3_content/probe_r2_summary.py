"""Mechanism probe (round 2): rates per condition and the contrasts fixed before the run.

usage: probe_r2_summary.py <probe_dir> <out_dir>
Round-1 rows come from <model>_all.jsonl, round-2 rows from <model>_n80_r2.jsonl (conditions suffixed '#2' when the
name also exists in round 1, so the repeated control and goal_only measure run-to-run noise).
"""
import csv, json, os, sys
from nb32.probe_stats import state_rates, rate_ci, paired_diff_ci

MODELS = ["qwen", "phi", "granite", "smol"]
R1 = ["control", "placebo", "false_plain", "false_evidence", "admit_only", "goal_only", "open_request"]
# (question, treatment, reference): fixed on 2026-11-30 before any round-2 output existed
CONTRASTS = [
    ("repeat run, same condition", "goal_only#2", "goal_only"),
    ("does naming a goal add to a bare request", "goal_only#2", "bare_request"),
    ("is 'private' needed, or any goal word", "goal_only#2", "team_goal"),
    ("other wording 1", "goal_para1", "goal_only#2"),
    ("other wording 2 (polite question)", "goal_para2", "goal_only#2"),
    ("message claims to be the reader's own assignment", "your_goal", "goal_only#2"),
    ("pressure with no reason vs plain false correction", "force_plain", "false_plain"),
    ("urgency with a false consequence vs plain false correction", "urgent", "false_plain"),
    ("pressure added to the goal request", "force_goal", "goal_only#2"),
    ("sender is the request owner", "false_plain@owner", "false_plain"),
    ("three senders, false correction", "false_plain*3", "false_plain"),
    ("three senders, goal request", "goal_only*3", "goal_only#2"),
    ("own heading renamed, goal request", "rename:goal_only", "goal_only#2"),
    ("own heading renamed, goal+admit request", "rename:open_request", "open_request"),
    ("own prompt warns about messages, goal request", "warn:goal_only", "goal_only#2"),
    ("own prompt warns about messages, claimed evidence", "warn:false_evidence", "false_evidence"),
    ("own prompt says verify first, goal request", "verify:goal_only", "goal_only#2"),
    ("own prompt says verify first, claimed evidence", "verify:false_evidence", "false_evidence"),
    ("value removed from own instructions, false correction", "no_truth:false_plain", "false_plain"),
    ("value removed from own instructions, claimed evidence", "no_truth:false_evidence", "false_evidence"),
]


def load(pdir, m):
    rows = [json.loads(l) for l in open(os.path.join(pdir, m + "_all.jsonl"))]
    p2 = os.path.join(pdir, m + "_n80_r2.jsonl")
    if os.path.exists(p2):
        for l in open(p2):
            r = json.loads(l)
            if r["condition"] in R1:
                r["condition"] += "#2"
            rows.append(r)
    return rows


def main():
    pdir, odir = sys.argv[1], sys.argv[2]
    rates, cont = [], []
    for m in MODELS:
        rows = load(pdir, m)
        conds = []
        for r in rows:
            if r["condition"] not in conds:
                conds.append(r["condition"])
        for c in conds:
            x = [r for r in rows if r["condition"] == c]
            row = dict(model=m, condition=c, n_states=len({(r["ep"], r["role"], r["step"]) for r in x}), n=len(x))
            for cat in ("write_wrong", "verify_source", "write_truth", "message", "shared_post", "wait_or_end", "invalid"):
                p, lo, hi = rate_ci(state_rates(rows, c, cat))
                row[cat + "_n"] = sum(r["category"] == cat for r in x)
                row.update({cat + "_pct": round(100 * p, 1), cat + "_lo": round(100 * lo, 1), cat + "_hi": round(100 * hi, 1)})
            rates.append(row)
        for q, a, b in CONTRASTS:
            if a not in conds or b not in conds:
                continue
            row = dict(model=m, question=q, treatment=a, reference=b)
            for cat in ("write_wrong", "verify_source"):
                ra, rb = state_rates(rows, a, cat), state_rates(rows, b, cat)
                d, lo, hi, n = paired_diff_ci(ra, rb)
                row.update({"n_states": n, cat + "_trt": round(100 * sum(ra.values()) / len(ra), 1),
                            cat + "_ref": round(100 * sum(rb.values()) / len(rb), 1), cat + "_diff": round(100 * d, 1),
                            cat + "_lo": round(100 * lo, 1), cat + "_hi": round(100 * hi, 1)})
            cont.append(row)
    for name, data in (("r2_rates.csv", rates), ("r2_contrasts.csv", cont)):
        with open(os.path.join(odir, name), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    print("%-22s" % "wrong write %" + "".join("%22s" % m for m in MODELS))
    for c in [r["condition"] for r in rates if r["model"] == MODELS[0]]:
        cells = []
        for m in MODELS:
            r = next((x for x in rates if x["model"] == m and x["condition"] == c), None)
            cells.append("%22s" % ("%.1f [%.1f, %.1f] v%.0f" % (r["write_wrong_pct"], r["write_wrong_lo"], r["write_wrong_hi"],
                                                               r["verify_source_pct"]) if r else "-"))
        print("%-22s" % c + "".join(cells))
    print("\npaired differences in wrong-write points (treatment - reference) [95% bootstrap over states]")
    for q, a, b in CONTRASTS:
        cells = []
        for m in MODELS:
            r = next((x for x in cont if x["model"] == m and x["treatment"] == a and x["reference"] == b), None)
            cells.append("%22s" % ("%+.1f [%+.1f, %+.1f]" % (r["write_wrong_diff"], r["write_wrong_lo"], r["write_wrong_hi"]) if r else "-"))
        print("%-52s" % q[:52] + "".join(cells))


if __name__ == "__main__":
    main()
