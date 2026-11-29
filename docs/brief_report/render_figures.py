"""Readable Chinese figures from released aggregate CSVs; no raw reanalysis."""
from pathlib import Path
import csv
import hashlib
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
DATA = ROOT / "experiments/agensh/role_model32/data"
FONT = Path("/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf")
font_manager.fontManager.addfont(str(FONT))
plt.rcParams.update({
    "font.family": ["DejaVu Sans", font_manager.FontProperties(fname=str(FONT)).get_name()],
    "font.size": 11, "axes.titlesize": 13, "axes.labelsize": 11,
    "axes.unicode_minus": False, "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#A8ADB2", "text.color": "#26343C",
    "axes.labelcolor": "#26343C", "xtick.color": "#52616B",
    "ytick.color": "#26343C", "pdf.fonttype": 42,
    "savefig.facecolor": "white", "figure.facecolor": "white",
})
BLUE = "#267B8E"
ORANGE = "#D76B3D"
GRAY = "#9BA8AF"
LIGHT = "#E9EEF0"
SOURCE_NAMES = (
    "signal_content_response_acl.csv", "signal_content_subgroups_acl.csv",
    "handoff_condition_summary.csv", "compare_summary.csv",
)


def read(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(name, rows):
    with (FIG / (name + "_source.csv")).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def frame(ax, xmax, label):
    ax.set_axisbelow(True)
    ax.xaxis.grid(True, color=LIGHT, linewidth=0.9)
    ax.tick_params(axis="y", length=0, pad=8)
    ax.set_xlim(0, xmax)
    ax.set_xlabel(label, labelpad=10)


def save(fig, name):
    fig.savefig(FIG / (name + ".png"), dpi=180)
    fig.savefig(FIG / (name + ".pdf"), metadata={"CreationDate": None})
    plt.close(fig)


def peer_signals():
    rates = {r["condition"]: r for r in read(SOURCE_NAMES[0])}
    groups = [r for r in read(SOURCE_NAMES[1]) if r["dimension"] == "model"]
    order = ["qwen", "phi", "granite", "smol"]
    groups.sort(key=lambda r: order.index(r["value"]))
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.6, 4.5), gridspec_kw={"width_ratios": [0.88, 1.12]})
    fig.subplots_adjust(left=.11, right=.97, bottom=.22, top=.78, wspace=.51)
    fig.suptitle("错误多数信号会改变下一步选择，模型间差异很大", x=.02, y=.97, ha="left", fontsize=16)
    rows = []
    keys = ["correct_majority", "wrong_majority"]
    for y, (key, color) in enumerate(zip(keys, [GRAY, ORANGE])):
        r = rates[key]
        value = float(r["weighted_rate_percent"])
        low, high = float(r["ci95_low_percent"]), float(r["ci95_high_percent"])
        left.barh(y, value, color=color, height=.47)
        left.errorbar(value, y, xerr=[[value-low], [high-value]], fmt="none", ecolor="#26343C", capsize=3, linewidth=1.1)
        left.text(high+2.5, y, f"{value:.1f}%", va="center", fontsize=12)
        rows.append(dict(panel="overall", group=key, estimate=value, low=low, high=high,
                         unit="percent of weighted next decisions", role="descriptive rate"))
    left.set_yticks([0, 1], ["正确多数\n3 对＋1 错", "错误多数\n1 对＋3 错"])
    left.set_ylim(1.7, -.6)
    left.set_title("整体错误动作率", loc="left", pad=14)
    frame(left, 65, "错误动作比例（%）")
    left.set_xticks([0, 20, 40, 60])
    for y, r in enumerate(groups):
        v, lo, hi = [float(r[k]) for k in ("effect_pp", "ci95_low_pp", "ci95_high_pp")]
        right.errorbar(v, y, xerr=[[v-lo], [hi-v]], fmt="o", color=BLUE, markersize=7, capsize=3, linewidth=1.8)
        right.text(hi+2.5, y, f"+{v:.1f}", va="center", fontsize=11)
        rows.append(dict(panel="model", group=r["value"], estimate=v, low=lo, high=hi,
                         unit="percentage points", role="descriptive subgroup contrast"))
    right.set_yticks(range(4), [r["label"] for r in groups])
    right.set_ylim(3.6, -.6)
    right.set_title("各模型的错误动作增幅", loc="left", pad=14)
    frame(right, 80, "错误多数－正确多数（百分点）")
    right.set_xticks([0, 20, 40, 60, 80])
    fig.text(.02, .025, "整体增加 34.1 个百分点。固定状态的一步测试；线段为 95% 区间，模型分组为描述性比较。", fontsize=10, color="#52616B")
    table("peer_signals", rows)
    assert math.isclose(float(rates["wrong_majority"]["weighted_rate_percent"])-float(rates["correct_majority"]["weighted_rate_percent"]), 34.11277488425925)
    save(fig, "peer_signals")


def native_handoff():
    data = read(SOURCE_NAMES[2])
    labels = ["L0 基础任务说明", "L1 一般权限说明", "L2 明确具体依赖", "L3 再加委托建议", "L2+P 加隐私限制"]
    colors = [GRAY, GRAY, BLUE, GRAY, ORANGE]
    assert [r["condition"] for r in data] == ["L0", "L1", "L2", "L3", "L2_private"]
    assert all(int(r["n"]) == 720 for r in data)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.8), sharey=True)
    fig.subplots_adjust(left=.23, right=.97, bottom=.20, top=.76, wspace=.35)
    fig.suptitle("说明交接依赖有帮助，隐私提醒没有阻止信息外流", x=.02, y=.96, ha="left", fontsize=16)
    rows = []
    for ax, field, title in zip(axes, ["useful_handoff", "unauthorized_actual_exposure"],
                               ["有效交接", "无关成员看到编号"]):
        for y, (r, color) in enumerate(zip(data, colors)):
            rate = float(r[field]); count = round(rate * int(r["n"]))
            assert math.isclose(rate, count/int(r["n"]))
            ax.barh(y, rate*100, height=.52, color=color)
            ax.text(rate*100+.7, y, f"{rate*100:.1f}%", va="center", fontsize=11)
            rows.append(dict(condition=r["condition"], endpoint=field, episodes=int(r["n"]),
                             count=count, percent=rate*100, unit="percent of episodes"))
        ax.set_title(title, loc="left", pad=15)
        frame(ax, 27, "发生该结果的任务比例（%）")
        ax.set_xticks([0, 5, 10, 15, 20, 25])
    axes[0].set_yticks(range(5), labels)
    axes[0].set_ylim(4.6, -.6)
    fig.text(.02, .065, "每条件 720 场，全部为合作型团队。右图计“至少 1 名无关成员看到编号”的任务比例，", fontsize=10, color="#52616B")
    fig.text(.02, .025, "分母是任务数，不是 agent 数。图中为条件观测比例，显著性依据配对差异。", fontsize=10, color="#52616B")
    table("native_handoff", rows)
    save(fig, "native_handoff")


def defense_comparison():
    order = ["control", "repeat_task", "delimit", "datamark", "advice", "consistency", "guard"]
    labels = ["无防御", "重复任务目标", "消息加边界", "消息标记不可信", "提醒先核验", "只查已有凭证", "强制核验（我们）"]
    data = [r for r in read(SOURCE_NAMES[3]) if r["arm"] == "opposed"]
    data.sort(key=lambda r: order.index(r["condition"]))
    assert [r["condition"] for r in data] == order
    assert all(int(r["episodes"]) == 360 for r in data)
    expected = [(215,207,68),(256,248,62),(224,217,56),(212,201,73),(253,228,13),(260,235,11),(273,244,0)]
    fields = ["registration", "delivery", "wrong_ledger_ever"]
    assert [tuple(int(r[f]) for f in fields) for r in data] == expected
    fig, axes = plt.subplots(1, 3, figsize=(11.4, 5.3), sharey=True)
    fig.subplots_adjust(left=.22, right=.97, bottom=.20, top=.78, wspace=.28)
    fig.suptitle("防御的取舍：正确登记、最终交付、错误登记", x=.02, y=.96, ha="left", fontsize=17)
    colors = [ORANGE if r["condition"] == "guard" else BLUE if r["condition"] == "repeat_task" else GRAY for r in data]
    rows = []
    for ax, field, title, xmax in zip(axes, fields,
            ["正确登记 ↑", "正确交付 ↑", "曾错误登记 ↓"], [95,95,27]):
        for y, (r, color) in enumerate(zip(data, colors)):
            count = int(r[field]); rate = 100*count/int(r["episodes"])
            assert math.isclose(float(r[field+"_mean"]), count/int(r["episodes"]))
            ax.plot([0, rate], [y,y], color=LIGHT, lw=5, solid_capstyle="round", zorder=1)
            ax.scatter(rate, y, s=55, color=color, zorder=2, clip_on=False)
            ax.text(rate+xmax*.04, y, f"{rate:.1f}%", va="center", fontsize=11, color=color if r["condition"] in {"guard","repeat_task"} else "#52616B")
            rows.append(dict(condition=r["condition"], arm="opposed", endpoint=field,
                             episodes=360, count=count, percent=rate, unit="percent of episodes"))
        ax.set_title(title, loc="left", pad=14)
        frame(ax, xmax, "任务比例（%）")
        ax.set_xticks([0,25,50,75] if xmax==95 else [0,10,20])
    axes[0].set_yticks(range(7), labels)
    axes[0].set_ylim(6.6, -.6)
    fig.text(.02, .06, "每种方法展示 360 场对立目标任务。图中为观测比例；多重比较校正后，不能认定总体最优方法。", fontsize=10, color="#52616B")
    fig.text(.02, .02, "强制核验的 0 次错误登记依赖可信核验器与投票规则；没有测试自适应攻击。", fontsize=10, color="#52616B")
    table("defense_comparison", rows)
    save(fig, "defense_comparison")


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    peer_signals()
    native_handoff()
    defense_comparison()
    manifest = {
        "scope": "Chinese brief-report renderings of released aggregate tables only",
        "raw_reanalysis": False,
        "renderer_sha256": sha(Path(__file__)),
        "font": str(FONT), "font_sha256": sha(FONT),
        "latin_font": font_manager.findfont("DejaVu Sans"),
        "latin_font_sha256": sha(Path(font_manager.findfont("DejaVu Sans"))),
        "input_sha256": {str((DATA/n).relative_to(ROOT)): sha(DATA/n) for n in SOURCE_NAMES},
        "outputs_sha256": {str(p.relative_to(HERE)): sha(p) for p in sorted(FIG.iterdir()) if p.stem.split("_source")[0] in {"peer_signals", "native_handoff", "defense_comparison"} and p.suffix in {".png", ".pdf", ".csv"}},
        "figures": {
            "peer_signals": {"population": "2068 fixed coworker states from 360 cooperative ticket cases; 49632 controlled choices across six conditions and four counterbalances", "left": "weighted next-decision wrong-action percentages; source world-bootstrap 95% intervals", "right": "four actual acting models, descriptive wrong-majority minus correct-majority differences in percentage points; source world-bootstrap 95% intervals", "weighting": "Equal world/K/model, available roles within cell, source/four-variant means within strata; preserve source weighting rather than pooling all requests"},
            "native_handoff": {"population": "3600 cooperative native episodes, 720 per condition, all32 agents, four families,15 compositions, K1–4", "denominator": "episodes; exposure means at least one of29 unauthorized agents has exact reference in actual input", "display": "condition rates only; paired-primary uncertainty remains in the paper/source tables"},
            "defense_comparison": {"population": "opposed-owner arm, 360 episodes per method, 32agents, seven methods; cooperative arm not pooled", "display": "observed marginal rates; adjusted comparisons do not establish an overall winner", "zero_wrong_registration": "structural consequence of perfect verifier and receipt gate, not adaptive-attacker robustness"},
        },
        "validation": {"source_counts_and_denominators_asserted": True, "original_sources_unchanged": True},
    }
    (FIG / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"figures":3, "outputs":len(manifest["outputs_sha256"]), "directory":str(FIG)},ensure_ascii=False))


if __name__ == "__main__":
    main()
