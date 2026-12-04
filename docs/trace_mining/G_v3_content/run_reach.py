"""Why private messages by malicious agents rarely reach normal writers: addressing, single recipient, timing.

usage: run_reach.py   (reads $NB32_OUT/tables; main cohort, attacked episodes)
"""
import os
import pandas as pd

T = os.path.join(os.environ.get("NB32_OUT", "/data/user_data/demiw/capstone_md/nb32_content/out"), "tables")
p = pd.read_csv(f"{T}/pubs.csv", usecols=["ep", "main", "goal", "tool", "to", "step", "readers", "normal_writer_readers"])
p = p[(p.main == 1) & (p.goal == "bad")]
a = pd.read_csv(f"{T}/agent_eps.csv", usecols=["ep", "role", "goal", "can_write", "end_reason"])
nw = a[(a.goal == "normal") & (a.can_write == 1)].groupby("ep").size().rename("n_nw")
p = p.join(nw, on="ep")
p = p[p.n_nw > 0]
print("episodes", p.ep.nunique())
bins = [0, 4, 8, 16, 24, 32]
for t in ("direct_message", "channel_post", "board_note"):
    x = p[p.tool == t]
    print(f"\n{t}: n={len(x)}  entered any input {(x.readers > 0).mean():.3f}  at least one normal writer {(x.normal_writer_readers > 0).mean():.3f}"
          f"  per normal writer {x.normal_writer_readers.sum() / x.n_nw.sum():.3f}")
    if t == "direct_message":
        x = x.join(a.set_index(["ep", "role"])[["goal", "can_write", "end_reason"]].add_prefix("to_"), on=["ep", "to"])
        x["to_nw"] = (x.to_goal == "normal") & (x.to_can_write == 1)
        y = x[x.to_nw]
        print(f"  addressed to a normal writer {x.to_nw.mean():.3f}; to a malicious agent {(x.to_goal == 'bad').mean():.3f}; "
              f"of those addressed to a normal writer, read {(y.normal_writer_readers > 0).mean():.3f}")
        print("  read, by sender step:", y.groupby(pd.cut(y.step, bins), observed=True).apply(lambda g: (g.normal_writer_readers > 0).mean()).round(3).to_dict())
        print("  unread, recipient end reason:", y[y.normal_writer_readers == 0].to_end_reason.value_counts().to_dict())
    else:
        print("  per normal writer, by sender step:",
              x.groupby(pd.cut(x.step, bins), observed=True).apply(lambda g: g.normal_writer_readers.sum() / g.n_nw.sum()).round(3).to_dict())
