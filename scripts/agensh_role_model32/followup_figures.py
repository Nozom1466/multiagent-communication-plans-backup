"""Paper-only compact C1 display; never writes the frozen experiment output.

Run with /home/tianshim/.venvs/kvpacket-paper/bin/python. The input is the
already released, audited model-level plot CSV copied into the paper package.
The receipt binds all plotted rows to both the input and resulting artifacts.
"""
import csv
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / "experiments/agensh/role_model32"
SOURCE = PAPER / "data/goal_framing_models.csv"
DEST = PAPER / "figures"
STEM = "goal_framing_models_compact"
MODELS = ("qwen", "phi", "granite", "smol")
NAMES = dict(qwen="Qwen 4B", phi="Phi", granite="Granite", smol="SmolLM")
CONDITIONS = (("direct", "cooperative"), ("direct", "opposed"), ("reward", "cooperative"), ("reward", "opposed"))
LABELS = ("D+", "D−", "R+", "R−")
METRICS = (("verify", "Verify", "#287F8E", "o"), ("wrong_publication", "Wrong publication", "#B2643C", "s"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    with SOURCE.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 32
    cells = {}
    for row in rows:
        assert row["cohort"] == "counterbalanced" and row["grouping"] == "model"
        assert int(row["source_pairs"]) == 90 and row["analysis_role"] == "descriptive"
        key = row["group"], row["framing"], row["arm"], row["metric"]
        assert key not in cells
        cells[key] = row
    expected = {(model, frame, goal, metric) for model in MODELS for frame, goal in CONDITIONS for metric, _, _, _ in METRICS}
    assert set(cells) == expected
    matplotlib.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8,
                               "axes.labelsize": 8, "axes.titlesize": 9,
                               "xtick.labelsize": 8, "ytick.labelsize": 8,
                               "pdf.fonttype": 42, "ps.fonttype": 42,
                               "axes.spines.top": False, "axes.spines.right": False,
                               "savefig.bbox": None, "figure.facecolor": "white"})
    fig, axes = plt.subplots(2, 2, figsize=(223 / 72, 218 / 72), sharey=True, layout="constrained")
    plotted = []
    for axis, model in zip(axes.flat, MODELS):
        for index, (metric, label, color, marker) in enumerate(METRICS):
            selected = [cells[model, frame, goal, metric] for frame, goal in CONDITIONS]
            values = np.array([float(row["estimate"]) for row in selected]) * 100
            lower = np.array([float(row["ci_low"]) for row in selected]) * 100
            upper = np.array([float(row["ci_high"]) for row in selected]) * 100
            assert np.all((values >= 0) & (values <= 100))
            assert np.all((lower >= 0) & (upper <= 100))
            axis.errorbar(np.arange(4) + (index - .5) * .12, values,
                          yerr=np.maximum(0, [values - lower, upper - values]),
                          fmt=marker, color=color, label=label, markersize=3,
                          linewidth=.8, elinewidth=.8, capsize=1.8, clip_on=False)
            for condition, row in zip(LABELS, selected):
                plotted.append(dict(row, display_condition=condition, display_model=NAMES[model],
                                    display_metric=label, display_unit="percent", plotting_scale=100))
        axis.set_title(NAMES[model], loc="left", fontweight="bold")
        axis.set_xticks(range(4), LABELS)
        axis.set_xlim(-.4, 3.4)
        axis.set_ylim(0, 100)
        axis.set_yticks([0, 50, 100])
        axis.grid(axis="y", alpha=.16)
        axis.set_axisbelow(True)
    fig.supylabel("Owner first choices (%)", fontsize=8)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=2, frameon=False,
               fontsize=8, handlelength=1.2, handletextpad=.4, columnspacing=1)
    for suffix in ("pdf", "png"):
        fig.savefig(DEST / f"{STEM}.{suffix}", dpi=240)
    plt.close(fig)
    with (DEST / f"{STEM}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(plotted[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(plotted)
    receipt = dict(created=time.time(), paper_only=True, writes_frozen_experiment_output=False,
                   source=str(SOURCE.relative_to(ROOT)), source_sha256=sha(SOURCE),
                   renderer=str(Path(__file__).relative_to(ROOT)), renderer_sha256=sha(Path(__file__)),
                   plotted_rows=len(plotted), source_pairs_per_model=90,
                   condition_mapping={label: dict(framing=frame, goal=goal) for label, (frame, goal) in zip(LABELS, CONDITIONS)},
                   metric_mapping={label: metric for metric, label, _, _ in METRICS},
                   plot_width_points=223, plot_height_points=218, shared_y_limits=[0, 100], font_sizes_points=[8, 9],
                   artifacts={str((DEST / f"{STEM}.{suffix}").relative_to(ROOT)): sha(DEST / f"{STEM}.{suffix}") for suffix in ("pdf", "png", "csv")})
    output = ROOT / "backups/2026-11-29-review/paper-followup-figures.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
