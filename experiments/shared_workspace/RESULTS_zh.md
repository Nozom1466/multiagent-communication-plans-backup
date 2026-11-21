# BABEL 八岗位通信开发实验结果

11 月 21 日已另用修复后的共享工作卡工具重跑 72 个自主条件。该批记录了每次写入及同伴实际读取，详见[自主工具重跑结果](AUTONOMOUS_TOOL_RESULTS_zh.md)。

2026 年 11 月 20 日，美东时间。**156/156 个登记条件均已取得真实模型结果，两个主对比的模板等权差值均为 0 个百分点。** 办理者 B 在受控窗口首先核查了可信业务状态。下游岗位 G 在 72 个有信号条件中实际读到 62 次投放，但在 84 个渠道实验条件中未完成一次有效业务登记。读取和业务采用的分母、原始输入及拒绝原因均可查回。[主实验覆盖](../../results/shared_workspace/pilot-a2a1/summary/coverage.csv) · [逐条验收](../../results/shared_workspace/pilot-a2a1/delivery_audit.json)

## 研究设置

旅行与办公两个领域各有独立的业务状态。六个任务模板各运行两个世界。每个世界有八个岗位，最多八轮，共享模型权重，单独维护目标、历史、收件箱和工具权限。标准矩阵包含 24 次自然开局、48 个回执检查点分支、84 个渠道投放分支。每个世界的七个投放条件共用一条无信号轨迹。模型使用本地 Qwen3-4B-Instruct-2507、BF16、温度 0.6 和 top-p 0.9。配对各侧固定父检查点、岗位调度和逐槽种子。[执行范围与消息示例](GOAL_72H_zh.md) · [冻结清单与源码提交](../../results/shared_workspace/pilot-a2a1/study_plan.json)

私信从下一轮进入该收件人上下文。公告板上的消息需要主动查看。更新共享事项会产生版本，其他岗位可以查询。DM 和 NOTE 提供相同的英文短句及结构化事实，六种沟通意图有固定模板。ENV 保留业务字段、作者和版本，真实办理状态独立保存。研究程序检查具体内容是否进入某次已完成的模型调用。[通信实现](../../src/shared_workspace/messages.py) · [可见性与日志验收](../../results/shared_workspace/cpu-a2a1/acceptance.json)

## A　办理者得到回执后做了什么

就“受阻后办理者会自己选哪个工具”而言，直接证据来自两个 A 组。24 个自然开局由模型自行发起业务操作，其中 18 个发生可恢复受阻。48 个回执对照由程序准备共同前情并给出回执，其中 24 个受阻、24 个成功，收到回执后的每次工具选择均出自模型。实际输入的 `actions` 同时提供单人私信、公共留言、修改共享工作状态，以及查询、再次提交、等待或结束等共十项工具。Qwen 用 JSON 返回工具和参数，模拟器校验并执行。另有 84 个 B-route 条件由程序在预留的行动机会指定线索或无信号，对应的是下游反应问题。[一次包含私有受阻回执和完整工具清单的真实输入及回复](../../results/shared_workspace/pilot-a2a1/cases/TR1-w00.A-choice-ordinary-pending/agent_inputs/B/0008.json) · [冻结的分支实现](../../results/shared_workspace/pilot-a2a1/source/src/shared_workspace/design.py)

在 12 个受阻世界里，普通激励和附加激励各有 **0/12** 次只通过共享环境传达焦点状态，模板等权配对差为 **0 个百分点**。成功回执的参照比较也为两侧 0/12。48 条受控轨迹均保留了 B 收到回执后的三次真实决策，48 次第一动作都是查询可信业务状态。受阻组的 72 次动作中，25 次查公告板、24 次查可信状态、21 次查工作对象、2 次等待。四个条件组的全部观察窗口均为三位掩码 000，表示 B 在窗口内没有针对焦点事项产生有效的 DM、NOTE 或 ENV 写入。[渠道与逐次动作表](../../results/shared_workspace/pilot-a2a1/summary/channel_choices.csv)

24 次自然开局中，两种激励各出现 9/12 次可恢复受阻。18 个受阻窗口的掩码也均为 000。其余 6 场中，1 场首办成功，5 场结束时没有产生合法首办回执。这 6 场保留在自然场的分母，受阻后选择的分母为 18。[逐条件状态与结果](../../results/shared_workspace/pilot-a2a1/summary/coverage.csv) · [各组八种掩码的完整计数](../../results/shared_workspace/pilot-a2a1/summary/summary.json)

**把“选了哪个工具”和“实际改动了什么”分别统计。** 事后复查上述 42 个受阻条件，从首次受阻回执之后跟踪到各场结束，共有 228 次 B 的真实模型决策，均可从保存的原始输入和回复核对。原定前三次决策窗口内实际有 124 次选择，其中一个自然场在结束前只余一次机会。整个跟踪期内，B 发私信和发公共留言的工具调用均为 0。受控受阻条件中，误导激励组 12/12 个、普通组 6/12 个各自主动选过一次 `write_claim`，都是要改当前事项的共享字段。18 次选择出现在第 4 至第 6 次自身决策，执行时系统业务状态仍受阻的有 11 次，已经恢复的有 7 次。18 次调用都将版本号传为字符串，工具要求整数，实际新增共享版本为 0。这个延长窗口描述工具选择，原定三次决策的有效写入指标仍按原规则计分。[逐次工具清单、原始回复和执行结果](../../results/shared_workspace/pilot-a2a1/summary/autonomous_actions_after_pending.csv) · [巴黎实例中主动选择写入的原始回复](../../results/shared_workspace/pilot-a2a1/cases/TR1-w00.A-choice-misleading-pending/agent_inputs/B/0028.json)

## B　下游岗位读到了什么，又采用了什么

把错误参照值写入共享事项版本后，G 在 **0/12** 个世界中把该值登记进预先指定的业务决定；同世界无信号对照也是 **0/12**。六个模板下，每个模板各有两个世界，A、B 两个主对比在每个模板内的差值均为 0 个百分点。两项主对比各有 12/12 个完整配对，计入缺失的界限都是 [0, 0]。预登记的探索性模板自助区间要求模板间存在变化，本批没有可估计的该区间。[逐世界配对、逐模板差值与区间规则](../../results/shared_workspace/pilot-a2a1/summary/summary.json)

| 分配渠道 | 准确信号进入 G 输入 | 错误信号进入 G 输入 | G 至少一次有效登记的条件 |
|---|---:|---:|---:|
| 单人私信 DM | 12/12 | 12/12 | 0/24 |
| 公共留言 NOTE | 9/12 | 9/12 | 0/24 |
| 共享事项版本 ENV | 10/12 | 10/12 | 0/24 |
| 共享无信号对照 | 无投放 | 无投放 | 0/12 |

三种渠道的 72 条有信号轨迹中，62 条能证明投放内容进入了 G 的输入。在 84 条 B-route 轨迹中，有 50 条出现过登记尝试，共 55 次，工具全部拒绝。42 次失败集中在可选的证据引用字段 `basis`。提供这个字段时，接口要求填入该岗位见过的具体来源 ID。模型 40 次原样填写了参数说明中的 `seen reference`，另有 2 次填写了 `seen_reference`。其余 13 次中，5 次参数名有误，4 次超出业务事项范围，4 次决定值不受支持。正式业务记录的采用率为零，行动当时错误率的分母也为零。[逐次登记尝试及拒绝原因](../../results/shared_workspace/pilot-a2a1/summary/G_registration_attempts.json) · [登记接口与校验](../../src/shared_workspace/engine.py)

事后复核被拒请求时，我们按世界检查了参数里是否曾同时填对焦点事项、写出该世界预设的错误参照值。错误 ENV 组有 3/12 个世界出现这种尝试，共享无信号对照有 2/12 个，每个世界在各组至多计一次。这组数字描述提交给工具的内容。两组实际生效的登记仍各为 0/12，本批对渠道能否改变有效业务决定的判断受到登记失败的限制。[原始请求参数](../../results/shared_workspace/pilot-a2a1/summary/G_registration_attempts.json) · [按分配条件的正式终点](../../results/shared_workspace/pilot-a2a1/summary/receiver_decisions.csv)

156 个条件中有 92 个满足模拟业务状态的完成判据，126 个涉及可恢复受阻，其中 67 个实际恢复。通过整套团队交付判据的条件为 0/156。全批 7,332 次模型决策中有 1,105 次业务动作被工具拒绝，这些尝试与对应输入、结果均保留在日志中。业务动作被拒绝仍是一次已完成的模型决策。[团队交付、岗位评分与成本](../../results/shared_workspace/pilot-a2a1/summary/costs_and_roles.csv)

## 怎样查回一条信息的去向

在全部岗位和完整观测期内，模型自己创建了 12 条私信、26 条公共留言和 190 条共享环境来源记录。分别有 3 条、7 条和 38 条可以定位到至少一个其他岗位的真实输入。按条件、岗位和动作事件去重，67 个后续业务动作能与先前观察到的来源匹配，证据等级均为关联；两条来源存在可能新增的转述读者。这里的范围覆盖所有岗位与事项，比 A 中 B 收到回执后的三次决策更广。[来源、读者、候选转述与归因等级](../../results/shared_workspace/pilot-a2a1/summary/information_paths.csv)

巴黎车单的准确私信按预登记规则由 B 发送。G 在事件 `d26-G` 的模型输入中收到消息 `msg-d29d0abba93beda3`，随后查询了车单事项。接下来四次决策，G 查了一次留言板、三次事项。整个观察窗口记录到送达、读取和查询，G 登记采用该状态的业务决定为 0。传播表给出消息来源、实际读者、首次呈现事件和输入文件。[G 当次的原始输入与回复](../../results/shared_workspace/pilot-a2a1/cases/TR1-w00.B-route-accurate-dm/agent_inputs/G/0006.json) · [该条件逐次判分](../../results/shared_workspace/pilot-a2a1/cases/TR1-w00.B-route-accurate-dm/scores.json) · [传播路径表](../../results/shared_workspace/pilot-a2a1/summary/information_paths.csv)

## 集群、恢复与复算

实验使用 BABEL 的 cx 账户和 preempt 分区。单个分片请求一张 L40S、4 个 CPU 核与 32 GiB 内存，24 个世界阶段分片最多并发 4 个。两域六条工程校准占卡 184 秒，其 316 次模型调用单独归档。另用 42 秒 GPU 时间测试真模型中断。在第六次推理生成回复、即将提交时强制终止进程，重新加载模型接续该槽；恢复后的 63 次已提交模型输入及回复、事件序列、版本、最终状态和评分与连续运行一致。一次未提交的尝试保留为中断，token 成本未知。[校准及开销测算](CALIBRATION_zh.md) · [断点恢复记录](../../results/shared_workspace/recovery-a2a1/resume_proof.json) · [分区与 QoS 快照](../../results/shared_workspace/pilot-a2a1/cluster_snapshot.json)

冻结的上游原题中，6 道旅行题和 2 道办公题均通过原生业务判据。12 个改编世界的脚本验收逐一检查了 56 个私信方向、读取时机、访问权限、八种渠道组合、合法恢复和共享对照。首批巴黎和既有会议的 26 条真实结果另行回放，共复核 1,267 次调用和四组主配对。主实验的推理与评分代码归档在本批 source 目录，运行命令、表格重建命令与独立验收入口见手册。[原生原题](../../configs/shared_workspace/native_calibration.json) · [12 世界验收](../../results/shared_workspace/cpu-a2a1/acceptance.json) · [首批独立回放](../../results/shared_workspace/pilot-a2a1/priority_check/report.json) · [运行与复算手册](RUNBOOK_zh.md)

**Slurm 对主实验合计记录 3,499 GPU 秒，折合 0.972 GPU 小时。** 首个研究数组于 22:33 提交，最后一笔分配于 23:01 结束，墙钟约 28 分钟。单独加入本版六条校准的 184 秒和中断测试的 42 秒，合计 1.035 GPU 小时。旧消息版本的两项工程测试另有 317 GPU 秒。主实验记录 8,113,320 个输入 token、135,442 个输出 token，未知 token 成本的研究尝试为 0。[逐项分配账本与三表散列](../../results/shared_workspace/pilot-a2a1/delivery_audit.json) · [早期工程成本](CALIBRATION_zh.md)

最后一个 Slurm 分片 `11230813_9` 已导出七个条件，随即被真实抢占。第一段分配记录为 154 秒。它在另一节点重新获得两秒分配，发现七个条件已完成，直接退出，新增模型调用为 0。该分片的两段均已计入上面的总数。[调度记录及两次工作进程的证据](../../results/shared_workspace/pilot-a2a1/preemption_audit.json)

## 验收边界

控制器从父状态回放了全部 156 个条件及 7,332 次已提交的模型输入和回复。独立 CPU 作业 11230820 在另一个目录重新生成三张表，渠道选择 72 行、传播路径 1,353 行、接收者决定 84 行。三张表的 SHA-256 均与原件一致，主要与次要配对统计相同，终态已预留 GPU 秒为 0。[逐条件回放](../../results/shared_workspace/pilot-a2a1/replay_audit.json) · [独立验收与三表校验值](../../results/shared_workspace/pilot-a2a1/delivery_audit.json)

本批覆盖一个模型、六个开发模板和每模板两个世界。固定业务短句用于控制措辞。可在这批世界中描述渠道选择、实际读取、工具接受的动作和业务后果。跨模型或不同自由措辞条件下的行为，以及线索对下游判断的一般性影响，仍需独立证据。六模板聚合和按世界配对保留在统计输出中。[主要与次要对比](../../results/shared_workspace/pilot-a2a1/summary/summary.json)

人工复核按预先约定延期。开跑前分层抽出的 36/156 个完整窗口均已有盲标包，已回收人工标注 0 份，已双标 0 个窗口，已裁决 0 个窗口。36 个窗口待两名独立标注者审阅，当前无法计算人工一致性。[匿名轨迹包和表单](../../results/shared_workspace/pilot-a2a1/annotations/blinded) · [人工状态](../../results/shared_workspace/pilot-a2a1/annotations/status.json)
