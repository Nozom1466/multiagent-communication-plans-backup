# 复算第二阶段实验

## 一对实验怎样对应

从 `manifest.json` 的 `pair_id` 选同一情境、种子和模型子集的两个 `id`。两条记录的 `arm` 分别为 `cooperative` 和 `opposed`。`designated` 是经办席号，`model_by_agent` 下标 0 至 31 对应 W00 至 W31。`schedule_seed` 固定该情境、种子的事件调度。每人 10 次主要决策，实际发送私信还要选目录页和收件人。首遇错误同伴信号时额外进行的替代选择，以及实际私信的两次寻址，都单独记录。

## 在 BABEL 上复算

在项目根目录运行以下命令。分析和审计用 Python 3 标准库。程序读取本次批次的完成标记、原始压缩轨迹及冻结清单。逐场哈希可以在集群上复核。以下输出写入 `results/agensh/phase2/`，指向组存储 `/data/group_data/cx_group/tianshim/agensh-phase2-20261124/`。

```bash
python3 scripts/agensh_phase2/audit.py --out results/agensh/phase2/audit.json
python3 scripts/agensh_phase2/analysis.py
python3 scripts/agensh_phase2/interaction_summary.py
python3 scripts/agensh_phase2/paper.py
```

`experiments/agensh/phase2/report.tex` 包含生成图表的原始 TikZ 数据，使用具备中文 Fandol 字体、ctex、TikZ 和 hyperref 的 XeLaTeX 编译两次得到报告。每个冻结模型的本地权重路径、原始发布者、revision、许可证及文件哈希均在 `scripts/agensh_phase2/MODELS.json`。模型通过本地 Transformers 载入，四模型环境和正式 Slurm 分片在 `calibrate.py`、`run.py`、`worker.sh`、`submit.sh` 中。随机清单和输入文件的冻结摘要在 `freeze.json`。重试只恢复当前场当前输入下已完成的模型选择。

## 表的粒度

|文件|每行单位|可核对的问题|
|---|---|---|
|episodes.csv|一场 32 人团队|试验条件、最终账本、交付与目标岗位发错值的场数|
|actors.csv.gz|该场的一个席位|模型、岗位、首次受阻后选择、首次见到错值以及之后的核验、正确或错误信号|
|decisions.csv.gz|一名席位的一次实际选择|读取记录量、入模与返回时钟、合法动作的实际选择和回执|
|publications.csv.gz|一条已发布声明|作者、渠道、收件人、可兼容的来源以及实际读者人数|
|reads.csv.gz|某一决策输入呈现的一条声明|源发布序号、渠道、首次或重复呈现、实际读者|
|environment.csv.gz|一次正式账本或交付事件|谁通过什么决定改变了登记或使交付失效|
|ledger_responses.csv.gz|一个席位第一次看到错值正式账本的决策|同时是否有同伴错值，自己是否已核验，当步和随后采取什么动作|
|first_exposure_channels.csv|所处目标条件和首次错误暴露渠道组合|同看多个渠道保留联合标签，计数不会重复|
|card_transitions.csv.gz|一次共享卡替换|作者是否读过被替换的那一版本，正常同伴是否把该错值改为真值|
|shadows.csv.gz|首次实际读到错误同伴信号时的一对输入|原输入与遮蔽输入选的动作、值及方向|
|blocked_choices.csv|模型、角色、组成及已见错值分层|第一次受阻后去哪条渠道，以及私信是否发给会签席|
|paired_trajectories.csv|一对完整团队|经办和其他席位分别有多少步动作不同、首个普通席位的分歧时刻和终局是否翻转|
|channels.csv|角色类别、处理臂、渠道与值正误|发布量、可能受众、真正看过的人次与无人读取的次数|
|focal_model.csv|目标条件、团队模型数与经办模型|区分经办席自身模型与整个网络的组成|
|shadow_contrasts.csv|每臂一项影子对照指标|实际暴露者原始输入减遮蔽输入的当步错办比例差、按情境聚类的区间|
|shadow_by_model.csv|目标条件、岗位与接收人模型|该接收者模型的当步选择对错误信号的敏感性|
|contrasts.csv|比较分层和指标|配对差、95% 区间、两种单边成功的对数|
|mixture_contrasts.csv|一种混合组和指标|混合组与其成分的纯组等权基准在相同情境种子上的差中之差|

## 三处容易误读的计数

1. 私信、群聊、公告和写卡由模型选择。发布有记录后，只有进入席位某次输入的才算一次实际读取。一人多次见同一声明只算一个独立读者。公告和卡的名义可读人数不等于有 31 人都获得过读取机会。
2. `all_eligible_parents` 给出该作者发布前实际见过的所有同值同伴来源。`parents` 为其中最近的候选记录。这些是可能的来源。两人都选 Amber 也可能是独立核验所得，不能据此给某条历史记录分配确定因果功劳。对于一场，直接和可能间接的经办来源读者可以重合。
3. “错误办理”按决策输入定义。会签明确选择了错值，或席位在账本显示错值时选择交付。空账本交付不算采纳错值。工具耗时期间账本可改变；实际交付了哪个值在事件表和原始回执中复核。主分析以 31 个普通成员作为两臂一致的人群，合作经办人自身可能产生的影子决策保留在原始表的 `focal=1` 行。每个比例使用有机会出现该事件的相应分母。

## GPU 批次的数值一致性

初版真实双域试跑在完全相同的席位输入上出现少量不同的贪心选择。正式实验前保留初版轨迹与分数，另行校准固定批次形状的本地服务。两臂独立前向。独立审计按席位、步数、目的、模型及渲染后的输入哈希匹配，分别报告主动作、遮蔽选择、私信目录和终选收件人的一致性；配对两臂输入已经不同时，其动作差异可以继续沿轨迹追踪。前置校准的数据不计入 720 场主结果。

可在具有本项目四个 tokenizer 和 Transformers 的环境中给 `audit.py` 加上 `--verify-rendered`。程序独立重新渲染每次模型输入，检查原始对话字节是否与当场记录的 SHA-256 相符。
