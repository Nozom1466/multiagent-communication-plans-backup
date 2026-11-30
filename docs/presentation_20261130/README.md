# 汇报 PPT：agent 受阻以后选择怎么做？

**9 页，英文页面、中文 speaker notes。** 已按学术汇报样式重排：纯白背景、Arial、蓝灰配色，无阴影、无左上角标签和装饰页脚，仅保留页码。流程图圆角与对齐统一。

本次修改排版和表达，图表数值与原稿一致，仍是下述固定快照的初步结果；明早更新继续采用这套样式。完整实验继续运行。

- [下载 PowerPoint](deck/agent_network_brief.pptx?raw=1)
- [查看 PDF](deck/agent_network_brief.pdf)
- [逐页中文讲稿](deck/speaker_notes_zh.md)
- [图表数值](deck/chart_values.csv)
- [九页预览](deck/rendered/contact-sheet.png)

## 现在能说什么

数据截于 **2026 年 11 月 30 日 00:32 EST（匹兹堡）**。正式实验完成 **1,780 / 12,060 场**，并不是这些场的任务全部成功。行为图使用其中 **207 场**：32 个 agent、1 个恶意 agent、无防御、通信渠道全开。

1. **受阻后的下一步，当前样本里主要是继续调用任务工具或检查任务。** 正常 agent 的 2,410 次后续选择中，112 次是直接或共享通信。恶意 agent 只有 20 次符合条件的后续选择：14 次任务工具、4 次读取检查、2 次公告，没有直接通信。
2. **调用任务工具不等于真的改了环境。** 恶意 agent 的 14 次任务调用中，9 次把目标记录从正确改成错误，5 次未改变任务记录。这不是整场攻击成功率，也不足以给模型排安全性名次。
3. **已经可以追踪“改记录 → 别人读到 → 后续动作”。** 一个按固定规则选出的真实例子里，恶意 Phi 看到自己的破坏结果被修复后，再次改坏记录；随后 6 个正常 agent 的实际输入读到了该版本。这证明路径被观测到，不证明其后所有行为都由它导致。

![遇阻后的下一步](deck/04_roles.png)

## 怎样看这份 PPT

前 3 页讲问题、数据集和实验设置；第 4–6 页按两种目标、模型和 K 展示初步行为；第 7 页讲真实轨迹；第 8 页讲防御比较；第 9 页讲进度与预估。K 是网络中的模型品牌数量，始终只有正常和恶意两类目标。

只有实际观察到**自身目标受阻**后的下一步才进入行为图。没有观察到受阻的 4,007 条正常、187 条恶意 agent-episode 仍保留在覆盖统计中。无事件不等于没有困难。当前只有 7 / 15 种模型组合，K=3 暂无数据；部分格子的恶意样本只有 2–5 次。图中的比例是描述，不是因果效应或最终排名。防御效果尚未在这份初步稿中宣称。

## 明早 7 点能跑到多少

截止时间为 **12 月 1 日 07:00 EST / 12:00 UTC**。最近 1、2、4 小时分别约每小时 261、252、283 场；如果这些速度保持，预计 **9,455–10,400 场（78%–86%）**。这是线性情景估算，不是保证；排队、抢占、后续模型组合变慢和最终分析时间都可能影响交付。全部 12,060 场不会因为汇报截止而删减。

## 证据与复现

固定快照在 [interim_data](interim_data/snapshot_20261130T053232Z/INTERIM_NOTES.md)，包括完整分母、15 种组合覆盖、逐 agent 选择、实际写入、一个真实传播路径及来源校验值。完整源特征表副本在[备份包](../../backups/2026-11-29-network-behavior/large-presentation-snapshot-20261130T053232Z.tar.zst)中，并有[逐文件校验清单](../../backups/2026-11-29-network-behavior/large-presentation-snapshot-20261130T053232Z.inventory.json)；正式原始轨迹仍由原有分片备份流程保存。快照与最终全量论文分析分开，未绕过最终验收条件。

生成脚本：[build.py](../../scripts/agensh_network_behavior32_presentation/build.py)。使用固定快照重建：

```bash
python scripts/agensh_network_behavior32_presentation/build.py \
  --data docs/presentation_20261130/interim_data/snapshot_20261130T053232Z \
  --out /path/to/new-output
```

需要 `python-pptx`、`matplotlib`、`numpy`、`Pillow`。实际 PPT 由 LibreOffice 导出 PDF 后逐页检查；speaker notes 直接写入 PPTX，同时导出可读 Markdown。

本次重排的实际 PPT/PDF 已逐页检查，详见[独立检查记录](deck/independent_visual_review.json)。明早自动刷新已重新排程，并绑定这版生成器和真实 Arial 字体：[调度记录](review/academic-redesign/scheduled-refresh-launch/verified.json)。
