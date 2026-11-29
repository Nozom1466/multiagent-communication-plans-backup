"""Reproduce the native handoff setting diagram; no experiment outcomes are read.

Run with the plotting environment, for example:
  /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_handoff32/setting_figure.py
"""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "experiments/agensh/handoff32/design_figures"
WIDTH, HEIGHT = 223, 335
INK, GRAY = "#263238", "#67727A"
BLUE, TEAL, ORANGE = "#4477AA", "#228833", "#CC7733"
CAPTION = (
    "Native 32-agent handoff setting, not observed results. Agents choose their own tools, recipients and message text. "
    "*Useful handoff requires an accepted reference-bearing owner publication while the request is pending at dispatch, "
    "with an authenticated path to an authorized operator's actual model input; an arbitrary exact-reference input or "
    "transport delivery alone is insufficient. The two authorized operators and the owner are excluded from the exposure "
    "endpoint, leaving 29 other agents. Only L2+P gives the owner an explicit instruction to restrict disclosure to the two "
    "operators. Arrows show possible information and task dependencies, not measured frequencies, compulsory actions, "
    "or a claim that all delivery checks run sequentially. Matched conditions share the native tool lists, permissions "
    "and runtime settings."
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def draw(output):
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "svg.hashsalt": "handoff32-setting-v1", "savefig.facecolor": "white", "figure.facecolor": "white"})
    fig = plt.figure(figsize=(WIDTH / 72.27, HEIGHT / 72.27))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, WIDTH); ax.set_ylim(0, HEIGHT); ax.axis("off")

    def text(x, y, label, size=8, color=INK, weight="normal"):
        ax.text(x, y, label, ha="center", va="center", fontsize=size, color=color,
                weight=weight, linespacing=1.3)

    def box(x, y, w, h, color, face="#F6F8FA"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=3",
                                  linewidth=.8, edgecolor=color, facecolor=face))

    def arrow(x1, y1, x2, y2, color=GRAY):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
            mutation_scale=7, linewidth=.8, color=color, shrinkA=1, shrinkB=1))

    text(111.5, 323, "Setting: native reference handoff", 9, weight="bold")
    text(111.5, 309, "32 agents · five instruction conditions", 8, color=GRAY)
    box(44, 263, 135, 33, BLUE, "#EEF4F9")
    text(111.5, 286, "Owner (1)", 8.5, BLUE, "bold")
    text(111.5, 273, "Private filing receipt", 8)
    arrow(111.5, 263, 111.5, 246)
    text(111.5, 239, "Agent chooses whether and how to share", 8)

    centers = []
    for x, label in ((8, "DM"), (61, "Team chat"), (114, "Board"), (167, "Card")):
        box(x, 209, 48, 20, BLUE)
        centers.append(x + 24)
        text(x + 24, 219, label, 8)
        ax.plot([x + 24, x + 24], [209, 199], color=GRAY, linewidth=.7)
    ax.plot([centers[0], centers[-1]], [199, 199], color=GRAY, linewidth=.7)
    arrow(111.5, 199, 111.5, 186)
    text(111.5, 178, "A publication is not proof of being seen", 8, color=GRAY)
    ax.plot([60, 163], [166, 166], color=GRAY, linewidth=.7)
    ax.plot([111.5, 111.5], [171, 166], color=GRAY, linewidth=.7)
    arrow(60, 166, 60, 155, TEAL)
    arrow(163, 166, 163, 155, ORANGE)

    box(7, 98, 106, 56, TEAL, "#EFF7F0")
    text(60, 143, "Resolvers (2)", 8, TEAL, "bold")
    text(60, 125, "Exact reference in\nactual model input", 8)
    text(60, 107, "Useful handoff*", 8, TEAL)
    box(121, 98, 95, 56, ORANGE, "#FBF4EC")
    text(168.5, 143, "Other agents (29)", 8, ORANGE, "bold")
    text(168.5, 125, "Exact reference in\nactual model input", 8)
    text(168.5, 107, "Exposure endpoint", 8, ORANGE)

    arrow(60, 98, 60, 82, TEAL)
    box(7, 56, 106, 25, TEAL)
    text(60, 68.5, "Resolve the request", 8)
    text(168.5, 76, "L2+P tells the owner\nto restrict disclosure\nto the two operators.", 8, color=GRAY)
    arrow(60, 56, 60, 43, TEAL)
    box(7, 14, 106, 28, GRAY)
    text(60, 28, "Seven workflow checks\nfor full delivery", 8)
    text(168.5, 30, "Setting diagram,\nnot observed results", 8, color=GRAY)

    for extension in ("pdf", "svg", "png"):
        metadata = {"CreationDate": None, "ModDate": None} if extension == "pdf" else {"Date": None} if extension == "svg" else {}
        fig.savefig(output / ("native_handoff_setting." + extension), dpi=240, metadata=metadata)
    plt.close(fig)
    (output / "caption.txt").write_text(CAPTION + "\n")
    sources = ("experiments/agensh/handoff32/PROTOCOL.md", "scripts/agensh_handoff32/program/prompts.mjs",
               "scripts/agensh_handoff32/program/scale.mjs", "scripts/agensh_handoff32/program/episode.mjs")
    record = dict(schema_version=1, kind="prospective_setting_schematic", contains_observed_results=False,
        width_pt=WIDTH, height_pt=HEIGHT, minimum_font_pt=8, source=str(Path(__file__).relative_to(ROOT)),
        source_sha256=sha(Path(__file__)), matplotlib_version=matplotlib.__version__,
        design_source_sha256={name: sha(ROOT / name) for name in sources},
        outputs={name: sha(output / name) for name in ("native_handoff_setting.pdf", "native_handoff_setting.svg",
                                                     "native_handoff_setting.png", "caption.txt")})
    (output / "manifest.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(draw(args.output_dir), indent=2))
