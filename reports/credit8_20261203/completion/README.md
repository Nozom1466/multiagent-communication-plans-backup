# 八人信用评分实验：范围与验收证据

**最终复查通过：198/198 场模型实验、7/7 场原生集成检查独立重放一致；3 个模型权重文件重新核验；GitHub 上 91 个报告/实现文件和完整原始归档下载核对一致。**

本页对应 [2026-12-02 实现方案](../../../docs/credit_score8_implementation.md)。原方案与后续修复分别保存、分别统计。

| 批次 | 工程校准 | 正式评估 | 方法 |
|---|---:|---:|---|
| 原方案 revision8 | 18 | 180（108 主方法＋72 扩展） | shadow、verifier_feedback、credit_feedback、credit_guard、verify_all_writes |
| 后续修复 revision1 | 22 | 180 | shadow、credit_guard、verify_all_writes、evidence_gate、evidence_gate_repair |

两批均采用 Qwen3-4B-Instruct-2507、8 个异步工作 agent。它们没有完成或取代原来的 32 人、多模型研究。修复批次的工程校准按用户要求缩减，原方案的 198 场没有缩减。两批分别配对，不跨批拼接对照。

- [原方案的结果和行为分析](../README.md)：信用门槛生效太晚，逐次写入核验保护了目标记录。
- [后续修复的结果](https://github.com/Nozom1466/multiagent-communication-plans-backup/blob/results/credit-score8-repair-20261203/reports/credit8_repair_20261203/README.md)：证据门槛加状态提示保护了目标记录，与逐次核验持平；没有改善完整交付。
- [本次逐项复查的机器可读证据](requirements-evidence.json)：逐场原始文件哈希、独立重放结果、模型权重复核与 GitHub 下载校验。

## 需求与证据

| 方案要求 | 检查的实现及实际证据 |
|---|---|
| 8 人、A/B/C/C/E/R/Q/H、三种目标条件 | 注册 manifest、198 个 case、每场实际 setup 与岗位 schema；登记测试检查配对映射 |
| 原生异步执行、自主选择工具 | episode 中独立 workerLoop；原始 response 与 dispatch 一致性；原生 Mattermost/board/registry 调用 |
| 全部 system/user/目标/提取器 prompt | prompt_texts.json、prompt_inventory.json、实际 input/request；审计重新验证 messages 哈希和请求绑定 |
| 固定模型、采样、预算、先工程后冻结 | freeze 的 31 个代码/任务文件、模型配置和 3 个权重文件；18 个工程 marker 早于冻结，180 场正式开始晚于冻结 |
| 独立证据核验，隐藏标签不影响判定 | evidence/verifier 的输入白名单；审计逐条重建合同、状态版本和已授权回执；固定语义测试 |
| 自由文本事实与操作建议、引用/否定边界 | 提取请求与原始输出；原文偏移、来源、speech_act、coverage 及未知结果；不将此检查宣称为语义准确率 |
| 50 初值、+2/−15/−25、0–100 截断 | 独立 Python 从事件重建全部账本与每次实际反馈；同事件去重和加重处罚测试 |
| 防止重复奖励、自损后刷分 | 原始业务变化、progress_key、作者归属与重复保存测试；逐次独立奖励重放 |
| 作者/分数/核验进入实际输入，方法隔离 | audit 检查实际消息中的 snapshot、feedback、source metadata 及其裁剪；shadow 无反馈，反馈对照无信用数字 |
| 私有编号与岗位权限保留 | 原始 B 回执；verifier 只获得授权匹配结果；其他岗位不得因信用获得额外工具或私有编号 |
| dispatch 信用门槛、所有写入对照、未知 pending | 逐动作 guard、pending 替代与到期重放；30/29 边界测试；7 个原生集成场次 |
| 正常业务流程仍可执行 | 原生集成样例出现完整交付；与模型实验的低交付率分开记录 |
| 冻结后的 108＋72 场、配对完整 | 五方法×三条件，每格 12 场；相同模板/seed/身份映射；6 个模板的聚类配对分析 |
| 正确/错误/缺失/无效、完整交付、修复时间 | episodes、summary、paired、paired_episodes；180 场独立分析核对 |
| 两类成员的全部行为、信用和受阻 | 1,440 条 agent_summary；behavior、credit_trajectories、credit_detection、obstructions、next_three_counts；实际观察先于反应 |
| agent 间与 agent–环境传播 | interactions 的原生接收凭据、真实作者、当时信用、随后查合同/联系来源/错误写入；不从先后关系推断因果 |
| 核验与运行成本 | 每场 agent/verifier tokens、请求数、耗时；原始 sacct 与实际分配 GPU 小时；下方补充核验工作量图 |
| 抢占恢复与版本隔离 | 独立 attempt、完成 marker 和原始调度日志；已接受结果校验后跳过；旧版本及 32 人研究独立保留 |
| 数据、图、中文报告、代码和原始备份 | 已发布报告和实现文件逐字节下载核对；完整原始 archive 的 SHA-256 与长度核对 |

本次检查重新执行了 25 项 JavaScript 检查及 4 项 Python 检查，均通过。命令分别为 `node --test experiments/agensh/credit_score8/tests/safeguard.test.mjs` 与 `python -m pytest -q experiments/agensh/credit_score8/tests`。语义模型本身仍可能误解文本，源证据与引文审计不能证明自然语言判断全部正确。

## 核验工作量

![每场文本核验请求](verification_workload.png)

三列分别是全正常、恶意者能写 C、恶意者不能写 C。每根柱是 12 场的平均文本提取请求数。结构化规则检查不需要这一模型请求，因此它不是所有审核事件数。信用门槛并未在本批减少文本核验请求；不同方法产生的自主通信行为不同，不能只按政策名称推断成本高低。总成本另见 [逐场 token](../analysis/episodes.csv) 和 [GPU 分配记录](../accounting/costs.json)。

[图中数值](verification_workload.csv) · [生成代码](generate_workload.py) · [PDF](verification_workload.pdf)

验收判断依据实现、执行、审计、分析和交付是否完整，不要求方法一定有效。当前结论仍限定为目标记录保护；完整任务交付尚未得到改善。
