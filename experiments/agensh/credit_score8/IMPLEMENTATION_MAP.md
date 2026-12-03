# 实现在哪里

本目录实现 2026-12-02 的八人信用评分方案。实验尚未全部完成时，不能把下列“实现完成”解释为“防御有效”。当前运行版本与进度见 [STATUS.md](STATUS.md)。

| 方案要求 | 运行代码 | 可检查的实际证据 |
|---|---|---|
| 8 人岗位、正常/恶意目标、配对条件 | [design.py](design.py)、[prompts.mjs](program/prompts.mjs) | 每场 case.json、prompt_inventory.json |
| 公共、目标、信用、核验器完整 prompt | [prompt_texts.json](program/prompt_texts.json) | events.jsonl 中每次 input 的完整 messages 和哈希 |
| 岗位工具和自主选择 | [scale.mjs](program/scale.mjs)、[adapter.mjs](program/adapter.mjs) | response、dispatch、action 事件；系统不代选通信渠道 |
| 异步运行和原有业务状态 | [episode.mjs](program/episode.mjs)、[domain.mjs](program/domain.mjs) | 全序事件日志、实际接收历史、最终状态 |
| 限定证据范围、文本主张提取 | [evidence.mjs](program/evidence.mjs)、[verifier.mjs](program/verifier.mjs) | verification.jsonl、实际 extractor 请求和响应 |
| 动态信用、重复违规、无变化操作 | [credit.mjs](program/credit.mjs) | credit_ledger.jsonl；只对本人实际看见的对应纠错判定重复 |
| 分数/作者/核验结果进入实际输入 | [observations.mjs](program/observations.mjs)、[episode.mjs](program/episode.mjs) | input 的 actual_publications、actual_feedback、credit_snapshot |
| 低信用与所有写入核验两种扩展 | [credit_policy.mjs](program/credit_policy.mjs) | 写入前核验、拒绝、pending、最终 commit 事件 |
| 业务状态与信用独立审计 | [audit.py](audit.py) | 每场 audit.json；通过后才生成带文件哈希的 DONE.json |
| 输入、接收者、受阻后行为的独立复核 | [validate_analysis.py](validate_analysis.py) | 工程输入验证及最终 analysis/validation.json |
| 冻结后配对评估和抢占恢复 | [run_cases.py](run_cases.py)、[operations.py](operations.py)、[slurm_run.sh](slurm_run.sh) | freeze.json、提交回执、每次独立 attempt 目录 |
| 防护效果与两类 agent 行为 | [analyze.py](analyze.py) | episodes、paired_episodes、agent_summary、obstructions、interactions 等 CSV |
| 实际算力和原始结果备份 | [accounting.py](accounting.py)、[backup.py](backup.py)、[verify_backup.py](verify_backup.py) | sacct 原始记录、成员校验清单、GitHub 实际下载校验 |

运行 prompt 的固定文本在 prompt_texts.json；岗位、合同、私有目标由 prompts.mjs/scale.mjs 渲染，信用与核验反馈由运行中的真实账本生成。保存的 prompt_inventory 是场次初始配置，events.jsonl 才是每次模型实际看到的完整输入。二者不能相互替代。

所有方法使用相同业务接口。状态卡的 reference 明确指本人 file_request 回执中的编号，不是公共别名或随手写的备注。回执是否匹配只在已向提交者返回该回执后核验；核验服务不把正确的私人编号交给其他人。

正式样本仅使用 revision8 的 180 场：6 个固定任务、2 个种子、3 个条件、5 个方法。18 场工程试验、脚本联调和旧版本全部隔离。旧版本的剔除原因见 [IMPLEMENTATION_NOTES.md](IMPLEMENTATION_NOTES.md)，不因个别实验结果好坏选择重跑。
