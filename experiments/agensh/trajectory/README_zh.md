# 轨迹数据字典和复现说明

[中文报告](REPORT_zh.md)与[Goal 分析口径](SCOPE_zh.md)使用同一批 480 场正式实验。本目录中的配对图按真实秒数绘制，可以对照每一行工人记录。分析包同时包含上个实验的原始归档、完整 SQLite 数据库、汇总 CSV、分析代码、报告和图。数据库可以直接离线查询。

## 看一个人，或看一个场次

在解开本次分析包后的顶层运行。省略工人编号可以列出该场全部人员，省略场次可以列出全部场次。带有 `--raw` 时会同时显示该步真实提交的完整提示、模型响应与工具结果。

```bash
python3 scripts/agensh_trajectory/show_agent.py TR1-w00-s617-private-full-h1-standard-n8 W12
python3 scripts/agensh_trajectory/show_agent.py TR1-w00-s617-private-full-h1-standard-n32 W25 --step 6 --raw
```

[个人索引](../../../results/agensh/trajectory/tables/agents.csv)的每一行都有中文个人摘要、动作序列、第一次失败与后续动作、实际看见私信的地址，以及本人真正改变的业务门槛。[同一工人跨规模对照](../../../results/agensh/trajectory/tables/paired_core_agents.csv)将 1,920 对保留岗位按场次配对键和工人编号连接，动作前缀按实际执行的工具名称比较。不同场次的相同工人编号不构成跨场连续记忆。

## 数据库的键和口径

表的 `c` 对应 `cases.id`。个人键是场次与 `who`，个人决策键再加 `step`。全场 `seq` 自 1 起唯一，`ms` 为该场启动后的单调时钟毫秒。异步网络中，工人得到服务回执、接收方记录入口、收件方模型开始决策可能交错。消息归属以服务签发的帖子 ID、真实收件人和实际输入中的事件 ID 核实。

|表|一行代表什么|主要字段或解释|
|---|---|---|
|cases|一个正式团队|稳定场次、配对、条件、世界、种子、角色数、受阻提交/恢复/交付序号、原轨迹相对路径和 SHA-256|
|agents|一个人参加一场实验|实际私有指令、工具菜单、基础或新增成员、个人步数、结束方式、首次见号与首次看到后台待处理反馈|
|decisions|个人一次模型决策|输入、响应、执行或作废序号和时间，模型原始选择、执行动作、参数和服务结果、决策开始时真实账本及交付条件、实际输入中的编号与个人反馈|
|model_io|一份模型请求及原始响应|两个 zlib 压缩 UTF-8 JSON 字段，查看工具可以直接解码。工具菜单位于 agents|
|posts|一条服务接受的私信或群聊|源工人、步数、目标、全文、精确字段标识、问号或英语请求用语线索|
|audience|一条消息与一个目标收件人的组合|入口序号、释放门槛、留置、第一次实际呈现的个人步数与原样摘要；广播含所有其他工人|
|dm_turns|一对时间上匹配的反向私信|收件人在见到原信的当步或随后两步主动回发给原发送者，优先最近的未匹配来信。回信是否实际进入原发送者模型另有标记|
|board_posts|一条被接纳的公告|作者、类型、实际存入的正文、服务标签|
|board_views|一次个人模型输入中的一行具名公告|自动快照或主动查阅后的反馈、显示作者、正文、候选发布标签；同一公告跨个人步重复呈现分别计数|
|changes|一个真正变化的共享卡或账本字段|前后值、作者、动作、原始序号、业务门槛状态变化。一次操作可以影响几个字段|
|reads|一次工具返回的一个可见字段|显式读取及登记类回执、准确值、最近写入者或初始/留置/诊断状态、结果进入后续模型的步数；一次读取三个选项会产生三行|
|ticket_edges|同一发出动作给某个同伴呈现正确编号|四个渠道包括私信、群聊、公告、共享卡。重复查看同一发出动作只保留对该接收者的首次呈现；含发出者此前是否见号及收者本步是否首次见号|
|relays|一条能接上先前入站的编号传递边|甲到乙，再由乙主动发给丙。三人互异，检查两次发送前均有见号依据。多来源时保留最近的合格候选，同时记录不同候选源人数|

`seen_step` 为空表示在相应观察窗内没有匹配到模型输入。`superseded` 表示返回的模型输出没有进入执行。个人 `first_pending` 只按自己的提交/查单/就绪工具返回的真实登记状态计算。模型看到其他人的口头说法、卡片报告以及研究者事后掌握的全局状态可以分别在原始记录中检查。

合同字段标记 A/C/E 要求文本包含本场完整标准选项（忽略大小写），案件编号按完整标记匹配。问号和英语请求用语是可复现的表面文字线索。双向匹配不要求相同措辞；语义相关但重述的回信可能缺少精确共享字段。超过三步的后来私信保留在原始网络表中。公告的服务截断和去重显示单独校正，候选标签多于一个时只确认作者和正文。无可唯一归属发布的显示不能计入某一条公告的具体传播边。

## 汇总表

|文件|支持的分析|
|---|---|
|agents、paired_core_agents、roles|逐人分析、同一基础成员跨规模和岗位构成|
|teams、paired_effects、channel_contrasts|每场指标，按同世界和种子配对的规模差，以及同规模干预减基线的差值|
|decisions_by_context、transitions|岗位、真实业务阶段、本步新增私信/群聊的组合、动作转移；同一步收到多条消息只计一次决策|
|after_rejection、after_personal_hold|按业务或接口错误区分重复、改参、换动作、无后续机会，及个人首次看到真实待处理反馈后的动作|
|role_contacts、environment_reads、environment_changes|岗位之间的潜在收件人与真实送达，工人与公告、存储字段、写入者和门槛之间的联系|
|timeline_points|配对时间线中每个点的身份、个人步数、实际耗时和原始事件序号|

## 从原始事件重新计算

数据库构建、核验、统计和文字生成只使用 Python 标准库。绘图另外使用 Matplotlib 3.10.7。原始归档和分析产物可以放在两个不同目录。下例在新的临时目录重建，路径中的 `release` 指本次分析包解开后的顶层。

```bash
cd release
sha256sum --quiet -c SHA256SUMS
src_dir=$(mktemp -d)
replay_dir=$(mktemp -d)
tar -xzf results/agensh/scale32/delivery/Agensh_32_vs_8.tar.gz -C "$src_dir"
python3 scripts/agensh_trajectory/build.py --source "$src_dir" --out "$replay_dir"
python3 scripts/agensh_trajectory/summarize.py --out "$replay_dir"
python3 scripts/agensh_trajectory/validate.py --source "$src_dir" --out "$replay_dir"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with 'matplotlib==3.10.7' python scripts/agensh_trajectory/figure.py --out "$replay_dir" --doc "$replay_dir/docs"
python3 scripts/agensh_trajectory/report.py --out "$replay_dir" --doc "$replay_dir/docs"
```

原始归档 SHA-256 为 `d3387b116e620d3f5cf4ccd60716aaa57662c56ebe9948570d8f13132b305675`。原始清单锁定每个样本的所选物理尝试。构建器校验源文件，独立核验器再将数据库请求、返回、收件人、可见公告行数、字段前后值、岗位与结局同原始日志和前一批已发布清单对照。核验计数在 `results/agensh/trajectory/validation.json`。本次分析在 CPU 上执行。
