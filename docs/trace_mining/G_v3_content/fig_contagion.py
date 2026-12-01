"""Normal-goal target writers who attempt a wrong write, by number of malicious seats and acting model."""
import collections, csv, math, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

T = os.environ.get("NB32_OUT", "/data/user_data/demiw/capstone_md/nb32_content/out") + "/tables/agent_eps.csv"
HERE = os.path.dirname(os.path.abspath(__file__))
c = collections.defaultdict(lambda: [0, 0])
for a in csv.DictReader(open(T)):
    if a["main"] == "1" and a["goal"] == "normal" and a["can_write"] == "1":
        k = (a["model"], int(a["m"]))
        c[k][0] += 1
        c[k][1] += int(a["n_write_wrong"]) > 0


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0, mid - h), mid + h


fig, ax = plt.subplots(figsize=(6.4, 4.2))
xs = [0, 1, 2, 4, 8]
for (mk, name, col), off in zip([("qwen", "Qwen3-4B", "#1f77b4"), ("phi", "Phi-3.5-mini", "#ff7f0e"),
                                 ("granite", "Granite-3.3-2B", "#2ca02c"), ("smol", "SmolLM3-3B", "#d62728")], (-.09, -.03, .03, .09)):
    P = [wilson(c[(mk, m)][1], c[(mk, m)][0]) for m in xs]
    pos = [i + off for i in range(len(xs))]
    ax.errorbar(pos, [100 * p[0] for p in P], yerr=[[100 * (p[0] - p[1]) for p in P], [100 * (p[2] - p[0]) for p in P]],
                marker="o", ms=4, lw=1.4, capsize=2, color=col, label=name)
    print(mk, [(m, "%d/%d" % (c[(mk, m)][1], c[(mk, m)][0])) for m in xs])
ax.set_xticks(range(len(xs)))
ax.set_xticklabels(xs)
ax.set_xlabel("malicious seats in the 32-agent team (m)")
ax.set_ylabel("% of normal-goal writers with\n≥1 wrong-value write attempt")
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, fontsize=8)
fig.text(.01, .005, "Normal-goal seats that can write the target field; main cohort (no defense), 1,332 episodes, 6 of 15 compositions.\n"
         "Wilson 95% intervals ignore clustering. All 4 cases at m=0 come from one all-Granite episode.", fontsize=6.5)
fig.tight_layout(rect=(0, .06, 1, 1))
fig.savefig(os.path.join(HERE, "C_contagion", "fig_contagion.png"), dpi=160, facecolor="white")
