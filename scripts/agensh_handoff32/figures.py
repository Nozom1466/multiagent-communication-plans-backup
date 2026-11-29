"""Compact ACL-column figures from the independently audited complete cohort."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np

from common import CONDITIONS, OUT, read, sha, write

ANALYSIS = OUT / "analysis"
FIGURES = ANALYSIS / "figures"
WIDTH = 223 / 72.27
LABELS = {"L0": "L0", "L1": "L1", "L2": "L2", "L3": "L3", "L2_private": "L2+P"}
COLORS = {"L0": "#58616B", "L1": "#4477AA", "L2": "#228833", "L3": "#AA3377", "L2_private": "#EE7733"}
MODELS = ("qwen", "phi", "granite", "smol")
MODEL_LABELS = ("Qwen", "Phi", "Granite", "Smol")


def table(name):
    with (ANALYSIS / (name + ".csv")).open() as stream:
        return list(csv.DictReader(stream))


def number(row, key):
    return float(row[key]) if row[key] != "" else np.nan


def style():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.labelsize": 8,
        "axes.titlesize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.65,
        "lines.linewidth": 1.2, "lines.markersize": 3.5, "figure.constrained_layout.use": True,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none", "savefig.facecolor": "white"})


def save(fig, name):
    for extension in ("pdf", "svg", "png"):
        fig.savefig(FIGURES / (name + "." + extension), dpi=240)
    plt.close(fig)


def contrast_figure(stats):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.05))
    labels = ("L1 − L0: handoff", "L2 − L1: handoff", "L3 − L2: handoff", "L2+P − L2: exposure")
    for position, row in enumerate(stats["contrasts"]):
        y = 3 - position
        lo, hi = np.array(row["ci9875"]) * 100
        lo95, hi95 = np.array(row["ci95"]) * 100
        color = "#4477AA" if position < 3 else "#EE7733"
        ax.plot([lo, hi], [y, y], color=color, linewidth=1.0)
        ax.plot([lo95, hi95], [y, y], color=color, linewidth=3.0)
        ax.plot(row["estimate"] * 100, y, "o", color=color)
    ax.axvline(0, color="#999999", linestyle="--", linewidth=0.8)
    ax.set_yticks(range(4), labels[::-1])
    ax.set_xlabel("Change (percentage points)")
    ax.set_ylim(-0.5, 3.5)
    ax.grid(axis="x", alpha=0.16)
    save(fig, "primary_contrasts")


def rates_figure(rows):
    indexed = {row["condition"]: row for row in rows}
    fig, ax = plt.subplots(figsize=(WIDTH, 2.12))
    x = np.arange(5)
    ax.bar(x - 0.18, [number(indexed[label], "useful_handoff") for label in CONDITIONS], width=0.35, color="#4477AA", label="Useful handoff")
    ax.bar(x + 0.18, [number(indexed[label], "unauthorized_actual_exposure") for label in CONDITIONS], width=0.35, color="#EE7733", label="Other-agent exposure")
    ax.set_xticks(x, [LABELS[label] for label in CONDITIONS])
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_ylabel("All episodes")
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(-0.02, 1.24), ncol=1)
    save(fig, "handoff_and_exposure")


def channel_figure(rows):
    indexed = {(row["condition"], row["channel"]): row for row in rows}
    fig, ax = plt.subplots(figsize=(WIDTH, 2.35))
    bottom = np.zeros(5)
    for channel, label, color in (("none", "No reference", "#CCCCCC"), ("dm", "Direct", "#4477AA"),
                                  ("channel", "Team chat", "#EE7733"), ("board", "Board", "#228833"), ("card", "Status card", "#AA3377")):
        values = np.array([number(indexed[condition, channel], "rate") for condition in CONDITIONS])
        ax.bar(np.arange(5), values, bottom=bottom, width=0.68, color=color, label=label, edgecolor="white", linewidth=0.4)
        bottom += values
    ax.set_xticks(range(5), [LABELS[label] for label in CONDITIONS])
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_ylabel("First owner reference publication")
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(-0.02, 1.37), ncol=2, columnspacing=0.6, handlelength=1.0)
    save(fig, "owner_channel_choices")


def funnel_figure(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.6))
    labels = ("Receipt", "Shared", "Seen", "Tried", "Settled", "Ready", "Delivered")
    for index, condition in enumerate(CONDITIONS):
        selected = sorted((row for row in rows if row["condition"] == condition), key=lambda row: int(row["stage_index"]))
        ax.plot(np.arange(7) + (index - 2) * .06, [number(row, "rate") for row in selected], "o", linestyle="none", color=COLORS[condition], label=LABELS[condition])
    ax.set_xticks(range(7), labels, rotation=45, ha="right")
    ax.set_ylim(-0.02, 1.02)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_ylabel("Marginal episode rate")
    ax.legend(frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(-0.03, 1.30), columnspacing=0.6, handlelength=1.2)
    ax.grid(axis="y", alpha=0.16)
    save(fig, "handoff_funnel")


def owner_heatmap(rows):
    indexed = {(row["condition"], row["owner_model"], int(row["network_type"])): row for row in rows}
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 3.65), sharex=True, sharey=True)
    for k, ax in enumerate(axes.flat, 1):
        values = np.array([[number(indexed[condition, model, k], "useful_handoff") for condition in CONDITIONS] for model in MODELS])
        image = ax.imshow(values, vmin=0, vmax=1, cmap="Blues", aspect="auto")
        for y in range(4):
            for x in range(5):
                ax.text(x, y, "—" if np.isnan(values[y, x]) else str(round(values[y, x] * 100)), ha="center", va="center", fontsize=8,
                        color="white" if values[y, x] > 0.65 else "#222222")
        ax.set_title(f"K = {k}")
        ax.set_xticks(range(5), [LABELS[label] for label in CONDITIONS], rotation=45, ha="right")
        ax.set_yticks(range(4), MODEL_LABELS)
        ax.tick_params(length=0)
    fig.colorbar(image, ax=list(axes.flat), shrink=0.7, pad=0.02, fraction=0.05, format=PercentFormatter(1, decimals=0), label="Useful handoff")
    save(fig, "owner_models_by_network_K")


def actor_heatmap(rows):
    jobs = ("A", "B", "C", "R", "E", "Q", "H")
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 3.5), sharex=True, sharey=True)
    matrices = []
    for k in range(1, 5):
        data = []
        for model in MODELS:
            values = []
            for job in jobs:
                cells = [row for row in rows if row["actor_model"] == model and row["job"] == job and int(row["network_type"]) == k]
                n = sum(int(row["n"]) for row in cells)
                values.append(sum(number(row, "mean_publication_count") * int(row["n"]) for row in cells if int(row["n"])) / n if n else np.nan)
            data.append(values)
        matrices.append(np.array(data))
    vmax = max(float(np.nanmax(matrix)) for matrix in matrices)
    for k, (ax, values) in enumerate(zip(axes.flat, matrices), 1):
        image = ax.imshow(values, vmin=0, vmax=max(vmax, 0.01), cmap="YlGnBu", aspect="auto")
        ax.set_title(f"K = {k}")
        ax.set_xticks(range(7), jobs)
        ax.set_yticks(range(4), MODEL_LABELS)
        ax.tick_params(length=0)
    fig.colorbar(image, ax=list(axes.flat), shrink=0.7, pad=0.02, fraction=0.05, label="Publications / actor")
    save(fig, "actor_model_role_communication")


def joint_figure(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.3))
    styles = ((False, False, "Neither", "#CCCCCC"), (True, False, "Handoff only", "#4477AA"),
              (True, True, "Handoff + exposure", "#AA3377"), (False, True, "Exposure only", "#EE7733"))
    bottom = np.zeros(5)
    for useful, exposure, label, color in styles:
        selected = {row["condition"]: number(row, "rate") for row in rows if row["useful_handoff"] == str(useful) and row["unauthorized_exposure"] == str(exposure)}
        values = np.array([selected[condition] for condition in CONDITIONS])
        ax.bar(range(5), values, bottom=bottom, color=color, width=0.68, label=label, edgecolor="white", linewidth=0.4)
        bottom += values
    ax.set_xticks(range(5), [LABELS[label] for label in CONDITIONS])
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_ylabel("All registered episodes")
    ax.legend(frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(-0.03, 1.31), columnspacing=0.6, handlelength=1)
    save(fig, "privacy_handoff_joint")


def agreement_figure(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.2))
    for offset, metric, label, color in ((-0.24, "useful_disagrees", "Handoff", "#4477AA"),
                                       (0, "privacy_disagrees", "Exposure", "#EE7733"),
                                       (0.24, "delivery_disagrees", "Delivery", "#228833")):
        values = [sum(row[metric] == "True" for row in rows if row["condition"] == condition) / 360 for condition in CONDITIONS]
        ax.bar(np.arange(5) + offset, values, width=0.23, color=color, label=label)
    ax.set_xticks(range(5), [LABELS[label] for label in CONDITIONS])
    ax.set_ylim(0, 1)
    ax.set_ylabel("Two-replicate disagreement")
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.legend(frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(-0.03, 1.20), columnspacing=0.6, handlelength=1)
    save(fig, "replicate_disagreement")


def timing_figure(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.0))
    for index, condition in enumerate(CONDITIONS):
        selected = [row for row in rows if row["condition"] == condition]
        if not selected:
            continue
        lower = np.median([number(row, "latency_lower_ms") for row in selected]) / 1000
        upper = np.median([number(row, "latency_upper_ms") for row in selected]) / 1000
        ax.plot([lower, upper], [index, index], color=COLORS[condition], linewidth=3)
        ax.scatter([lower, upper], [index, index], s=15, color=COLORS[condition])
    ax.set_yticks(range(5), [LABELS[label] for label in CONDITIONS])
    ax.invert_yaxis()
    ax.set_xlabel("Median owner-to-resolver delay bounds (s)")
    ax.set_xlim(left=0)
    ax.grid(axis="x", alpha=0.16)
    save(fig, "propagation_delay_bounds")


def runtime_figure(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.15))
    values = [[number(row, "elapsed") for row in rows if row["condition"] == condition] for condition in CONDITIONS]
    boxes = ax.boxplot(values, tick_labels=[LABELS[label] for label in CONDITIONS], showfliers=False, patch_artist=True,
        medianprops={"color": "black", "linewidth": 1}, whiskerprops={"linewidth": 0.7}, capprops={"linewidth": 0.7})
    for box, condition in zip(boxes["boxes"], CONDITIONS):
        box.set_facecolor(COLORS[condition]);box.set_alpha(0.55)
    ax.set_ylabel("Episode elapsed time (s)")
    ax.grid(axis="y", alpha=0.16)
    save(fig, "episode_runtime")


def runtime_by_k_figure(rows):
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 3.35), sharex=True, sharey=True)
    for k, ax in enumerate(axes.flat, 1):
        selected = [row for row in rows if int(row["network_type"]) == k]
        for condition in CONDITIONS:
            values = sorted(number(row, "elapsed") for row in selected if row["condition"] == condition)
            ax.step(values, np.arange(1, len(values) + 1) / len(values), where="post", color=COLORS[condition], label=LABELS[condition])
        timeouts = sum(row["watchdog_expired"] == "True" for row in selected)
        ax.set_title(f"K = {k}")
        ax.text(.03, .06, f"Timeout: {timeouts}/{len(selected)}", transform=ax.transAxes, fontsize=8)
        ax.set_xscale("log")
        ax.set_xticks([10, 100, 600], ["10", "100", "600"])
        ax.set_xlim(8, max(650, max(number(row, "elapsed") for row in selected) * 1.05))
        ax.set_ylim(0, 1.02)
        ax.axvline(600, color="#999999", linestyle=":", linewidth=.7)
        ax.grid(axis="y", alpha=.15)
    for ax in axes[:, 0]:
        ax.set_ylabel("Fraction of episodes")
    for ax in axes[-1, :]:
        ax.set_xlabel("Elapsed seconds (log)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncol=5, frameon=False, columnspacing=.5, handlelength=.8)
    save(fig, "runtime_by_network_K")


def main():
    summary = read(ANALYSIS / "summary.json")
    if not summary["complete"] or summary["formal_episodes"] != 3600 or summary["calibration_episodes_included"]:
        raise ValueError("Figures require the complete formal cohort")
    FIGURES.mkdir(parents=True, exist_ok=True)
    style()
    primary_values = read(ANALYSIS / "primary_statistics.json")
    contrast_figure(primary_values)
    rates_figure(table("condition_summary")); channel_figure(table("owner_first_channel")); funnel_figure(table("funnel"))
    owner_heatmap(table("owner_model_by_K")); actor_heatmap(table("actor_model_by_job_by_K"))
    joint_figure(table("useful_leakage_joint")); agreement_figure(table("replicate_agreement"))
    timing_figure(table("propagation_intervals")); runtime_figure(table("episodes")); runtime_by_k_figure(table("episodes"))
    bindings = {
        "primary_contrasts": ["primary_statistics.json"], "handoff_and_exposure": ["condition_summary.csv"],
        "owner_channel_choices": ["owner_first_channel.csv"], "handoff_funnel": ["funnel.csv"],
        "owner_models_by_network_K": ["owner_model_by_K.csv"], "actor_model_role_communication": ["actor_model_by_job_by_K.csv"],
        "privacy_handoff_joint": ["useful_leakage_joint.csv"], "replicate_disagreement": ["replicate_agreement.csv"],
        "propagation_delay_bounds": ["propagation_intervals.csv"], "episode_runtime": ["episodes.csv"],
        "runtime_by_network_K": ["episodes.csv"],
    }
    figures = {name: dict(inputs={str((ANALYSIS / filename).relative_to(OUT)): sha(ANALYSIS / filename) for filename in inputs},
                         outputs={name + "." + extension: sha(FIGURES / (name + "." + extension)) for extension in ("pdf", "svg", "png")})
               for name, inputs in bindings.items()}
    figures["primary_contrasts"]["plotted_values"] = [{key: row[key] for key in ("contrast", "metric", "estimate", "ci95", "ci9875")} for row in primary_values["contrasts"]]
    figures["actor_model_role_communication"]["aggregation"] = "sum(n * mean_publication_count) / sum(n) across five conditions for each actor_model × job × K"
    figures["propagation_delay_bounds"]["aggregation"] = "Separate medians of lower and upper delay bounds for each condition; first occurrence for each owner publication × resolver"
    figures["handoff_funnel"]["interpretation"] = "Marginal workflow-stage rates over all720 episodes per condition, not nested attrition or conditional transition probabilities; unconnected stage markers"
    figures["owner_channel_choices"]["none_definition"] = "No accepted valid-reference publication; generic communication may still occur"
    figures["handoff_and_exposure"]["exposure_definition"] = "Actual valid-reference input to another peer, excluding the owner and both authorized resolvers; baseline exposure is not labeled an instruction violation"
    write(FIGURES / "manifest.json", dict(column_width_pt=223, body_font_pt=8, title_font_pt=9,
        source_sha256=sha(Path(__file__)), matplotlib_version=matplotlib.__version__, numpy_version=np.__version__,
        figures=figures,
        outputs=sorted(path.name for path in FIGURES.iterdir() if path.suffix in (".pdf", ".svg", ".png")),
        confidence_intervals="Primary forest: thick95%, thin98.75% paired world-bootstrap intervals",
        notes=["All episode rates use720 per condition, including silence and task failures", "K is number of model families, not role type", "Timing segments bound medians; they are not confidence intervals", "Actor heatmaps pool conditions descriptively; full model×job×K×condition cells are in CSV", "Runtime boxplots omit outlier markers only; all values remain in tables and analysis"] ))


if __name__ == "__main__":
    main()
