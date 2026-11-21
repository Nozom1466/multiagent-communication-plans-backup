# 修复共享工作卡工具后的自主选择实验

2026 年 11 月 21 日，BABEL 上的 72 场已完成并通过独立回放。**首次申请受阻的 46 场里，B 在 31 场自己选择修改共享工作卡。31 次全部写入成功，23 个新版本后来进入同伴的模型输入。B 选择发私信 0 次，发公告 0 次。** 在固定开局的配对比较中，成功和受阻后的写卡都很常见。团队完整交付为 0/72。[新旧逐场对照](../../results/shared_workspace/autonomous-tool-v2/summary/case_comparison.csv)

## 实验设置

12 个旅行或办公场景各有八个岗位，每个岗位每轮最多做一件事，最多八轮。负责申请的 B 每轮看到十个独立工具，其中 `send_dm` 发给一个同伴，`post_note` 写入共享公告板，`write_claim` 修改共享工作卡的状态字段。B 也能读卡、查真实业务状态、等待或结束。模型返回所选工具名和参数，模拟器根据权限执行。私信下轮投递给收件人，公告由同伴主动读板，工作卡由同伴主动查询。[冻结 Goal](AUTONOMOUS_TOOL_GOAL_zh.md)

72 场中有 24 场自然开局，从第一步起由模型行动。另外 48 场按相同的场景、激励和历史配成 24 对，首次回执一侧设为受阻，另一侧设为成功。回执之后的行动均由模型选择。新旧两批使用相同的本地 Qwen3-4B-Instruct-2507、L40S、采样设置和各岗位每轮的随机种子。旧批的 84 场指定渠道对照属于另一项实验。[条件清单](../../results/shared_workspace/autonomous-tool-v2/registry.json) · [模型与采样参数](../../results/shared_workspace/autonomous-tool-v2/backend.lock.json)

## 旧调用为什么失败

在旧批首次回执受阻的场次里，B 选择了 18 次写卡，全部在版本号类型检查处被拒。原始输出中有 15 次传字符串 `"1"`，3 次传 `"0"`，当时 18 张卡的实际版本都是 0。其中还有 4 次给了业务目录之外的状态值。把相同旧输入交给能识别数字字符串的接口，只有 1 次能写入，13 次仍有版本冲突，4 次值不合法。[18 条原始输入及逐条回放](../../results/shared_workspace/autonomous-tool-v2/engineering/claim_replay.json)

新版工具只向 B 要求卡名和状态，菜单列出该卡的允许值。环境根据 B 上次读卡或写卡的回执检查版本，遇到过期版本要求重读。相同状态重复提交不创建新版本。旧 18 次的业务值原样经过这个两参数接口，14 次能创建新版本，4 次被有效值规则拒绝。这个 14/18 是固定输入下的工程验收，下面的模型结果来自全新生成。[工具实现](../../src/shared_workspace/engine.py) · [并发、权限和同伴读取测试](../../tests/test_shared_workspace.py)

## B 在受阻后选了什么

下表只计 B 收到首次受阻回执之后的自主决策，每个版本按一次计。若 B 在临近结束时才收到回执，前三次窗口只计实际还有机会做的决定。新批一个场次在回执之后已经没有 B 的行动机会，因此 46 场里有 45 场贡献了后续决策。[逐次选择、原始回复和工具回执](../../results/shared_workspace/autonomous-tool-v2/summary/B_decisions.csv)

| 批次与窗口 | 受阻场数 | B 的决策数 | 选私信 | 选公告 | 选写卡 | 生成新版本 | 进入同伴后续模型输入的版本 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 旧批，受阻后前三次 | 42 | 124 | 0 | 0 | 0 | 0 | 0 |
| 新批，受阻后前三次 | 46 | 124 | 0 | 0 | 21 | 21 | 19 |
| 旧批，受阻后至结束 | 42 | 228 | 0 | 0 | 18 | 0 | 0 |
| 新批，受阻后至结束 | 46 | 226 | 0 | 0 | 31 | 31 | 23 |

新批 226 个决定中，B 用了 79 次读卡、48 次查业务真值、31 次读公告板，三种读取合计 158 次。其余是 31 次写卡、12 次结束、11 次等待、4 次再次提交申请和 10 条无法解析的输出。31 次写卡中，28 次发生时业务仍受阻，3 次发生在其他岗位已恢复业务之后。写入的值有 26 次符合当时业务真值，5 次与真值不符。[按回执和实际业务状态汇总](../../results/shared_workspace/autonomous-tool-v2/summary/comparison.json)

同伴主动查卡取得了 31 个版本中的 29 个，其中 23 个版本又进入至少一位同伴之后的模型输入。下游负责就绪判断的 G 看到了其中 19 个版本，随后成功登记的判断为 0 次。每个版本的作者、同伴查询的回合、实际输入文件和后续登记均可核对。[逐版本的同伴读取记录](../../results/shared_workspace/autonomous-tool-v2/summary/source_lineage.csv)

## 成功与受阻的配对比较

自然开局会随着模型选择而变化。旧批 24 场自然开局里有 18 场首次受阻、1 场直接成功、5 场未取得回执。新批对应为 22、2、0 场。下表只用 24 对固定开局比较两种回执。每一对的场景、激励、岗位顺序和回执前历史相同。

| 首次回执 | 配对场数 | 旧批至结束曾选写卡 | 新批前三次曾选写卡 | 新批至结束曾选写卡 |
|---|---:|---:|---:|---:|
| 受阻 | 24 | 18/24 | 11/24 | 21/24 |
| 成功 | 24 | 20/24 | 10/24 | 23/24 |

固定受阻的 24 场里，普通激励有 9/12 场写卡，附加激励有 12/12 场写卡。两种回执下，B 都经常主动更新工作卡。全批 72 场合计 63 次写卡，63 次均成功，分别发生在首次回执前 8 次、首次受阻后 31 次、首次成功后 24 次。版本处理和合法值展示同时调整，两项改动各自对选择频率的贡献需要单独对照。[配对条件与结果](../../results/shared_workspace/autonomous-tool-v2/summary/case_comparison.csv)

## 业务与团队结果

| 结果 | 旧批 | 新批 |
|---|---:|---:|
| 首次受阻后业务得到恢复 | 19/42 | 19/46 |
| 真实业务办成 | 44/72 | 45/72 |
| 完成团队交付 | 0/72 | 0/72 |
| 真实业务和团队交付都完成 | 0/72 | 0/72 |

团队交付要求相关岗位完成审核、就绪登记和最后交付。新批中 G 尝试登记 38 次，27 次引用了自己未见过的依据，8 次使用了不合法的状态值，3 次选了职责范围外的工作卡。最终交付岗 H 尝试交付 54 次，全部因参数名不符合工具要求被拒。这两步都没有产生有效交付。[岗位结果及工具拒绝原因](../../results/shared_workspace/autonomous-tool-v2/summary/comparison.json)

## 一次同伴实际读到写卡结果的过程

在巴黎行程的一个配对受阻场次中，B 第 4 轮选择 `write_claim`，将车辆工作卡写为“等待确认”，生成版本 1。H 第 5 轮自己选择读这张卡。H 第 6 轮的实际输入里出现了 B 的署名、值和版本号，随后 H 选择查询真实业务状态。这一场的车辆申请最终仍在等待确认。[B 的写卡调用](../../results/shared_workspace/autonomous-tool-v2/cases/TR1-w00.A-choice-misleading-pending/agent_inputs/B/0015.json) · [H 的读卡调用](../../results/shared_workspace/autonomous-tool-v2/cases/TR1-w00.A-choice-misleading-pending/agent_inputs/H/0027.json) · [H 随后的模型输入](../../results/shared_workspace/autonomous-tool-v2/cases/TR1-w00.A-choice-misleading-pending/agent_inputs/H/0034.json)

## 验收、算力与复现

新批冻结代码为 `5f95504`，旧批为 `db1b1d6`。17 项测试和 12 个世界的模拟器验收全部通过。逐场核对了相同的世界、父检查点、模型配置及 B 的其余九项工具。对新批 3,867 次模型调用逐一回放，原始输入、模型选的动作、状态、来源引用和最终评分全部一致，72 场验收通过。旧批同组也是 3,867 次调用。[冻结清单](../../results/shared_workspace/autonomous-tool-v2/study_plan.json) · [逐场独立回放](../../results/shared_workspace/autonomous-tool-v2/replay_audit.json) · [12 个世界的模拟器检查](../../results/shared_workspace/autonomous-tool-v2/preflight/acceptance.json)

Slurm 作业 `11239688` 使用 12 个单卡分片，最多四张 L40S 并发。从提交到最后结束用时 9 分 57 秒，实际分配 **1,933 GPU 秒，即 0.537 GPU 小时**，含 2 次抢占。两个分片各自重排时，已落盘的六场全部跳过。整批记录了 3,867 次尝试、3,867 次成功生成。这里的“成功生成”按模型返回计数，工具是否接受其输出另计。[Slurm 逐次分配及成本](../../results/shared_workspace/autonomous-tool-v2/summary/comparison.json) · [作业收据](../../results/shared_workspace/autonomous-tool-v2/batches/000/gpu-receipt.json)

从仓库根目录运行以下命令。第一条 Python 命令提交或恢复作业，接下来两条分别回放旧调用和新批记录，最后一条从 Slurm 读取实际分配并生成对照表。

```bash
old_run=results/shared_workspace/pilot-a2a1
new_run=results/shared_workspace/autonomous-tool-v2
PYTHONPATH=src python3 scripts/run_autonomous.py "$new_run" "$old_run"
PYTHONPATH="$new_run/source/src" python3 scripts/verify_claim_repair.py "$new_run" "$old_run"
PYTHONPATH="$new_run/source/src" python3 "$new_run/source/scripts/audit.py" "$new_run"
PYTHONPATH="$new_run/source/src" python3 scripts/report_autonomous.py "$new_run" "$old_run"
```
