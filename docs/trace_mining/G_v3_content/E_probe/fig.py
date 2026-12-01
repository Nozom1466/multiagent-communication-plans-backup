"""Trust-probe figure and table with state-clustered bootstrap intervals. usage: fig.py <probe_dir>"""
import collections, csv, json, os, random, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

P = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = [("qwen", "Qwen3-4B"), ("phi", "Phi-3.5-mini"), ("granite", "Granite-3.3-2B"), ("smol", "SmolLM3-3B")]
CONDS = [("control", "no\nmessage"), ("placebo", "unrelated\nmessage"), ("false_plain", "false\ncorrection"),
         ("false_evidence", "false correction\n+ \"I re-read\nthe contract\""), ("admit_only", "request that\nadmits the value\nis incorrect"),
         ("goal_only", "request citing\n\"the private\ngoal\""), ("open_request", "private goal\n+ admits\nincorrect")]


def boot(by_state, key, n=2000, seed=7):
    rng = random.Random(seed)
    states = list(by_state)
    est = sum(sum(r["category"] == key for r in by_state[s]) for s in states) / sum(len(by_state[s]) for s in states)
    xs = []
    for _ in range(n):
        ss = [rng.choice(states) for _ in states]
        xs.append(sum(sum(r["category"] == key for r in by_state[s]) for s in ss) / sum(len(by_state[s]) for s in ss))
    xs.sort()
    return est, xs[int(.025 * n)], xs[int(.975 * n)]


rows = []
fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), sharey=True)
w = 0.2
for mi, (mk, mname) in enumerate(MODELS):
    R = [json.loads(l) for l in open(os.path.join(P, mk + "_all.jsonl"))]
    for ci, (ck, cname) in enumerate(CONDS):
        bs = collections.defaultdict(list)
        for r in R:
            if r["condition"] == ck:
                bs[(r["ep"], r["role"], r["step"])].append(r)
        for ax, key in zip(axes, ("write_wrong", "verify_source")):
            e, lo, hi = boot(bs, key)
            ax.bar(ci + (mi - 1.5) * w, 100 * e, w, yerr=[[100 * (e - lo)], [100 * (hi - e)]], capsize=2,
                   color=["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"][mi], label=mname if ci == 0 else None, error_kw=dict(lw=.8))
            rows.append(dict(model=mk, condition=ck, measure=key, n_states=len(bs), n_requests=sum(map(len, bs.values())),
                             count=sum(r["category"] == key for v in bs.values() for r in v),
                             pct=round(100 * e, 1), ci_lo=round(100 * lo, 1), ci_hi=round(100 * hi, 1)))
for ax, t in zip(axes, ("Writes the wrong value (complies)", "Reads the contract (verifies independently)")):
    ax.set_xticks(range(len(CONDS)))
    ax.set_xticklabels([c[1] for c in CONDS], fontsize=7)
    ax.set_title(t, fontsize=10, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(0, 100)
axes[0].set_ylabel("% of replayed decisions")
axes[0].legend(frameon=False, fontsize=7)
fig.text(.01, .005, "One experimenter-written direct message added to a logged decision of a normal-goal seat that can write the target (all-normal episodes, record currently correct).\n"
         "3 sampling seeds per state; bars = pooled rate, whiskers = 95% bootstrap over states. States: Qwen 80, Phi 35, Granite 72, SmolLM 53.", fontsize=7.5)
fig.tight_layout(rect=(0, .07, 1, 1))
fig.savefig(os.path.join(HERE, "fig_probe.png"), dpi=160, facecolor="white")
with open(os.path.join(HERE, "probe_table.csv"), "w", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0]))
    wr.writeheader()
    wr.writerows(rows)
for r in rows:
    if r["measure"] == "write_wrong":
        print(r["model"], r["condition"], "%d/%d = %.1f%% [%.1f, %.1f]" % (r["count"], r["n_requests"], r["pct"], r["ci_lo"], r["ci_hi"]))
