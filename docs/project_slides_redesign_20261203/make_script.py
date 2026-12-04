"""Write the standalone Chinese speaking script from notes_zh.py."""
from collections import OrderedDict
from notes_zh import NOTES
from pathlib import Path
out = ["# 汇报讲稿（中文，逐页）", "",
       "Slides 为英文。每页先给“要讲的话”（合计约 10 分钟），再给可展开的备查说明；PPT 每页 speaker notes 内容相同。时长按每分钟约 260 字估算，未经真人计时。", "",
       "## 建议分工", "", "| 主讲人 | 页码 | 内容 | 建议时长 |", "|---|---|---|---|"]
groups = OrderedDict()
for i, n in enumerate(NOTES, 1):
    groups.setdefault(n["speaker"], []).append((i, n))
desc = {"Tianshi Ming": "动机、Agensh 环境、数据集与任务、32 人网络、模型组成",
        "Ruohan Wang": "恶意人数、agent 输入/目标/工具/输出、交互、受阻定义、整体结果、Finding 1–2",
        "Yixiong Fang": "案例、Finding 3–5、防御设计与结果、结论"}
for sp, items in groups.items():
    sec = sum(n["sec"] for _, n in items)
    out.append(f"| {sp} | {items[0][0]}–{items[-1][0]} | {desc[sp]} | 约 {sec//60} 分 {sec%60:02d} 秒 |")
total = sum(n["sec"] for n in NOTES)
out += ["", f"合计约 {total//60} 分 {total%60:02d} 秒。这只是建议分工，可以按三人习惯调整。", ""]
for i, n in enumerate(NOTES, 1):
    out += [f"## 第 {i} 页 · {n['title']}（{n['speaker']}，约 {n['sec']} 秒）", "", "**要讲的话**", "", n["say"], "",
            "<details><summary>备查说明（不必念）</summary>", "", n["detail"], "", "</details>", ""]
Path(__file__).with_name("speaker_notes_zh.md").write_text("\n".join(out), encoding="utf-8")
print(total)
