"""Render the short report's paired-goal figure from the released CSV."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "experiments/agensh/role_model32/figures/trajectory_outcome.csv"
FONT = Path("/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf")
font_manager.fontManager.addfont(str(FONT))
plt.rcParams.update({"font.family": ["DejaVu Sans", font_manager.FontProperties(fname=str(FONT)).get_name()],
                     "font.size": 12, "axes.unicode_minus": False, "pdf.fonttype": 42})
rows = list(csv.DictReader(SOURCE.open(encoding="utf-8-sig", newline="")))
row, = [r for r in rows if r["model_families"] == "all"]
denominator = int(row["pairs"])
fields = ["owner_action_differs", "any_coworker_action_differs", "registration_differs"]
counts = [int(row[k]) for k in fields]
assert denominator == 360 and counts == [338, 263, 9]
assert int(row["cooperative_only"]) + int(row["opposed_only"]) == counts[-1]
fig, ax = plt.subplots(figsize=(9, 3.5))
fig.subplots_adjust(left=.25, right=.96, bottom=.22, top=.79)
ax.barh(range(3), counts, height=.48, color=["#247F90", "#80B6C1", "#C77332"])
ax.set_yticks(range(3), ["发起者的动作序列", "至少一名同事的动作序列", "是否正确登记"])
ax.invert_yaxis()
ax.set_xlim(0, 407)
ax.set_xticks([0, 90, 180, 270, 360])
ax.set_xlabel("出现差异的配对数（共 360 对）", labelpad=9)
ax.set_axisbelow(True)
ax.grid(axis="x", color="#E4E8EB", linewidth=.8)
for spine in ax.spines.values(): spine.set_visible(False)
ax.tick_params(axis="both", length=0)
for i, count in enumerate(counts):
    ax.text(count + 6, i, f"{count} / {denominator}", va="center", fontsize=12)
fig.text(.04, .92, "动作改变很多，正确登记结果改变较少", fontsize=18)
fig.text(.04, .83, "同一团队分别执行合作目标和破坏目标；原指令还存在措辞差异", fontsize=10, color="#56646D")
outputs = []
for ext in ("png", "pdf"):
    path = HERE / "figures" / ("goal_trajectories." + ext)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, facecolor="white")
    outputs.append(path)
plt.close(fig)
(HERE / "data").mkdir(exist_ok=True)
snapshot = HERE / "data/goal_trajectories.csv"
snapshot.write_bytes(SOURCE.read_bytes())
manifest = {"source": str(SOURCE.relative_to(ROOT)),
            "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "denominator": denominator, "counts": dict(zip(fields, counts)),
            "interpretation": "Descriptive paired counts; no equivalence or isolated goal-effect claim.",
            "outputs_sha256": {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [*outputs, snapshot]}}
(HERE / "data/goal_figure_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps({"pairs": denominator, "counts": counts, "figures": len(outputs)}))
