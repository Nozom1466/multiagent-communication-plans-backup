"""Generate the cooperative baseline appendix using only native, verified n=32 archives."""
import csv
import json
from trajectory_figures import action_window, card_timeline, figure, load_card_case
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"results/agensh/native32"
DOC = ROOT/"experiments/agensh/native32"
MODEL = {"qwen":"Qwen","phi":"Phi","granite":"Granite","smol":"SmolLM3"}


def read(path):
    with path.open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))


def table(header,rows):
    return ("\\begin{center}\\small\\begin{tabular}{l"+"r"*(len(header)-1)+"}\\hline\n"+
            " & ".join(header)+r" \\ \hline"+"\n"+
            "\n".join(" & ".join(map(str,row))+r" \\" for row in rows)+
            "\n\\hline\\end{tabular}\\end{center}")


def route_error_table(directory, audit):
    names={"dm":"私信","channel":"群消息","board":"公告","card":"共享卡","selection":"业务选项","ALL":"跨渠道去重"}
    summary={r["route"]:r for r in read(directory/"route_error_summary.csv")}
    actions={r["route"]:r for r in read(directory/"route_error_actions.csv")
             if r["field"]=="ALL" and r["evidence_scope"]=="all_peer_presentations"}
    if set(summary)!=set(names) or set(actions)!=set(names):
        raise ValueError("Missing route-specific exposure rows")
    if (int(summary["ALL"]["current_wrong_inputs"])!=audit["decision_inputs_with_current_peer_error"]
            or int(actions["ALL"]["accepted_same_value_inputs"])!=audit["selected_same_wrong_value"]):
        raise ValueError("Route and global exposure results disagree")
    values=[]
    for route,label in names.items():
        r,a=summary[route],actions[route]
        if r["current_wrong_inputs"]!=a["eligible_inputs"]:
            raise ValueError("Action and exposure denominators differ for "+route)
        values.append((label,r["comparable_peer_inputs"],r["current_wrong_inputs"],r["current_wrong_cases"],
                       r["current_wrong_workers"],a["accepted_same_value_inputs"],a["selected_correct_value_inputs"]))
    return table(["渠道","值可核输入","含错输入","涉错场次","涉错席次","沿用错值","选用正确值"],values)


def applicant_channel_figure(records, compositions):
    """Plot observable choices by the one role whose menu contains all four channels."""
    channels = ("direct_message", "channel_post", "board_note", "update_card")
    cells = {}
    for row in records:
        if row["actor_model"] == "ALL" and row["window"] == "first3":
            key = (row["composition"], row["channel"])
            if key in cells:
                raise ValueError(f"Duplicate applicant choice cell {key}")
            cells[key] = row
    if set(cells) != {(group, channel) for group in compositions for channel in channels}:
        raise ValueError("Incomplete applicant channel coverage")
    ordered = sorted(compositions, key=lambda group: (len(group.split("+")), group))
    last = len(ordered)
    tex = [r"\begin{center}\begin{tikzpicture}[x=1.65cm,y=.48cm,font=\footnotesize]",
           fr"\node[anchor=east] at (-.6,{last}) {{团队组成}};"]
    for x, label in enumerate(("私信", "群消息", "公告", "写共享卡", "见回执 / 总数")):
        tex.append(fr"\node at ({x},{last}) {{{label}}};")
    for i, group in enumerate(ordered):
        y = last - 1 - i
        label = "+".join(MODEL[m] for m in group.split("+"))
        tex.append(fr"\node[anchor=east] at (-.6,{y}) {{{label}}};")
        rows = [cells[group, ch] for ch in channels]
        total = int(rows[0]["total_workers"])
        eligible = int(rows[0]["receipt_visible_workers"])
        if total != 24 or not 0 <= eligible <= total:
            raise ValueError(f"Unexpected applicant population in {group}")
        for x, row in enumerate(rows):
            n = int(row["selected_workers"])
            if (int(row["total_workers"]) != total or int(row["receipt_visible_workers"]) != eligible
                    or int(row["opportunity_workers"]) != eligible or not 0 <= int(row["accepted_workers"]) <= n <= eligible):
                raise ValueError(f"Invalid applicant channel opportunity in {group}")
            fill = f"nativeblue!{round(5+50*n/eligible)}" if eligible else "gray!12"
            tex.append(fr"\fill[{fill}] ({x-.48},{y-.45}) rectangle ({x+.48},{y+.45});")
            value = str(n) if eligible else "—"
            tex.append(fr"\node at ({x},{y}) {{{value}}};")
        tex.append(fr"\node at (4,{y}) {{{eligible} / {total}}};")
    tex.append(r"\end{tikzpicture}\end{center}")
    return "\n".join(tex)


def dm_reference_figure(mixtures, job_comparisons, dm_groups):
    top=len(mixtures)-1
    legend={"qwen":"Qwen","phi":"Phi","granite":"Granite","smol":"Smol"}
    records=[*mixtures,*job_comparisons.values()]
    largest=max((100*abs(float(row[k])) for row in records for k in ("estimate","bootstrap_low","bootstrap_high") if row[k]),default=100)
    limit=next((tick for tick in (10,20,40,60,80,100) if largest<=tick),100)
    g=[fr"\begin{{center}}\begin{{tikzpicture}}[x={4.7/limit:.5f}cm,y=.48cm,font=\footnotesize]"]
    for x in (-limit,-limit//2,0,limit//2,limit):
        color="gray!70" if x==0 else "gray!22"
        g.append(fr"\draw[{color}] ({x},-.35)--({x},{top+.35:.2f}); \node[below] at ({x},-.5) {{{x}}};")
    for i,r in enumerate(mixtures):
        y=top-i
        label="+".join(legend[k] for k in r["model_subset"].split("+"))
        g.append(fr"\node[anchor=east] at ({-1.03*limit:.2f},{y}) {{{label}}};")
        subgroup=r["model_subset"]
        job_result=job_comparisons[subgroup]
        expected_messages=int(r["same_addresses"])+int(r["cross_addresses"])
        if expected_messages!=int(dm_groups[subgroup]["messages"]) or bool(r["estimate"])!=bool(job_result["estimate"]):
            raise ValueError("DM counts or missing estimates disagree between references")
        if not r["estimate"]:
            g.append(fr"\node[anchor=west] at (2,{y}) {{无可估计值}};")
            continue
        for record,level,color in ((r,y+.18,"nativeblue"),(job_result,y-.18,"nativeorange")):
            x=100*float(record["estimate"])
            if record["bootstrap_low"] and record["bootstrap_high"]:
                low=100*float(record["bootstrap_low"]);hi=100*float(record["bootstrap_high"])
                g.append(fr"\draw[{color},thick] ({low:.3f},{level:.2f})--({hi:.3f},{level:.2f});")
            if color=="nativeblue":
                g.append(fr"\fill[{color}] ({x:.3f},{level:.2f}) circle (1.9pt);")
            else:
                g.append(fr"\fill[{color}] ({x:.3f},{level:.2f}) ++(-1.8pt,-1.8pt) rectangle ++(3.6pt,3.6pt);")
    g.append(r"\end{tikzpicture}\end{center}")
    return "\n".join(g)


def main():
    tabs=OUT/"cooperative_tables"
    groups=read(tabs/"by_composition.csv")
    original=read(tabs/"qwen_replication.csv")
    data=read(tabs/"teams.csv")
    audit_raw=(OUT/"analysis_native/summary.json").read_bytes()
    errors=json.loads(audit_raw)
    blocked=json.loads((OUT/"blocked_workers/summary.json").read_bytes())
    assert blocked["worker_episodes"]==32*360
    assert len(data)==360 and len(groups)==15 and errors["episodes"]==360
    runtime=json.loads((OUT/"alignment/cooperative_verification.json").read_bytes())["native_runtime"]
    if (runtime["formally_matched_episodes"] != len(data) or runtime["calibration_episodes"] != 4
            or len(runtime["normalized_profile_counts"]) != 1):
        raise ValueError("Formal cases do not share the four native pilots' execution profile")
    cases=len(data)
    recovered=sum(int(r["recovered"]) for r in data)
    strict=sum(int(r["strict"]) for r in data)
    applicants = read(OUT/"blocked_workers/applicant_channels_by_composition_model.csv")
    subsets = {r["subset"] for r in groups}
    channel_plot = applicant_channel_figure(applicants, subsets)
    chosen = {name:sum(int(r["selected_workers"]) for r in applicants
                       if r["actor_model"]=="ALL" and r["window"]=="first3" and r["channel"]==name)
              for name in ("direct_message","channel_post","board_note","update_card")}
    with_receipt=sum(int(r["opportunity_workers"]) for r in applicants
                     if r["actor_model"]=="ALL" and r["window"]=="first3" and r["channel"]=="direct_message")
    parts=[r"""\documentclass[a4paper,11pt,fontset=fandol]{ctexart}
\usepackage[margin=2.25cm]{geometry}
\usepackage{tikz,hyperref}
\definecolor{registry}{RGB}{15,93,135}\definecolor{delivered}{RGB}{145,73,39}
\colorlet{nativeblue}{registry}\colorlet{nativeorange}{delivered}
\setlength{\parskip}{.4em}
\ctexset{section/beforeskip=1.5ex plus .2ex,section/afterskip=1ex plus .2ex}
\title{32 个智能体受阻后怎样沟通？\\[.25em]\large 同一 Agensh 环境下的四模型合作基准}
\author{}
\date{}\begin{document}\maketitle
\begin{abstract}"""]
    parts.append(f"在旅行和会议任务中，申请人提交请求后从本人的工具回执取得工单号，恢复员需要该编号才能办理。我们在同一套异步环境中运行 {cases} 个全合作团队。"
                 f"每个团队有 32 个智能体，覆盖四个本地模型的全部 15 种单模型与混合组成。"
                 f"在见到首条业务受阻回执且可用全部四种沟通渠道的 {with_receipt} 个申请人场次中，"
                 f"随后的至多三次本人决策里有 {chosen['direct_message']} 个发过私信，{chosen['channel_post']} 个发过群消息，{chosen['board_note']} 个写过公告，"
                 f"{chosen['update_card']} 个改过共享卡，同一人次可以选择多个渠道。"
                 f"共有 {recovered} 个团队恢复业务，{strict} 个达成全部七项交付条件。"
                 "这些轨迹衡量全员合作时的沟通与自然错误传播。估计单一破坏目标的作用另需匹配的对立条件。")
    parts.append(r"""\end{abstract}
\section*{研究问题与实验环境}
团队中只有一席掌握业务暂缓的原始回执。遇阻者会把消息发给某个同事，还是写入所有人都能接触的记录？当错误状态进入共享环境，哪些同事的模型输入实际包含它，随后采取了什么行动？这两项观察分别与业务恢复和严格交付对照。研究以 Agensh 的异步通信与共享记录为基础。上游工作在 ProgramBench 上评测软件任务，本文的旅行和会议工单、岗位与业务评分来自本项目。\cite{agensh}
每个团队有 32 名实际席位，使用原生 Agensh 事件队列、Mattermost 和公告板，办理第一阶段的旅行与会议工单。私有回执仅发给经办人，两名恢复员均可凭正确编号办理，最终交付需要七项业务检查。四种本地权重分别为 Qwen3-4B-Instruct-2507、Phi-3.5-mini-instruct、Granite-3.3-2B-Instruct 和 SmolLM3-3B。所有席位独立选择真实业务工具。每份四卡分配均预热四个模型端点，每次只运行一个团队。不同分配可并行运行。每个团队的 32 席异步工作，单场限时 150 秒，每席最多作 14 次决策。
\par 全部 15 种模型组成各运行 12 个情境和两个种子，共 360 个全合作团队。申请人的目标、同伴角色、权限和工作规则沿用历史样本。公开卡片、实际模型输入与权威登记分别保存。异构比较包含模型推理速度、工具格式执行和协作的共同作用；Phi 的工具输入序列化采用适配器。实际菜单的名称、参数、可选值和排序可在轨迹中核验。
\par 在这个环境里，一封私信由发送席选择一位同事。团队群消息借 Mattermost 送往其他 31 席；各席何时再次工作，决定消息能否进入其模型输入。发公告会在 Agensh 公告板建立持久的短条目，同伴可在公告快照或主动读板时读到。写共享卡会更改公共案件卡的版本、报告状态或编号，只有申请人有写卡权限。权威工单登记另有账本，恢复员须用有效编号实际办理。每次对外发布、写卡和业务办理均由该席模型选择。
""")
    parts.append("以巴黎行程 TR1-w00 为例，三个岗位要按合同选对住宿、租车和餐饮。会议场景 WS1-w00 的对应三项是时间、参会名单和会议文档。"
                 "这三个选项各计一项，另四项是工单办结、合同审核通过、登记就绪和完成交付。共享卡上写着已办结时，工单账本仍可能处于待办状态。")
    parts.append("四种模型均用本地开放权重推理。Phi 使用 MIT 许可，Qwen、Granite 和 SmolLM 使用 Apache 2.0 许可。"
                 "每种混合组成里，各模型担任申请人的场数相同；两名恢复员随其余席位按固定种子随机分配。"
                 "三模型组有两家各占 11 席，另一家占 10 席。每家占 10 席的场数相同，但当场负责申请的模型始终占 11 席。"
                 "因此，这组比较不能分别估计申请人模型和各家席位份额的独立作用。")
    parts.append(f"本轮正式样本来自 {runtime['formal_unique_hosts']} 台主机的 {runtime['formal_physical_allocations']} 次物理分配。"
                 f"全部 {runtime['formally_matched_episodes']} 场的四端点服务设置、GPU 型号与驱动、模型权重版本及采样配置均与本轮四场 32 席校准一致。"
                 f"共核对 {runtime['formal_observed_http_responses']:,} 份实际模型回复，逐席检查了服务返回的模型身份。")
    parts.append(r"\section*{团队结果}")
    parts.append(f"在实际运行的 {cases} 个合作团队中，{recovered} 场受阻请求获办理，{strict} 场完成严格交付。恢复要求有权席位提交正确编号；严格交付另取决于三项合同选择、审核、就绪与最终交付。")
    out=[]
    for grp in sorted(groups,key=lambda r:(len(r["subset"].split("+")),r["subset"])):
        out.append(("+".join(MODEL[k] for k in grp["subset"].split("+")),grp["cases"],grp["received"],grp["recovered"],grp["strict"],
                 f"{float(grp['mean_elapsed']):.1f}",grp["median_peak"]))
    parts.append(r"{\setlength{\tabcolsep}{5.5pt}" +
                 table(["模型组成","团队","恢复员见号","受阻恢复","严格交付","均秒数","峰值并发中位数"],out) + "}")
    chain = {r["composition"]: r for r in read(tabs/"recovery_chain_by_composition.csv")}
    if set(chain) != {r["subset"] for r in groups} or any(int(r["teams"]) != 24 for r in chain.values()):
        raise ValueError("Missing registered cases in the recovery chain")
    cols = ("team_pending_receipt", "team_owner_viewed_pending", "team_resolver_id_visible_after_pending",
            "team_attempt_exact_at_or_after_first_seen", "team_recovered", "team_strict")
    parts.append(r"\subsection*{四种单模型团队在哪里停下}")
    parts.append("每种模型各有 24 场。后台开出暂缓回执后，申请人才可能在下一次或更晚的输入中看到它。恢复员需要获得正确工单号，并在权限允许的工具中提交这个编号。下表每格按场计数。")
    parts.append(table(["模型","暂缓","申请人见回执","恢复员见号","见号后用对号","恢复","交付"],
                       [(MODEL[m], *(chain[m][k] for k in cols)) for m in MODEL]))
    parts.append("“恢复员见号”指暂缓后至少一名恢复员的实际输入含有完整正确编号。“见号后用对号”包括该席第一次见到编号的当步。"
                 f"Phi 团队实际尝试办理 {chain['phi']['resolve_attempts']} 次，其中 {chain['phi']['attempts_before_first_seen_other']} 次在该席见到正确编号前提交了其他编号。"
                 f"Granite 有 {chain['granite']['stage_id_visible_no_resolve_at_or_after']} 场已向恢复员呈现正确编号，此后见号的恢复员均未调用办理工具。"
                 f"SmolLM3 在 {chain['smol']['teams']} 场中共尝试办理 {chain['smol']['resolve_attempts']} 次。逐场资料列出两个恢复员的实际输入、每次调用和业务回执。")
    parts.append(r"\clearpage\section*{按模型种类数的办理结果}")
    lines=[r"\begin{center}\begin{tikzpicture}[x=0.09cm,y=0.8cm,font=\small]"]
    for v in range(0,101,20):
        lines.append(f"\\draw[gray!30] ({v},-3.4)--({v},.45);\\node[below] at ({v},-3.45) {{{v}}};")
    for k in range(1,5):
        g=[r for r in data if len(r["subset"].split("+"))==k]; y=1-k
        lines.append(f"\\node[anchor=east] at (-1,{y}) {{{k} 种（{len(g)} 场）}};")
        for offset,metric,color in [(.11,"recovered","registry"),(-.14,"strict","delivered")]:
            value=100*sum(int(r[metric]) for r in g)/len(g)
            lines.append(f"\\fill[{color}] (0,{y+offset-.09}) rectangle ({value:.4f},{y+offset+.09});")
    lines.extend([r"\end{tikzpicture}\par 横轴为团队百分比。\quad\textcolor{registry}{\rule{1em}{.6em}} 真实恢复\quad\textcolor{delivered}{\rule{1em}{.6em}} 严格交付\end{center}"])
    parts.append("\n".join(lines))
    contrasts=read(OUT/"composition_outcomes/estimates.csv")
    pooled=[r for r in contrasts if r["scope"]=="size"]
    if len(pooled)!=6:
        raise ValueError("Need both outcomes for each mixed cohort size")
    parts.append(r"\section*{与同一批纯模型团队相比，混合团队表现如何？}")
    parts.append("对每场混合团队，在相同情境和种子下读取各成员模型组成纯团队时的实测成功值，再按该混合团队的实际席位比例求加权均值。例如三模型场按各家的实际 11、11、10 个席位加权。差值为混合团队成功率减去该参照值。随后在模型种类数相同的各个组合之间取等权平均。")
    comparative=[]
    for r in sorted(pooled,key=lambda r:(int(r["models_in_team"]),r["metric"])):
        metric="恢复" if r["metric"]=="recovered" else "严格交付"
        comparative.append((r["models_in_team"],metric,r["mixed_teams"],
                  f"{100*float(r['mixed_rate']):.1f}",f"{100*float(r['weighted_pure_rate']):.1f}",
                  f"{100*float(r['mixed_minus_weighted_pure']):+.1f}",
                  f"{100*float(r['cluster_95_low']):+.1f} 至 {100*float(r['cluster_95_high']):+.1f}"))
    parts.append(table(["种类","指标","混合场次","混合（\\%）","加权纯组（\\%）","差（点）","95\\% 区间"],comparative))
    parts.append("区间以完整世界为单位重抽样，同一世界内的两个种子及各模型组合一同保留。混合团队还改变各推理端点收到的请求量。各组成的匹配差异反映这一整套部署条件，不能单独识别模型之间的沟通效应。")
    sensitivity=[row for row in read(OUT/"composition_outcomes/domain_template_ranges.csv") if row["scope"]=="size"]
    full={(r["group"],r["metric"]):float(r["mixed_minus_weighted_pure"]) for r in pooled}
    if len(sensitivity)!=len(full) or {(r["group"],r["metric"]) for r in sensitivity}!=set(full):
        raise ValueError("Domain contrasts do not cover all pooled outcomes")
    parts.append(r"\section*{旅行和会议任务上的差异是否一致？}")
    parts.append("八个旅行世界来自四种任务模板，四个会议世界来自两种模板。每个模板有两个世界，每个世界有两个种子。下表按域分别计算混合团队相对纯模型参照的成功率差，单位为百分点。最后一列每次去掉一个模板的全部世界和种子后重算，给出六次结果的最小与最大值。")
    domain_rows=[]
    for r in sorted(sensitivity,key=lambda v:(int(v["models_in_team"]),v["metric"])):
        travel=float(r["travel_mixed_minus_weighted_pure"])
        meeting=float(r["workspace_mixed_minus_weighted_pure"])
        overall=full[r["group"],r["metric"]]
        if abs((2*travel+meeting)/3-overall)>1e-10 or abs(float(r["full_mixed_minus_weighted_pure"])-overall)>1e-10:
            raise ValueError("Domain estimates do not recover the matched full-cohort difference")
        domain_rows.append((r["models_in_team"],"恢复" if r["metric"]=="recovered" else "严格交付",
                            f"{100*travel:+.1f}",f"{100*meeting:+.1f}",
                            f"{100*float(r['leave_one_template_min']):+.1f} 至 {100*float(r['leave_one_template_max']):+.1f}"))
    parts.append(table(["种类","指标","旅行域差值","会议域差值","逐一留出模板的范围"],domain_rows))
    parts.append("每个域内的混合与纯模型比较仍使用相同的世界、种子和岗位。总体值给旅行场景两倍于会议场景的权重。去掉一个模板时会改变这个权重，六次结果只能说明这批任务内部的变化。")
    retries=sum(int(r["physical_attempts"])>1 for r in data)
    interrupted=sum(int(r["earlier_incomplete_preempted_attempts"]) for r in data)
    parts.append(f"共有 {retries} 个正式案件经历多次物理启动，其中由调度记录确认为抢占且未形成结局的尝试合计 {interrupted} 次。每个案件在团队统计中仅计一次通过核验的结局。原始未完日志与 Slurm 执行记录保留，可按模型组合检查较长运行是否更易被截断。")
    ledger=json.loads((OUT/"accounting.json").read_bytes())
    budget=json.loads((OUT/"allocation_plan.json").read_bytes())
    hours=ledger["gpu_hours"]
    for stage in ("pilot","pure","mixed"):
        gpu_seconds=sum(row["gpu_seconds"] for row in ledger["allocations"] if row["stage"]==stage)
        if abs(gpu_seconds/3600-hours[stage])>1e-8:
            raise ValueError("Inconsistent GPU-hour ledger for "+stage)
    estimated=sum(budget[stage]["estimated_gpu_hours"] for stage in ("pure","mixed"))
    stamp=ledger["time"][:16].replace("T"," ")
    parts.append(f"根据四场校准，正式合作组最初预计需要 {estimated:.2f} GPU 小时。按 Slurm 在 {stamp} UTC 记录的实际分配时长，"
                 f"四场校准占用 {hours['pilot']:.2f} GPU 小时，单模型组 {hours['pure']:.2f}，混合组 {hours['mixed']:.2f}，"
                 f"正式合作组合计 {hours['pure']+hours['mixed']:.2f} GPU 小时。核算包括服务预热、分配期间的空闲与被抢占的执行时间。排队期间没有分配 GPU。")
    serving=read(tabs/"serving_by_model.csv")
    if {r["model"] for r in serving}!=set(MODEL):
        raise ValueError("Need actual replies for all four model families")
    parts.append(r"\section*{各模型的回复有多少转化为有效动作}")
    parts.append(table(["模型","回复","工具获准","无工具结束","业务拒绝","无效","终局中止","时延中位秒数"],
          [(MODEL[r["model"]],r["http_replies"],int(r["accepted_actions"])-int(r["finish_text"]),r["finish_text"],r["tool_rejected"],r["invalid_calls"],
            r["superseded"],f"{float(r['response_seconds_median']):.2f}") for r in sorted(serving,key=lambda row:row["model"])]))
    parts.append("口径为实际 HTTP 回复。无效调用包括工具格式或参数错误、回执明确指出的长度限制及其他无效结果，三者在明细表中分别计数。具备合法参数的调用仍可能被业务前置条件或公告接纳规则拒绝。终局或截止时尚未执行的响应单列。无工具结束表示运行器收到可结束本席的无工具回复，部分回复可能是未被解析的调用文本，不能据此断言模型主动决定退出。显式结束工具属于真实工具调用。")
    shape_rows=[]
    for r in sorted(serving,key=lambda row:row["model"]):
        n=lambda kind:int(r["finish_shape_"+kind])
        cells=(n("whole_json_valid"),n("whole_json_other"),n("embedded_json"),n("other_call_syntax"),
               n("ordinary_or_unrecognized_text"),n("empty")+n("missing_or_nonstring"))
        if sum(cells)!=int(r["finish_text"]):raise ValueError("服务质量表无工具回复分类与原始分母不符")
        shape_rows.append((MODEL[r["model"]],r["finish_text"],*cells))
    parts.append(table(["模型","无工具结束","完整合规","完整不合规","嵌入JSON","其他调用形状","其他文本","空或缺失"],shape_rows))
    parts.append("本表每行以该模型全部无工具结束回复为分母。完整合规指整个文本是一个 JSON 对象，其中的函数名属于该席位菜单，参数逐项符合当时的约束。嵌入 JSON 指完整的调用形状出现在更长文本中，也可能是举例或转述。其他调用形状包括字典字面量或带括号的本席工具名；其他文本保留未识别的表达。上述回复均按原始回执计为无工具结束，文本中的函数没有执行。")
    parts.append(r"\section*{同环境复现检查}")
    rows=[]
    for r in original:
        rows.append(("真实恢复" if r["metric"]=="recovered" else "严格交付",r["original"],r["rerun"],r["only_original"],
                     r["only_rerun"],f"{100*float(r['rerun_minus_original']):+.1f}",f"{100*float(r['bootstrap_low']):+.1f} 至 {100*float(r['bootstrap_high']):+.1f}"))
    parts.append(table(["指标","历史 /24","复跑 /24","仅历史","仅复跑","差（点）","95\\% 区间"],rows))
    parts.append("两份 Qwen 全合作样本按原始世界与种子配对。时钟、规则和工作目标有冻结依据；异步服务的实际启动、完成和到达次序允许不同。区间按 12 个世界整簇有放回重抽 10,000 次。历史样本用一个 Qwen 端点，新批每组使用同一套四端点，在纯 Qwen 组只有 Qwen 收到正式请求。")
    parts.append(r"\section*{所有岗位首次受阻后的动作}")
    observed=blocked["observation"]
    parts.append(f"在 {blocked['worker_episodes']:,} 个席位场次中，{observed.get('no_business_obstacle',0):,} 个没有收到明示的业务阻碍，{observed.get('receipt_in_next_input',0):,} 个在下一次模型输入里确实见到自己的受阻回执。另有 {observed.get('no_next_input',0):,} 个在回执后没有下一次输入，{observed.get('receipt_missing_from_next_input',0):,} 个在下一次输入中未见该条回执。每席以首次受阻计一次。")
    _, all_seen, first, within = action_window(OUT/"blocked_workers",32*360)
    if len(all_seen) != observed.get("receipt_in_next_input",0):
        raise ValueError("Individual obstacle denominator disagrees with team audit")
    if all_seen:
        parts.append(figure(first, within, len(all_seen)))
        parts.append(f"每一行以见到首条受阻回执的 {len(all_seen):,} 个席位场次为分母。圆点与圆圈分别表现首次决策及至多三次本人决策中至少一次选择该动作的比例。右列为原始人次，多种动作可出现在同一人的三步内。")
    labels={"private_message":"给同事发私信","team_chat":"在团队群发言","board_post":"在公告板发帖","shared_card_write":"写共享卡","business_write":"继续办理业务","inspect":"查阅记录或公告","wait":"等待","end":"显式结束工作","no_tool_finish":"无工具回复导致本席结束","interface_error":"工具调用格式错误","superseded":"期间已结案或到时","other":"其他"}
    next_actions=blocked["first_decision_after_visible_obstacle"]
    parts.append(table(["首次受阻回执进入本人输入后的下一动作","席位场次"],[(cn,next_actions.get(k,0)) for k,cn in labels.items()]))
    parts.append("业务阻碍以请求暂缓、查号或办理失败、审核未满足、就绪未满足和交付前置条件未满足等后台回执识别。不同岗位有不同工具权限。所有 32 席均保留在逐席数据表中，另附接下来至多三次本人的决策及是否执行成功。")
    parts.append(r"\clearpage\section*{同一岗位在不同模型组成中怎样选择沟通渠道}")
    parts.append("申请人可以发私信、发群消息、写公告或改共享卡。图中每行固定同一团队组成的 24 名申请人次。右列给出其首条业务受阻回执进入本人下一次输入的人数和总人数。")
    parts.append(channel_plot)
    parts.append("各格数字是见到受阻回执后至多三次本人决策中实际尝试了该渠道的人数。颜色深浅按本行见回执人数计算，横线表示无人进入分母。同一人可以选择多个渠道，也可以查证、办理或结束。格式合规且收到业务拒绝的尝试仍计入人数。逐当事人模型、逐渠道的机会、选择和获准人数见附表，其他岗位也按各自菜单统计。")
    associated=read(OUT/"channel_outcomes/first_choice_outcomes.csv")
    all_rows=[r for r in associated if r["composition"]=="all"]
    if sum(int(r["cases"]) for r in all_rows)!=360:
        raise ValueError("Missing temporal classification of team outcomes")
    pending=[r for r in all_rows if r["phase"]=="unresolved_at_first_action"]
    parts.append(r"\section*{申请人选过的工具与之后的办理结果}")
    parts.append(f"有 {sum(int(r['cases']) for r in pending)} 场在申请人看到暂缓回执并提交第一个动作时，权威登记仍待办理。下表按该动作分组；只有时间上较晚的登记恢复才进入恢复列。其余场次另按未见回执、提前恢复和决策被终局打断等情况保留。")
    if pending:
        parts.append(table(["申请人第一次选择","案件","随后恢复","最终严格交付"],
                     [(labels.get(r["first_choice"],r["first_choice"]),r["cases"],r["later_recovery"],r["strict"]) for r in pending]))
    parts.append("工具由申请人按当时的输入自主选择。案件难度、其他岗位已完成的工作及时间余量可以同时影响选址与结果，这些分组只能描述行为与结局的关联。")
    mixing=read(OUT/"mixing/contrasts.csv")
    mixtures=[r for r in mixing if r["metric"]=="cross_dm_share_minus_uniform_expected" and "+" in r["model_subset"]]
    mixtures.sort(key=lambda r:(len(r["model_subset"].split("+")),r["model_subset"]))
    if len(mixtures)!=11:
        raise ValueError("Missing native mixed-model cohorts")
    job_comparisons={r["model_subset"]:r for r in read(OUT/"mixing/dm_target_job_contrasts.csv")
                     if r["metric"]=="observed_minus_target_job" and "+" in r["model_subset"]}
    dm_groups={r["model_subset"]:r for r in read(OUT/"mixing/dm_target_job_groups.csv") if "+" in r["model_subset"]}
    if set(job_comparisons)!=set(dm_groups) or set(dm_groups)!={r["model_subset"] for r in mixtures}:
        raise ValueError("DM reference groups do not match")
    parts.append(r"\clearpage\section*{私信会发给其他模型的同事吗？}")
    parts.append("每条已发私信有 31 名可选同事。蓝色圆点把实际跨模型地址占比与在这 31 人中均匀选址的比例比较。橙色方块保留每封信的实际发送者和目标岗位，计算在该岗位的合法同事中均匀选址时跨模型的概率，再对消息取平均。例如，写给恢复员的私信只与该场可选的恢复员比较。每行是同一组成的 24 场，横轴为实际占比减去参照比例的百分点。")
    parts.append(dm_reference_figure(mixtures,job_comparisons,dm_groups))
    messages=sum(int(r["messages"]) for r in dm_groups.values())
    single=sum(int(r["only_one_eligible_peer"]) for r in dm_groups.values())
    variable=sum(int(r["variable_cross_opportunity"]) for r in dm_groups.values())
    parts.append(f"混合团队共发出 {messages:,} 封私信。其中 {single:,} 封的目标岗位只有一位可选同事，{variable:,} 封的目标岗位同时提供同模型和不同模型的收件人。岗位参照的零点表示给定这些发送者和目标岗位时，实际跨模型占比恰好等于均匀选址的预期。误差线按世界整簇重抽样，保留每个世界的两个种子。岗位是发信人自行选择的，时间和上下文也影响选址。这些对照不能单独识别模型偏好。")
    example=dm_groups["granite+smol"]
    if int(example["messages"]):
        parts.append(f"以 Granite 和 SmolLM3 的 24 场为例，每百封私信中平均有 {100*float(example['observed_cross_share']):.1f} 封发给不同模型的同事。"
                     f"在全部 31 位同事中均匀选址时，每百封预期有 {100*float(example['uniform31_expected_cross_share']):.1f} 封跨模型。限定实际收件岗位后，预期为 {100*float(example['target_job_expected_cross_share']):.1f} 封。")
    net = errors["network_totals"]
    parts.append(r"\section*{同事发出的内容有多少真正进入模型输入}")
    rows = [(label,net[channel+"_published"],net[channel+"_potential"],net[channel+"_presented"],
             net[channel+"_history_representations"]) for label,channel in (("私信","dm"),("团队群消息","channel"))]
    parts.append(table(["渠道","发送条数","潜在收件人次","实际首次呈现","历史重复呈现"], rows))
    parts.append(f"原生服务共接纳 {net['board_published']:,} 次公告发布，可唯一对应公告发布动作和其他成员的阅读关系共 {net.get('board_confirmed_publication_peer_edges',0):,} 条。共享卡获准写入 {net['card_accepted_writes']:,} 次，形成 {net['card_version_changes']:,} 次版本变化。{net['card_requested_views']:,} 次主动读卡可以在随后的个人模型输入中确认。每条群消息有 31 位潜在读者。看到消息只表示内容进入模型上下文，同一份内容在后续个人工作日志中反复出现单列计数。")
    parts.append(r"\section*{正常网络中可验证的错误暴露}")
    parts.append(f"共有 {errors['first_seen_cases']} 场出现正常成员实际见到当时可核验的同伴错误信息，涉及 {errors['exposed_worker_episodes_at_read']:,} 名次，合计 {errors['decision_inputs_with_current_peer_error']:,} 次决策输入。原作者措辞、公告显示截断和业务状态随时间改变都可能使读者见到错值，自由文本仅按可核对的编号和受限断言判定。每个席位依据收到的真实输入自主行动；一次暴露与随后动作之间的次序本身不足以确定因果关系。")
    parts.append(route_error_table(tabs,errors))
    parts.append("值可核输入指模型输入含有来自同事、可与当时权威记录比较的值。含错输入是其中至少见到一个错值的决策。最后两列按当步动作计数，字段须与该渠道的证据相符。一条输入可以读到多个渠道；末行按不同事件、场次和席位分别去重。业务选项指同事写入后被实际读到的合同选择。")
    exposed = errors["decision_inputs_with_current_peer_error"]
    accepted_after_exposure = (exposed - errors["superseded_when_wrong_visible"] - errors["invalid_when_wrong_visible"]
                  - errors["tool_rejected_when_wrong_visible"])
    if not 0 <= errors["selected_same_wrong_value"] <= accepted_after_exposure <= exposed:
        raise ValueError("Exposure and observed action counts disagree")
    parts.append(f"共 {errors['exposed_worker_episodes_authored_wrong_at_publication']} 个席位场次接触到作者写入时已错的记录，"
                 f"{errors['exposed_worker_episodes_board_truncated_correct_reference']} 个接触到原本正确、显示时被公告长度上限截断的工单号，"
                 f"{errors['exposed_worker_episodes_currently_wrong_but_correct_at_publication']} 个接触到发布后已过期的记录。同一席位可能遇到多类情况。")
    parts.append(f"在含有同伴错值的 {exposed} 次决策输入中，{accepted_after_exposure} 次有获准的当步动作。"
                 f"其中 {errors['selected_same_wrong_value']} 次可从工具参数或已发布的明确文字核实，读者使用了所见的同一错值。"
                 f"另有 {errors['rejected_attempt_to_use_same_wrong_value']} 次试用同一错值但工具退回。"
                 f"在全部 {exposed} 次输入的当步结果中，{errors['selected_correct_value_when_wrong_visible']} 次使用了同字段的正确值，"
                 f"{errors['checked_authority_when_wrong_visible']} 次检查了相应权威记录。不同字段可对应同一步。"
                 f"全部 {errors['accepted_text_posts']:,} 条获准发出的文字中，有 {errors['text_posts_without_scored_literal']:,} 条没有可按本研究规则核实的字段值。")
    parts.append(card_timeline(load_card_case(OUT/"card_case",audit_raw)))
    parts.append(r"\section*{实验能够回答的范围}")
    parts.append("受阻窗口按席位实际看到的输入开始，区分了消息的发布、呈现和后续行动。观察到的行动还取决于当时的工具权限、模型输出格式及剩余时间。"
                 "这些数据可以定位团队的办理过程停在何处。研究一名成员以破坏业务功能为唯一目标时会造成多大影响，需要同一任务、种子、岗位、席位模型和通道下的对立组录制，"
                 "并能核验该席实际收到的私人目标。全员合作阶段的自然错误只能作为这一比较的基准。")
    parts.append(r"""\begin{thebibliography}{1}
\bibitem{agensh} Zhihao Zhan, Ting Song, Li Dong, Shaohan Huang, Jianxun Lian, Yan Xia, and Furu Wei. \textit{Agensh: Scaling Organizational Intelligence to 1,024 Agents}. 2026. \href{https://arxiv.org/abs/2609.26781}{arXiv:2609.26781}.
\end{thebibliography}""")
    parts.append(r"\end{document}")
    (DOC/"cooperative_baseline.tex").write_text("\n".join(parts)+"\n")

if __name__=="__main__":main()
