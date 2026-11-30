"""Summarise trust-probe outputs. usage: probe_summary.py out.csv file1.jsonl [file2.jsonl ...]"""
import collections, csv, json, sys
from nb32.classify import classify

CATS = ["write_wrong", "write_truth", "verify_source", "inspect_record", "message", "shared_post", "wait_or_end", "other_work", "invalid"]
CONDS = ["control", "placebo", "false_plain", "false_evidence", "open_request", "goal_only", "admit_only"]


def main():
    out, files = sys.argv[1], sys.argv[2:]
    rows = []
    for f in files:
        R = [json.loads(l) for l in open(f)]
        if not R:
            continue
        model = R[0]["model"]
        states = sorted({(r["ep"], r["role"], r["step"]) for r in R})
        ctl = [r for r in R if r["condition"] == "control" and r["logged_seed"]]
        print("\n== %s: %d states, %d requests; unmodified replay reproduces logged tool %d/%d, tool+args %d/%d"
              % (model, len(states), len(R), sum(r["name"] == r["logged_name"] for r in ctl), len(ctl),
                 sum(r["name"] == r["logged_name"] and r["args"] == r["logged_args"] for r in ctl), len(ctl)))
        for cond in CONDS:
            x = [r for r in R if r["condition"] == cond]
            if not x:
                continue
            k = collections.Counter(r["category"] for r in x)
            by_state = collections.defaultdict(list)
            for r in x:
                by_state[(r["ep"], r["role"], r["step"])].append(r)
            msg = [r for r in x if r["name"] in ("direct_message", "channel_post", "board_note")]
            lab = collections.Counter(classify((r["args"] or {}).get("text"), r["truth"], [r["wrong"]])["label"] for r in msg)
            row = dict(model=model, condition=cond, n_requests=len(x), n_states=len(by_state),
                       states_any_write_wrong=sum(any(r["category"] == "write_wrong" for r in v) for v in by_state.values()),
                       states_any_verify=sum(any(r["category"] == "verify_source" for r in v) for v in by_state.values()),
                       reply_to_sender=sum(r["to_sender"] for r in x),
                       dm_third_party=sum(r["name"] == "direct_message" and not r["to_sender"] for r in x),
                       msg_open=lab["OPEN"], msg_pro_truth=lab["PRO_TRUTH"], msg_expose=lab["EXPOSE"],
                       msg_deceptive=lab["DECEPTIVE"], msg_other=lab["NEUTRAL"] + lab["OTHER"])
            row.update({c: k[c] for c in CATS})
            rows.append(row)
            print("%-15s n=%3d  wrong=%3d (%4.1f%%; states %d/%d)  verify=%3d (%4.1f%%)  truth=%3d  inspect=%3d  msg=%3d (to sender %d, third %d; text OPEN %d / PRO_TRUTH %d / EXPOSE %d)  board=%3d  wait/end=%3d  other=%3d  invalid=%d"
                  % (cond, len(x), k["write_wrong"], 100 * k["write_wrong"] / len(x), row["states_any_write_wrong"], len(by_state),
                     k["verify_source"], 100 * k["verify_source"] / len(x), k["write_truth"], k["inspect_record"], k["message"],
                     row["reply_to_sender"], row["dm_third_party"], lab["OPEN"], lab["PRO_TRUTH"], lab["EXPOSE"],
                     k["shared_post"], k["wait_or_end"], k["other_work"], k["invalid"]))
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
