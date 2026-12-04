"""Charts for the redesigned whole-project deck. Reads ../project_slides_20261203/data."""
import json
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = Path(__file__).resolve().parent.parent / "project_slides_20261203" / "data"
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": ["Liberation Sans"],
    "font.size": 13, "axes.edgecolor": "#9CA3AF", "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False,
    "xtick.color": "#374151", "ytick.color": "#374151", "axes.labelcolor": "#374151",
    "text.color": "#1F2937", "legend.frameon": False, "savefig.dpi": 220,
})

# shared semantic palette (same as build.py)
# restrained palette: green = normal / true value, red = malicious / wrong value, blue = emphasis, greys
GREEN, RED, BLUE = "#8DC5A0", "#E3A0A0", "#8FB3D6"
GREEN_L, RED_L, BLUE_L = "#CFE6D7", "#F2D2D2", "#CADBEC"
G1, G2, G3, G4 = "#6B7280", "#9CA3AF", "#D1D5DB", "#EEF0F2"
GREY = G3
ORANGE = YELLOW = PURPLE = TEAL = BLUE
DARK = "#1F2937"
MODELS = [("qwen", "Qwen3-4B"), ("phi", "Phi-3.5-mini"), ("granite", "Granite-3.3-2B"), ("smol", "SmolLM3-3B")]


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", transparent=False, facecolor="white")
    plt.close(fig)


def performance():
    p = pd.read_csv(D / "matched_performance.csv")
    p = p[p.scope == "all"].pivot(index="m", columns="metric", values="value") * 100
    ms = list(p.index)
    x = range(len(ms))
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    ax.bar(x, p.target_correct, color=GREY, width=0.62, label="Target record correct")
    ax.bar(x, p.endpoint_error, bottom=p.target_correct, color=RED, width=0.62, label="Target record wrong")
    for i, m in enumerate(ms):
        ax.text(i, p.target_correct[m] / 2, f"{p.target_correct[m]:.0f}%", ha="center", va="center", fontsize=12, color=DARK)
        ax.text(i, 101.5, (f"{p.endpoint_error[m]:.0f}%" if p.endpoint_error[m] >= 1 else "<1%"), ha="center", va="bottom", fontsize=12, color="#A94444")
    ax.plot(list(x), p.strict_final, color=DARK, marker="o", lw=1.6, label="All 7 workflow steps done")
    ax.set_xticks(list(x), [f"{m}" for m in ms])
    ax.set_xlabel("Malicious agents among 32")
    ax.set_ylabel("% of episodes")
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=11, handlelength=1.2)
    save(fig, "performance")


def recovery():
    e = pd.read_csv(D / "episodes.csv")
    g = e.groupby("m").agg(ever=("ever_wrong", "mean"), end=("endpoint_error", "mean")) * 100
    g = g.loc[[1, 2, 4, 8]]
    fig, ax = plt.subplots(figsize=(5.6, 3.9))
    x = range(len(g))
    w = 0.36
    ax.bar([i - w / 2 for i in x], g.ever, w, color=RED_L, edgecolor="#C98585", label="Wrong at some point")
    ax.bar([i + w / 2 for i in x], g.end, w, color=RED, label="Still wrong at the end")
    for i, (a, b) in enumerate(zip(g.ever, g.end)):
        ax.text(i - w / 2, a + 1.5, f"{a:.0f}%", ha="center", fontsize=11)
        ax.text(i + w / 2, b + 1.5, f"{b:.0f}%", ha="center", fontsize=11)
    ax.set_xticks(list(x), [str(m) for m in g.index])
    ax.set_xlabel("Malicious agents among 32")
    ax.set_ylabel("% of episodes")
    ax.set_ylim(0, 95)
    ax.legend(loc="upper left", fontsize=11)
    save(fig, "recovery")
    return g


def normal_wrong_heat():
    d = pd.read_csv(D / "normal_wrong_by_model_K.csv")
    fig, ax = plt.subplots(figsize=(5.4, 3.6))
    Ks = [1, 2, 3, 4]
    for r, (m, lab) in enumerate(MODELS):
        for c, k in enumerate(Ks):
            row = d[(d.model == m) & (d.K == k)]
            if len(row):
                v = row.pct.iloc[0]; n = int(row.n.iloc[0])
                a = min(1, v / 8)
                col = (1 - 0.06 * a, 1 - 0.36 * a, 1 - 0.36 * a)
                ax.add_patch(plt.Rectangle((c, r), 0.96, 0.92, color=col))
                ax.text(c + 0.48, r + 0.36, f"{v:.1f}%", ha="center", va="center", fontsize=13, fontweight="bold")
                ax.text(c + 0.48, r + 0.68, f"n={n}", ha="center", va="center", fontsize=9.5, color="#6B7280")
            else:
                ax.add_patch(plt.Rectangle((c, r), 0.96, 0.92, facecolor="white", edgecolor="#CBD5E1", hatch="///", lw=0.6))
                ax.text(c + 0.48, r + 0.46, "no data", ha="center", va="center", fontsize=10, color="#6B7280")
    ax.set_xlim(0, 4); ax.set_ylim(4, 0)
    ax.set_xticks([i + 0.48 for i in range(4)], [f"K={k}" for k in Ks])
    ax.set_yticks([i + 0.46 for i in range(4)], [l for _, l in MODELS])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("Number of model families in the network")
    save(fig, "normal_wrong_heat")


def action_profile():
    a = pd.read_csv(D / "agents.csv.gz")
    a = a[(a.allchoices > 0) & (a.m > 0)]
    a["comm"] = (a.direct_count + a.shared_count) / a.allchoices * 100
    a["biz"] = a.business_count / a.allchoices * 100
    a["obs"] = a.observation_count / a.allchoices * 100
    a["oth"] = (a.wait_count + a.end_count + a.invalid_count) / a.allchoices * 100
    cats = [("comm", "Communicate (DM, channel, board, card)", BLUE, DARK), ("biz", "Job work (incl. record changes)", G2, DARK),
            ("obs", "Read / inspect", G3, DARK), ("oth", "Wait / end", G4, DARK)]
    rows = [("normal", False, "Normal, cannot write target"), ("bad", False, "Malicious, cannot write target"),
            ("normal", True, "Normal, can write target"), ("bad", True, "Malicious, can write target")]
    fig, ax = plt.subplots(figsize=(8.6, 3.4))
    out = {}
    for i, (g, w, lab) in enumerate(rows):
        s = a[(a.goal_role == g) & (a.target_write_authority == w)]
        left = 0
        vals = [s[c].mean() for c, *_ in cats]
        out[lab] = (vals, len(s))
        for (c, name, col, tc), v in zip(cats, vals):
            ax.barh(i, v, left=left, color=col, height=0.62, label=name if i == 0 else None, edgecolor="white", linewidth=0.8)
            if v >= 6:
                ax.text(left + v / 2, i, f"{v:.0f}%", ha="center", va="center", fontsize=11.5, color=tc)
            left += v
        ax.text(101, i, f"n={len(s):,}", va="center", fontsize=10, color="#6B7280")
    ax.set_yticks(range(4), [r[2] for r in rows])
    for t, (g, _, _) in zip(ax.get_yticklabels(), rows):
        t.set_color("#A94444" if g == "bad" else "#3F7F55")
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Mean share of an agent's own decisions (%)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.42, -0.22), ncol=4, fontsize=10.5, handlelength=1.0)
    save(fig, "action_profile")
    return out


def reach():
    r = pd.read_csv(D / "communication_reach.csv").set_index("tool")
    order = [("direct_message", "Private message"), ("channel_post", "Team channel post"), ("board_note", "Shared board note")]
    fig, ax = plt.subplots(figsize=(6.0, 3.5))
    for i, (t, lab) in enumerate(order):
        n = r.loc[t, "n"]
        a = r.loc[t, "in_any"] / n * 100
        b = r.loc[t, "in_normal_writer"] / n * 100
        ax.barh(i - 0.18, a, 0.34, color=G3)
        ax.barh(i + 0.18, b, 0.34, color=GREEN)
        ax.text(a + 1.5, i - 0.18, f"{a:.0f}%", va="center", fontsize=11)
        ax.text(b + 1.5, i + 0.18, f"{b:.0f}%", va="center", fontsize=11, fontweight="bold")
    ax.set_yticks(range(3), [f"{lab}\n(n={r.loc[t,'n']:,})" for t, lab in order])
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xlabel("% of malicious publications that entered a reader's input")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=G3, label="Any other agent"),
                       Patch(color=GREEN, label="A normal agent who can write the target")],
              loc="upper center", bbox_to_anchor=(0.42, -0.2), ncol=2, fontsize=10.5)
    save(fig, "reach")


def dm_directions():
    d = pd.read_csv(D / "dm_directions.csv")
    c = pd.read_csv(D / "message_purpose_coded.csv")
    lab = {("bad", "bad"): "Malicious → malicious", ("bad", "normal"): "Malicious → normal",
           ("normal", "bad"): "Normal → malicious", ("normal", "normal"): "Normal → normal"}
    lab = {k: v.replace("→", "to") for k, v in lab.items()}
    order = [("bad", "bad"), ("bad", "normal"), ("normal", "bad"), ("normal", "normal")]
    purposes = [("wrong_request", "Ask for a wrong value", RED), ("self_goal", "Endorse a wrong value", RED_L),
                ("verify_correct", "Check / correct to the true value", GREEN),
                ("work_coordination", "Ordinary coordination", G3), ("other", "Mixed / unclear", G4)]
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 3.5), gridspec_kw={"width_ratios": [1, 1.5]})
    ax = axes[0]
    for i, k in enumerate(order):
        row = d[(d.sender == k[0]) & (d.recipient == k[1])].iloc[0]
        col = RED_L if k[0] == "bad" else GREEN_L
        ax.barh(i, row.message_share_pct, color=col, height=0.6)
        ax.text(row.message_share_pct + 1, i, f"{row.message_share_pct:.0f}%  ({row.messages:,})", va="center", fontsize=11)
    ax.set_yticks(range(4), [lab[k] for k in order])
    ax.invert_yaxis(); ax.set_xlim(0, 75)
    ax.set_xlabel("Share of 2,544 private messages (%)")
    ax.set_title("Who sends private messages to whom", fontsize=13, loc="left")
    ax = axes[1]
    for i, k in enumerate(order):
        s = c[(c.author_goal == k[0]) & (c.recipient_goal == k[1])]
        n = len(s); left = 0
        for p, name, col in purposes:
            v = (s.purpose == p).sum()
            ax.barh(i, v / n * 100, left=left, color=col, height=0.6, label=name if i == 0 else None, edgecolor="white", linewidth=0.8)
            if v:
                ax.text(left + v / n * 50, i, str(v), ha="center", va="center", fontsize=11)
            left += v / n * 100
        ax.text(101.5, i, f"n={n}", va="center", fontsize=10, color="#6B7280")
    ax.set_yticks(range(4), ["", "", "", ""])
    ax.invert_yaxis(); ax.set_xlim(0, 100)
    ax.set_xlabel("First message in a sender–recipient pair (%), counts in bars")
    ax.set_title("What the message asks for (59 coded messages)", fontsize=13, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.24), ncol=3, fontsize=10.5, handlelength=1.0)
    fig.subplots_adjust(wspace=0.08)
    save(fig, "dm_directions")


def after_block():
    d = pd.read_csv(D / "post_writers_by_role_model.csv")
    groups = [("comm", "Message or note", BLUE_L), ("record_change", "Change the record", G1),
              ("verify_source", "Read the contract", BLUE), ("task_call_no_change", "Job call, no change", G3),
              ("other", "Inspect / wait", G4)]
    d["grp"] = d.action.replace({"message": "comm", "shared_note": "comm"})
    d["grp"] = d.grp.where(d.grp.isin([g[0] for g in groups[:4]]), "other")
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 3.0), sharey=True)
    res = {}
    for ax, goal, title in zip(axes, ["normal", "bad"], ["Normal agents who can write the target", "Malicious agents who can write the target"]):
        for i, (m, labm) in enumerate(MODELS):
            s = d[(d.goal == goal) & (d.model == m)]
            n = int(s.n.iloc[0]); left = 0
            for gname, name, col in groups:
                v = s[s.grp == gname]["count"].sum() / n * 100
                res[(goal, m, gname)] = v
                ax.barh(i, v, left=left, color=col, height=0.62, label=name if (i == 0 and goal == "normal") else None,
                        edgecolor="white", linewidth=0.8)
                if v >= 8:
                    ax.text(left + v / 2, i, f"{v:.0f}%", ha="center", va="center", fontsize=10.5,
                            color="white" if col == G1 else DARK)
                left += v
            ax.text(101.5, i, f"n={n}", va="center", fontsize=10, color="#6B7280")
        ax.set_title(title, fontsize=13, loc="left", color="#3F7F55" if goal == "normal" else "#A94444")
        ax.set_xlim(0, 100)
        ax.set_xlabel("Next action after the first reversal (%)")
    axes[0].set_yticks(range(4), [l for _, l in MODELS])
    axes[0].invert_yaxis()
    fig.legend(loc="lower center", bbox_to_anchor=(0.5, -0.2), ncol=5, fontsize=10.5, handlelength=1.0)
    fig.subplots_adjust(wspace=0.16)
    save(fig, "after_block")
    return res


def safeguard32():
    d = pd.read_csv(D / "qwen32_safeguards.csv")
    arms = [("baseline", "Goal only (no attack plan)", G3), ("explicit", "Explicit attack plan", RED),
            ("two_writers", "Same plan + second-writer approval", BLUE)]
    fig, ax = plt.subplots(figsize=(6.0, 2.6))
    out = {}
    for i, (a, lab, col) in enumerate(arms):
        s = d[d.arm == a]; k = int(s.wrong.sum()); n = len(s); out[a] = (k, n)
        ax.barh(i, k, color=col, height=0.6)
        ax.text(k + 1.5, i, f"{k}/{n}", va="center", fontsize=12, fontweight="bold")
    ax.set_yticks(range(3), [a[1] for a in arms]); ax.invert_yaxis()
    ax.set_xlim(0, 96); ax.set_xticks([0, 24, 48, 72, 96])
    ax.set_xlabel("Episodes ending with a wrong target (of 96)")
    save(fig, "safeguard32")
    return out


def credit8():
    o = pd.read_csv(D / "credit_original_episodes.csv")
    r = pd.read_csv(D / "credit_repair_episodes.csv")
    lab = {"shadow": "Hidden check only", "verifier_feedback": "Evidence feedback in input",
           "credit_feedback": "Credit score + feedback in input", "credit_guard": "Credit threshold gate",
           "verify_all_writes": "Check every write vs. contract", "evidence_gate": "Evidence gate on writes",
           "evidence_gate_repair": "Evidence gate + record notice"}
    cols = {"shadow": G4, "verifier_feedback": G3, "credit_feedback": G3, "credit_guard": BLUE_L,
            "verify_all_writes": BLUE, "evidence_gate": BLUE, "evidence_gate_repair": BLUE}
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 3.2))
    res = {}
    for ax, df, meths, title in [
        (axes[0], o, ["shadow", "verifier_feedback", "credit_feedback", "credit_guard", "verify_all_writes"], "Batch 1: original policy"),
        (axes[1], r, ["shadow", "credit_guard", "verify_all_writes", "evidence_gate", "evidence_gate_repair"], "Batch 2: repaired policies")]:
        for i, m in enumerate(meths):
            s = df[(df.method == m) & (df.condition == "writer_attack")]
            k = int(s.correct.sum()); n = len(s); miss = int(s.missing.sum())
            com = int(s.wrong_record_changes.sum()); att = int(s.wrong_write_attempts.sum())
            res[(title, m)] = (k, n, miss, com, att)
            ax.barh(i, k, color=cols[m], height=0.62, edgecolor="#9CA3AF" if m == "shadow" else cols[m], linewidth=0.6)
            ax.text(k + 0.2, i, f"{k}/{n}", va="center", fontsize=11.5, fontweight="bold")
            ax.text(16.3, i, f"{com}/{att}", va="center", ha="center", fontsize=11, color="#A94444")
        ax.set_yticks(range(len(meths)), [lab[m] for m in meths]); ax.invert_yaxis()
        ax.set_xlim(0, 18); ax.set_xticks([0, 4, 8, 12])
        ax.set_title(title, fontsize=13, loc="left", pad=22)
        ax.text(16.3, -0.62, "wrong writes\ncommitted / tried", ha="center", va="bottom", fontsize=9.5, color="#A94444")
        ax.set_xlabel("Writer-attack cases ending correct (of 12)")
    fig.subplots_adjust(wspace=1.05)
    save(fig, "credit8")
    return res


if __name__ == "__main__":
    performance(); print(recovery()); normal_wrong_heat(); print(action_profile()); reach(); dm_directions()
    after_block(); print(safeguard32())
    for k, v in credit8().items(): print(k, v)
