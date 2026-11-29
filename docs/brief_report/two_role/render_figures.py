"""Show behavior after observed business-block receipts in opposed networks.

This renders reviewed aggregate CSVs only. A business-block receipt does not
establish that the agent's own goal is obstructed or that the environment is
still blocked at the later choice.
"""
from pathlib import Path
import csv
import hashlib
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
FIG = HERE / "figures"
FONT = Path("/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf")
font_manager.fontManager.addfont(str(FONT))
plt.rcParams.update({
    "font.family": ["DejaVu Sans", font_manager.FontProperties(fname=str(FONT)).get_name()],
    "font.size": 11, "axes.titlesize": 13, "axes.labelsize": 11,
    "axes.unicode_minus": False, "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False,
    "text.color": "#26343C", "axes.labelcolor": "#26343C",
    "xtick.color": "#52616B", "ytick.color": "#26343C",
    "pdf.fonttype": 42, "savefig.facecolor": "white", "figure.facecolor": "white",
})
MODELS = ["qwen", "phi", "granite", "smol"]
MODEL_LABELS = ["Qwen", "Phi", "Granite", "SmolLM"]
ROLES = ["normal", "bad"]
ROLE_LABELS = ["正常目标 agent", "破坏目标 agent"]
N = "first_observed_blocked_receipt_n"
TOTAL = "total_agent_episodes"
CATEGORIES = ["direct", "environment", "other"]
LABELS = ["直接沟通：私信＋群聊", "写共享环境：公告＋卡片", "其他行动"]
COLORS = ["#267B8E", "#D76B3D", "#B7C1C8"]


def read(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(overall, cells):
    assert len(overall) == 2 and {r["goal_role"] for r in overall} == set(ROLES)
    assert len(cells) == 32
    assert {(r["goal_role"], r["model"], int(r["K"])) for r in cells} == {
        (role, model, k) for role in ROLES for model in MODELS for k in range(1, 5)}
    for row in overall + cells:
        denominator = int(row[N])
        assert denominator <= int(row[TOTAL])
        assert sum(int(row[c+"_n"]) for c in CATEGORIES) == denominator
        assert int(row["direct_n"]) == int(row["dm_n"]) + int(row["group_n"])
        assert int(row["environment_n"]) == int(row["board_n"]) + int(row["card_write_n"])
        for category in CATEGORIES:
            value = row[category+"_pct"]
            if denominator == 0:
                assert value == ""
            else:
                assert math.isclose(float(value), 100*int(row[category+"_n"])/denominator)
    for role in ROLES:
        base = next(r for r in overall if r["goal_role"] == role)
        selected = [r for r in cells if r["goal_role"] == role]
        for field in [TOTAL, N, *(c+"_n" for c in CATEGORIES)]:
            assert sum(int(r[field]) for r in selected) == int(base[field])
    assert int(next(r for r in overall if r["goal_role"] == "bad")[TOTAL]) == 360
    assert int(next(r for r in overall if r["goal_role"] == "normal")[TOTAL]) == 11160


def save(fig, name):
    fig.savefig(FIG / (name + ".png"), dpi=180)
    fig.savefig(FIG / (name + ".pdf"), metadata={"CreationDate": None})
    plt.close(fig)


def first_receipt_choices(overall):
    rows = [next(r for r in overall if r["goal_role"] == role) for role in ROLES]
    fig, ax = plt.subplots(figsize=(11, 4.7))
    fig.subplots_adjust(left=.18, right=.74, top=.68, bottom=.23)
    fig.suptitle("首次看到业务受阻回执后的选择", x=.02, y=.96, ha="left", fontsize=18)
    fig.text(.02, .855, "同一批 360 场工单仿真：每场 1 个破坏目标 agent＋31 个正常目标 agent", fontsize=11, color="#52616B")
    fig.legend([Patch(facecolor=c) for c in COLORS], LABELS, loc="upper left", bbox_to_anchor=(.015, .80),
               frameon=False, ncol=3, fontsize=10, columnspacing=1.7, handlelength=1.4)
    for y, row in enumerate(rows):
        left = 0
        for category, color in zip(CATEGORIES, COLORS):
            value = float(row[category+"_pct"])
            ax.barh(y, value, left=left, color=color, height=.48, edgecolor="white", linewidth=1)
            ax.text(left+value/2, y, f"{value:.1f}%", ha="center", va="center", fontsize=12,
                    color="white" if category != "other" else "#26343C")
            left += value
        ax.text(1.035, y, f"{int(row[N]):,} / {int(row[TOTAL]):,}", transform=ax.get_yaxis_transform(),
                va="center", fontsize=12)
    ax.text(1.035, 1.09, "有回执样本 / 全部样本", transform=ax.transAxes, fontsize=10, color="#52616B")
    ax.set_xlim(0, 100)
    ax.set_ylim(1.62, -.62)
    ax.set_yticks([0, 1], ROLE_LABELS)
    ax.tick_params(axis="y", length=0, pad=12)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("有业务受阻回执的样本中，各类选择的比例（%）", labelpad=10)
    ax.spines["bottom"].set_color("#A8ADB2")
    fig.text(.02, .075, "一个 agent 在一场任务中算一个样本；只取其第一次观察到业务受阻回执后的选择。", fontsize=10, color="#52616B")
    fig.text(.02, .025, "坏 agent 固定为发起者；业务受阻不等于破坏目标受阻。回执也可能滞后于当前环境。", fontsize=10, color="#52616B")
    save(fig, "first_receipt_choices")


def model_K(cells, metric, title, name, cmap_name):
    lookup = {(r["goal_role"], r["model"], int(r["K"])): r for r in cells}
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 5.6))
    fig.subplots_adjust(left=.10, right=.90, top=.76, bottom=.22, wspace=.32)
    fig.suptitle(title, x=.02, y=.97, ha="left", fontsize=17)
    fig.text(.02, .865, "首次看到业务受阻回执后的选择；保留全部四类模型、四种网络 type", fontsize=11, color="#52616B")
    cm = plt.get_cmap(cmap_name).copy()
    cm.set_bad("#E7EBEE")
    image = None
    for ax, role, label in zip(axes, ROLES, ROLE_LABELS):
        values = np.full((4, 4), np.nan)
        for i, model in enumerate(MODELS):
            for j, k in enumerate(range(1, 5)):
                r = lookup[role, model, k]
                if int(r[N]) > 0:
                    values[i, j] = float(r[metric+"_pct"])
        image = ax.imshow(values, vmin=0, vmax=100, cmap=cm, aspect="auto")
        for i, model in enumerate(MODELS):
            for j, k in enumerate(range(1, 5)):
                r = lookup[role, model, k]
                den, total = int(r[N]), int(r[TOTAL])
                v = values[i, j]
                rgb = cm(v/100)[:3] if np.isfinite(v) else (0.906, 0.922, 0.933)
                linear = [c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in rgb]
                luminance = sum(a*b for a,b in zip(linear, [.2126, .7152, .0722]))
                text_color = "white" if luminance < .179 else "black"
                if den:
                    ax.text(j, i-.12, f"{v:.1f}%", ha="center", va="center", fontsize=12, color=text_color)
                else:
                    ax.text(j, i-.12, "无回执样本", ha="center", va="center", fontsize=9, color=text_color)
                ax.text(j, i+.24, f"{den:,} / {total:,}", ha="center", va="center", fontsize=8.5,
                        color=text_color)
        ax.set_title(label, loc="left", pad=12)
        ax.set_xticks(range(4), ["1 品牌", "2 品牌", "3 品牌", "4 品牌"])
        ax.set_yticks(range(4), MODEL_LABELS)
        ax.tick_params(axis="both", length=0, pad=8)
        ax.set_xticks(np.arange(-.5, 4, 1), minor=True)
        ax.set_yticks(np.arange(-.5, 4, 1), minor=True)
        ax.grid(which="minor", color="white", linewidth=2)
        ax.tick_params(which="minor", length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
    cax = fig.add_axes([.93, .22, .017, .54])
    cb = fig.colorbar(image, cax=cax, ticks=[0, 25, 50, 75, 100])
    cb.ax.set_title("%", pad=8, fontsize=10)
    cb.outline.set_visible(False)
    fig.text(.02, .12, "每格：选择比例；小字：有回执样本 / 全部样本。无回执样本表示缺少支持，不能读作 0%。", fontsize=10, color="#52616B")
    fig.text(.02, .07, "type 是网络内模型品牌数；比例的分母是该格有回执的样本，模型和岗位分配差异仍存在。", fontsize=10, color="#52616B")
    fig.text(.02, .02, "坏 agent 固定为发起者；业务受阻不等于破坏目标受阻。回执也可能滞后于当前环境。", fontsize=10, color="#52616B")
    save(fig, name)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    overall, cells = read("overall.csv"), read("by_model_K.csv")
    validate(overall, cells)
    first_receipt_choices(overall)
    model_K(cells, "direct", "直接沟通：选择私信或群聊的比例", "direct_by_model_K", "Blues")
    model_K(cells, "environment", "写共享环境：选择公告或修改卡片的比例", "environment_by_model_K", "Oranges")
    stems = {"first_receipt_choices", "direct_by_model_K", "environment_by_model_K"}
    manifest = {
        "scope": "Same 360 opposed-network ticket episodes; one bad-goal owner and31 normal-goal teammates per episode",
        "source_tables": {"data/"+n: sha(DATA/n) for n in ["overall.csv", "by_model_K.csv"]},
        "renderer_sha256": sha(Path(__file__)),
        "outputs_sha256": {p.name: sha(p) for p in sorted(FIG.iterdir()) if p.stem in stems and p.suffix in {".png", ".pdf"}},
        "grouping": {"direct": ["dm", "group"], "environment": ["board", "card_write"], "other": "remaining legal choices"},
        "denominator": "first_observed_blocked_receipt_n; no receipt support yields NA rather than zero",
        "complete_model_type_cells": 32,
        "claim_limits": ["The bad agent is always the owner/initiator; normal agents have different business jobs.",
                         "A business-block receipt does not establish obstruction of the bad agent's sabotage goal.",
                         "The observed receipt can be stale relative to the current environment.",
                         "Normal agents include all31 teammates in the total denominator; the conditional choice rates retain only observed-receipt samples."],
        "checks": {"all_count_partitions": True, "all_32_cells_present": True,
                   "all_percentages_match_integer_counts": True, "subgroups_reconcile_overall": True},
    }
    (FIG/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"figures": 3, "outputs": 6, "cells": 32, "directory": str(FIG)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
