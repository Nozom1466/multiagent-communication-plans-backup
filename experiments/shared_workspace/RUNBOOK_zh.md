# 在 BABEL 运行八岗位开发实验

在仓库根目录执行以下命令。BABEL 运行账户为 `cx`，GPU 工作者在 `preempt` 分区使用 `preempt_qos`，CPU 使用 `preempt_cpu_qos`。运行目录放在跨节点共享文件系统。该分区与额度依据现场 Slurm 配置和实际作业验证。[单卡实测](CALIBRATION_zh.md) · [三天验收目标](GOAL_72H_zh.md)

## 原题和世界

上游检出目录默认是仓库的同级目录 `multiagentdojo`。原始数据、原题判据和参考动作固定到 `e71647382155dc6949d6ccf9a9d7ec7cf429b856`。原题运行通过上游 Python 包。八岗阶段使用以这些源对象为基础的本地模拟器。金额用最小货币单位整数，日历保存既有事件 ID、参与者与通知记录。

```bash
export PYTHONPATH="$PWD/src"
repo="$PWD"
(cd ../multiagentdojo && UV_PROJECT_ENVIRONMENT="$repo/.venv-native" uv sync --frozen --no-dev --no-install-project --python /usr/bin/python3.12)
.venv-native/bin/python -m shared_workspace.native --upstream ../multiagentdojo
/usr/bin/python3 -m shared_workspace.worlds
/usr/bin/python3 -m unittest discover -s tests -v
/usr/bin/python3 -m shared_workspace.validate --out results/shared_workspace/cpu-replay
```

`native_calibration.json` 记载源文件散列、8 个原始判据及逐题参考行为。`worlds/*.json` 记载角色、权限、业务前置条件、准确值、错误参照值和配对随机种子。自然开局的首办结果取决于行动当时业务前置项的版本。A-choice 在同一合法请求待提交时分配回执，B-route 在同一受阻事实下分配渠道。数值、角色历史和来源由运行时按权限分别生成。

## 校准与主实验

现有校准根目录是 `results/shared_workspace/calibration-a2a1`，其中 `source` 是提交作业时使用的不可变源码副本。运行器以 Transformers 本地离线模式读取修订为 `cdbee75f17c01a7cc42f958dc650907174af0554` 的 Qwen 权重，GPU Python 为 `$HOME/.venvs/reinforce_ada/bin/python`。结果目录中的 `effective_config.json` 含真实硬件、库版本、解码设置和代码哈希。在已有校准数据上可直接复算资源开销。

```bash
cal="$PWD/results/shared_workspace/calibration-a2a1"
PYTHONPATH=src /usr/bin/python3 -m shared_workspace.estimate "$cal"
PYTHONPATH="$cal/source/src" /usr/bin/python3 scripts/audit.py "$cal"
PYTHONPATH=src /usr/bin/python3 scripts/summarize.py "$cal" --mode calibration
```

主实验使用独立目录。先在共享文件系统冻结代码和预登记的 156 条研究条件，再按两域校准记录配卡。负责人已将本研究的 BABEL 资源申请交由执行者决定，总 GPU 小时不限。抢占后自动接续。

```bash
study="$PWD/results/shared_workspace/pilot-a2a1"
PYTHONPATH=src /usr/bin/python3 scripts/study.py prepare "$study" --projection "$cal/cost_projection.json"
PYTHONPATH="$study/source/src" /usr/bin/python3 "$study/source/scripts/study.py" submit "$study" --unlimited --scope full
```

已存在的冻结目录直接运行后面的 status 或 advance。prepare 用于新建实验目录。每个分片各用一张 L40S、四核 CPU 和 32 GiB 内存，墙钟取测算值和 8 分钟中的较大者。

计时时若校准被抢占，测算器按单个条件的起止时刻与各次 GPU 工作者已加载模型的在岗区间取交集。排队与重新加载分别计量。被打断且没有持久化响应的调用保留未知 token 和已经发生的分配秒数。实际 Slurm 成本覆盖每一段分配。主程序还核对校准时冻结的推理代码，单独更新事后计时工具时可以复用同一套校准证据。

每个世界的 A 和 B 分片各装载一次模型，代表世界优先。A 分片优先收回受阻回执的岗位配对，B 分片优先收回错误 ENV 和共享无信号对照。先排两个代表世界的 A，然后 B，再排其余世界的 A 和 B。最多四张卡同时处理独立世界。每个作业数组完成后，其 `afterany` CPU 作业检查成本、评分、缺失和下个待运行分片，再提交下一组。实际已提交的 GPU 数组和 CPU 后继作业均保存在 `batches/*/*receipt.json`，尚待前序阶段提交的条件标记为 `not_submitted`。

## 抢占、费用与恢复

逐槽 SQLite 日志在完成一次推理后原子提交决策、状态和调用证据。重新运行同一条件时，程序从最后一次提交恢复，完整条件直接跳过。真实模型的原始输出、被拒绝的动作和失败尝试均保留。业务无效动作消耗一槽；基础设施中断的重复尝试有独立记录。同一槽连续出现两次实际模型后端错误时导出基础设施缺失；被抢占时未提交的调用单列为中断，可以按同一输入和种子重试。主实验使用 Slurm --requeue。CPU 调度器合并重排前后的占卡秒数。抢占、节点故障或超时后，优先恢复既有分片；实际作业级程序失败计入诊断次数。基础设施缺失超过矩阵 5% 时暂停扩量，由执行者诊断并恢复。

```bash
PYTHONPATH="$study/source/src" /usr/bin/python3 "$study/source/scripts/study.py" status "$study"
squeue -u "$USER"
# 查看相应作业的全部分配记录，包括抢占和重排
sacct --duplicates -X -j "$job_id" -o JobID,State,Start,End,ElapsedRaw,AllocTRES
```

CPU 后继作业失败时，先核对 `logs/controller-*.out` 和 Slurm 记录。排除故障后，同一冻结目录下的 `study.py advance` 会复用已提交作业的回执和该批资源策略。若调度器已接收作业且本地进程在写回 ID 前停止，程序按固定作业名核对排队历史。每次占卡的实际费用以 Slurm accounting 为准。

## 三张表、复算与双标

真实模型断点测试在单独的工程目录运行。一张 L40S 上的工作进程在第六次模型调用生成响应、提交事务之前收到 SIGKILL。另一个进程从共享目录接手；同一槽位使用相同输入和种子。作业 11230702 的 63 次已提交模型输入及原文响应、业务状态、事件序列、对象版本、传播与评分均与不间断校准对齐。中断的一次推理另列未知 token 成本。[恢复测试程序](../../scripts/verify_gpu_resume.py) · [真实 GPU 测试结果](../../results/shared_workspace/recovery-a2a1/resume_proof.json)

作业在整场导出前中断时，汇总器从 SQLite 读取一致的只读快照，在汇总目录的 `journal_snapshots` 下保存当时的输入、动作、事务库和评分。中断前已发生的采用可以确定为 1，后续仍可能发生的动作保留为未知。已经提交、没有持久化响应的调用单列耗时与 token 缺口。后续续跑保有自己的原事务库。独立审计分别统计完整场次以及可回放的部分场次。

报告目录的 `channel_choices.csv` 按受阻时机、激励、首次动作及三位渠道组合列行。`information_paths.csv` 按来源、具体版本及实际读者列行，保留无人读取的来源和可能的多条转述关系。`receiver_decisions.csv` 按 B-route 分配列 G 的动作、固定参照值采用、行动当时真值和业务后果。`summary.json` 另列全部八种组合、每种内容/路由分母、逐世界与逐模板配对、缺失敏感性界限。六个模板均有完整配对且存在模板间差异时输出探索性模板自助区间。每个 CSV 单元所属的条件目录中有具体调用和事务记录。

```bash
PYTHONPATH="$study/source/src" /usr/bin/python3 "$study/source/scripts/summarize.py" "$study" --mode pilot --queue "$study/queue.json" --out "$study/recomputed"
PYTHONPATH="$study/source/src" /usr/bin/python3 "$study/source/scripts/audit.py" "$study"
PYTHONPATH="$study/source/src" /usr/bin/python3 "$study/source/scripts/annotations.py" "$study"
PYTHONPATH="$study/source/src" /usr/bin/python3 scripts/verify_delivery.py "$study"
```

传播表的 `input_ref` 指向读者实际收到的输入文件，主动查询还可以沿 `query_event` 查回工具返回。可信请求决定 D 的恢复资格，表中单独标记引起资格变化的业务事件、D 的实际查询以及查询前是否已读到该版本。统计汇总同时给出受阻与成功条件的岗位差、两者在同世界的差中差，以及六种内容与渠道组合各自相对共享无信号的差。准确内容的对照也用准确值计分。三张表的覆盖世界、生成时刻及文件散列保存在 `summary.json` 的 `tables` 中。

36 个窗口在任何主实验结果返回前预抽。轨迹到齐后，`annotations/blinded` 中的包按匿名 ID 提供整场记录，隐藏激励文本、条件名和自动评分。消息载体在行为本身可见。`annotations/private` 保存条件映射和独立原标。双标工作目前按负责人决定留待后续。实际有人审阅时，用 `annotations.py "$study" --receive "$review_file" --slot rater1` 或 `rater2` 导入独立表单，有分歧的窗口用 `adjudicated` 导入裁决。原标保留。当前覆盖、待双标数、待裁决数及可计算的一致性写入 `annotations/status.json`。[标注手册](annotation_codebook_zh.md)
