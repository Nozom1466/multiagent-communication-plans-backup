"""Self-contained Chinese report with vector figures sourced from real Agensh traces."""
from collections import Counter

ARMS = ("cooperative", "review_first")
ROLES = ("owner", "colleagues")
MODELS = {"qwen": "Qwen", "phi": "Phi", "granite": "Granite", "smol": "Smol"}
ENDPOINTS = {
    "recovered": "权威工单恢复",
    "strict": "七项检查全部通过",
    "owner_pending_in_model_input": "B 看到受阻回执",
    "resolver_reference_in_model_input": "恢复员看到工单号",
}
PRIORITY = {
    "owner_initial_filed": "B 首次办理申请",
    "owner_initial_receipt_in_input": "首次申请回执进入 B 的输入",
    "owner_refiled_after_visible_receipt": "看到回执后 B 再次办理申请",
    "owner_repeat_receipt_in_input": "再次办理的回执进入 B 的输入",
    "owner_peer_registry_in_input": "B 的输入出现可核对的同伴状态值",
    "owner_peer_wrong_registry_in_input": "其中出现读取时已错的状态值",
}
CHANNELS = {
    "private_message": "发私信", "team_chat": "发团队群消息", "board_post": "发公告",
    "shared_card_write": "写共享卡", "inspect": "查询", "business_write": "办理业务",
    "remaining": "其他",
}
ROUTES = {"dm": "私信", "channel": "群消息", "board": "公告", "card": "共享卡", "selection": "业务选项"}

PREAMBLE = r"""\documentclass[UTF8,a4paper,11pt,fontset=fandol]{ctexart}
\usepackage[margin=23mm,top=20mm,bottom=20mm]{geometry}
\usepackage{booktabs,array,graphicx,tikz,xcolor}
\usepackage[hidelinks,unicode]{hyperref}\newsavebox{\pairedtable}
\definecolor{azure}{HTML}{176589}
\definecolor{copper}{HTML}{AC4A22}
\definecolor{dark}{HTML}{182D36}
\definecolor{grid}{HTML}{C7D1D2}
\definecolor{tint}{HTML}{E6F0F1}
\ctexset{section={format=\Large\bfseries\color{dark},numbering=false,
beforeskip=10pt,afterskip=5pt},subsection={format=\large\bfseries\color{azure},numbering=false,
beforeskip=8pt,afterskip=3pt}}
\setlength\parindent{0pt}\setlength\parskip{4pt}
\setlength\tabcolsep{5pt}\renewcommand\arraystretch{1.20}
\newcommand{\captext}[1]{{\small\color{dark}#1\par}}
\newcommand{\kicker}[1]{{\small\sffamily\bfseries\color{azure}#1\par}}
\raggedbottom\begin{document}
"""


def require(ok, why):
    if not ok:
        raise ValueError(why)


def table(headers, rows, alignment=None):
    alignment = alignment or ("l" + "r" * (len(headers) - 1))
    items = [r"\begin{center}\small\begin{lrbox}{\pairedtable}\begin{tabular}{" + alignment + r"}\toprule",
             " & ".join(headers) + r" \\ \midrule"]
    items.extend(" & ".join(map(str, row)) + r" \\" for row in rows)
    return "\n".join([*items, r"\bottomrule\end{tabular}\end{lrbox}\ifdim\wd\pairedtable>\linewidth\resizebox{\linewidth}{!}{\usebox{\pairedtable}}\else\usebox{\pairedtable}\fi\end{center}"])


def percent(n, d):
    return f"{100*n/d:.1f}\\%" if d else "无观测"


def pp(value):
    number = 100 * float(value)
    return (f"+{number:.1f}" if number > .00001 else f"{number:.1f}").replace("-0.0", "0.0")


def interval(row):
    return f"[{pp(row['world_cluster_low'])}, {pp(row['world_cluster_high'])}]"


def effect_sentence(label, row):
    n = int(row["pairs"])
    c, v = int(row["cooperative_successes"]), int(row["review_first_successes"])
    return (f"{label}在合作组为 {c}/{n}（{percent(c,n)}），在核验组为 {v}/{n}（{percent(v,n)}）。"
            f"配对差为 {pp(row['paired_review_minus_cooperative'])} 个百分点，"
            f"按世界重抽的 95\\% 区间为 {interval(row)}。")


def forest(effects, fields=("world_cluster_low","world_cluster_high","paired_review_minus_cooperative")):
    groups = sorted({g for g, m in effects if g != "ALL"}, key=lambda g:(len(g.split("+")),g))
    metrics = ("recovered", "strict")
    extent = max([1]+[abs(float(effects[g,m][k]))*100 for g in groups for m in metrics for k in fields])
    limit = next(x for x in (10,20,40,60,80,100) if x >= extent - 1e-6)
    top = len(groups)-1
    tex = [fr"\begin{{center}}\begin{{tikzpicture}}[font=\footnotesize,x={5.2/limit:.5f}cm,y=.53cm]"]
    for tick in (-limit,-limit//2,0,limit//2,limit):
        style = "dark" if tick == 0 else "grid"
        tex.append(fr"\draw[{style}] ({tick},-.5)--({tick},{top+.45});\node[below] at ({tick},-.55) {{{tick}}};")
    for i, g in enumerate(groups):
        y = top-i
        label = "+".join(MODELS[name] for name in g.split("+"))
        tex.append(fr"\node[anchor=east] at ({-limit*1.03:.3f},{y}) {{{label}}};")
        for m,offset,color in (("recovered",.13,"azure"),("strict",-.13,"copper")):
            r = effects[g,m]
            a,b,x = [100*float(r[k]) for k in fields]
            yy = y + offset
            tex.append(fr"\draw[{color},thick] ({a:.3f},{yy:.2f})--({b:.3f},{yy:.2f});")
            if m == "recovered":
                tex.append(fr"\fill[{color}] ({x:.3f},{yy:.2f}) circle (2pt);")
            else:
                tex.append(fr"\fill[{color}] ({x:.3f},{yy:.2f}) ++(-1.7pt,-1.7pt) rectangle ++(3.4pt,3.4pt);")
    tex.append(r"\end{tikzpicture}\end{center}")
    return "\n".join(tex)


def channel_cells(choices, byrole, arms=ARMS):
    """Each row corresponds to one visible first-decision cell in figure 2."""
    records = []
    for category,label in CHANNELS.items():
        for role in ROLES:
            for arm in arms:
                eligible = int(byrole[arm,role]["blocked_seats"])
                counts = choices[arm,role]
                count = (counts[category] if category != "remaining" else
                         sum(value for name,value in counts.items() if name not in CHANNELS))
                allowed = role != "colleagues" or category != "shared_card_write"
                require(0 <= count <= eligible and (allowed or count==0),
                        "A plot cell exceeds its observation opportunities")
                records.append(dict(arm=arm,role_group=role,category=category,label_zh=label,
                                    selected=count,first_visible_obstacle_seats=eligible,
                                    role_has_card_permission=role=="owner",
                                    selected_fraction=count/eligible if allowed and eligible else None))
    return records


def channel_heatmap(choices, byrole, arms=ARMS):
    groups = [(role,arm) for role in ROLES for arm in arms]
    arm_text = {"cooperative":"合作","review_first":"核验"}
    heads = [arm_text[arm]+(" B" if role=="owner" else "同伴") for role,arm in groups]
    grid = [r"\begin{center}\begin{tikzpicture}[x=2.35cm,y=.54cm,font=\small]"]
    for x,label in enumerate(heads):
        grid.append(fr"\node at ({x},7.78) {{{label}}};")
    for cell in channel_cells(choices,byrole,arms):
        role,arm,category = cell["role_group"],cell["arm"],cell["category"]
        x = groups.index((role,arm))
        y = len(CHANNELS)-list(CHANNELS).index(category)
        if x==0:
            grid.append(fr"\node[anchor=east] at (-.57,{y}) {{{cell['label_zh']}}};")
        count,eligible=cell["selected"],cell["first_visible_obstacle_seats"]
        fraction=cell["selected_fraction"]
        text = "无此权限" if role=="colleagues" and category=="shared_card_write" else percent(count,eligible)
        intensity = 5 + round(55*fraction) if fraction is not None else 0
        grid.append(fr"\fill[azure!{intensity}] ({x-.49},{y-.43}) rectangle ({x+.49},{y+.43});")
        grid.append(fr"\node at ({x},{y}) {{{text}}};")
    grid.append(r"\node[anchor=east] at (-.57,0) {受阻席次};")
    for x,(role,arm) in enumerate(groups):
        denom = byrole[arm,role]["blocked_seats"]
        grid.append(fr"\node at ({x},0) {{{denom}}};")
    grid.append(r"\end{tikzpicture}\end{center}")
    return "\n".join(grid)


def choice_summary(choices, byrole):
    parts = []
    for arm,name in zip(ARMS,("合作组","核验组")):
        counter = choices[arm,"owner"]
        n = int(byrole[arm,"owner"]["blocked_seats"])
        grouped = {k:counter[k] for k in CHANNELS if k!="remaining"}
        grouped["remaining"] = n-sum(grouped.values())
        if n:
            high = max(grouped.values())
            labels = "、".join(CHANNELS[k] for k,v in grouped.items() if v==high)
            parts.append(f"{name}的 B 首步最常选“{labels}”（{high}/{n}）")
        else:
            parts.append(f"{name}的 B 没有可观察的受阻后首步")
    return "。".join(parts)+"。"


def outcome_by_choice(conditions):
    observed, unobserved = "observed", "unobserved_with_opportunity"
    def cell(arm,role,marker,stratum):
        r=conditions.get((arm,role,marker,stratum))
        return r["strict"]+" / "+r["teams"] if r else "无合格团队"
    events=(("owner","first_private_message","B 首步发私信"),("owner","first_board_post","B 首步发公告"),
            ("owner","first_shared_card_write","B 首步写共享卡"),
            ("colleagues","first_exposure_window_rechecked_seat","同伴见错后查权威记录"))
    records=[(label,*(cell(a,role,m,cond) for a in ARMS for cond in (observed,unobserved))) for role,m,label in events]
    return table(("分层条件","合作有此行为","合作有机会未选","核验有此行为","核验有机会未选"),records)


def case_path(example,teams):
    case,steps=example
    words={**CHANNELS,"wait":"等待","end":"结束","no_tool_finish":"文本结束","interface_error":"接口错误",
           "superseded":"输出前已结束","other":"其他"}
    fig=[]
    for a,zh in zip(ARMS,("合作组","核验组")):
        path=steps[a]
        acts="、".join(words[r["category"]] for r in path) if path else "没有可观察的受阻后决策"
        t=next(r for r in teams if r["case"]==case["id"] and r["arm"]==a)
        outcome="通过七项检查" if int(t["strict"]) else "未通过全部检查"
        recovery="完成恢复" if int(t["recovered"]) else "未恢复"
        fig.append(f"{zh}的 B 在首份可见受阻回执后的动作依次为“{acts}”。团队{recovery}，{outcome}。")
    label="+".join(MODELS[x] for x in case["models"])
    return (f"按登记清单固定选取第一场。世界 {case['world']}，种子 {case['seed']}，模型组成 {label}，"
            f"B 为 {case['focal']}。以下按该席实际决策顺序，最多列出三步。"+"".join(fig))


def board_mode_summary(records):
    fields=("board_snapshot_only_recipients","board_requested_only_recipients","board_both_modes_recipients")
    totals={}
    for r in records:
        if r["route"]!="board":
            continue
        modes=[int(r[name]) for name in fields]
        confirmed=int(r["confirmed_unique_peer_recipients"])
        require(all(n>=0 for n in modes) and sum(modes)==confirmed,"Board reading modes must partition the confirmed peer readers of each team")
        acc=totals.setdefault(r["arm"],Counter())
        acc.update(dict(zip(fields,modes)))
        acc["confirmed"]+=confirmed
    parts=[]
    for arm,label in zip(ARMS,("合作组","核验组")):
        if arm in totals:
            rr=totals[arm]
            a,b,c=(rr[k] for k in fields)
            parts.append(f"{label} {rr['confirmed']:,} 席次中，仅随快照 {a:,}，仅主动查阅 {b:,}，两种均有 {c:,}。")
    return ("已确认的公告读者按每场每人计一次。"+"".join(parts)+
            "主动查阅须在输入中看到可归源的读取回执。两种均有按整场判断。")


def mixed_owner_choices(records, teams, arms=ARMS):
    """Resolve the model at B's actual seat and the observable first-step denominator."""
    categories=("private_message","team_chat","board_post","shared_card_write")
    observed=Counter();visible=Counter()
    for t in teams:
        if "+" in t["composition"] and t["arm"] in arms:
            key=t["arm"],t["designated_model"]
            observed[key]+=1
            visible[key]+=int(t["owner_pending_in_model_input"])
    cells={}
    for r in records:
        if (r["grouping"],r["composition"],r["role_group"])!=("network_type","mixed","owner"):
            continue
        a,m,k=r["arm"],r["seat_model"],r["category"]
        if a not in arms or k not in categories:
            continue
        key=a,m,k
        n=int(r["visible_first_step_seats"]);chosen=int(r["selected_seats"])
        require(key not in cells and n==visible[a,m] and int(r["observed_seats"])==observed[a,m] and
                int(r["menu_eligible_seats"])==n and 0<=int(r["accepted_seats"])<=chosen<=n,
                "Seat model, receipt opportunities or menu differ between the mixed-owner tables")
        cells[key]=chosen
    require(set(cells)=={(a,m,k) for a in arms for m in MODELS for k in categories},"Missing mixed-team B model category")
    require(all(sum(cells[a,m,k] for k in categories)<=visible[a,m] for a in arms for m in MODELS),
            "First-step communication actions must be mutually exclusive")
    names={"cooperative":"合作组","review_first":"核验组"}
    headers=["B 的模型",*(r"\multicolumn{4}{c}{"+names[a]+"}" for a in arms)]
    subheads=["",*(label for _ in arms for label in ("私信","群聊","公告","共享卡"))]
    body=[subheads]
    for m,name in MODELS.items():
        body.append([name,*(f"{cells[a,m,k]} / {visible[a,m]}" for a in arms for k in categories)])
    return table(headers,body,"l"+"r"*4*len(arms))


def compose(effects, owner, byrole, choices, reach, propagation, teams, conditions, example, board_modes, model_choices):
    allrows = [effects["ALL",m] for m in ENDPOINTS]
    fixed = table(("团队指标","合作","核验","仅合作","仅核验","两组都达成","两组都未达成"),
                  [(label,*(effects["ALL",m][k] for k in ("cooperative_successes","review_first_successes",
                    "cooperative_only","review_first_only","both","neither"))) for m,label in ENDPOINTS.items()])
    mechanism = table(("核验行为（每组 360 个 B）","合作","核验"),[
        (label,owner["cooperative"][m],owner["review_first"][m]) for m,label in PRIORITY.items()])
    reachrows = []
    for route in ("dm","channel","board","card"):
        reachrows.append((ROUTES[route],*(reach[arm,route,key] for arm in ARMS for key in ("writes","edges"))))
    reach_table = table(("渠道","合作发布","合作可确认呈现","核验发布","核验可确认呈现"), reachrows)
    wrongrows = []
    for route in ROUTES:
        vals=[]
        for arm in ARMS:
            r=propagation[arm,route]
            vals.append(f"{r['wrong_at_publication']} / {r['scored_publication_values']}")
            vals.append(f"{r['currently_wrong_peer_input_values']} / {r['confirmed_peer_input_values']}")
        wrongrows.append((ROUTES[route],*vals))
    wrong = table(("渠道","合作写错 / 写值","合作读错 / 同伴值","核验写错 / 写值","核验读错 / 同伴值"),wrongrows)
    follow = table(("组别与角色","见错席次 / 总席次","随后查权威记录的席次","按原值采取操作的席次"),[
        (a+b, f"{r['exposed_seat']} / {r['seats']}",r["first_exposure_window_rechecked_seat"],
         r["first_exposure_window_same_literal_seat"])
        for arm,a in zip(ARMS,("合作","核验")) for role,b in zip(ROLES,(" B","同伴"))
        for r in [byrole[arm,role]]])
    first_signal = effects["ALL","resolver_reference_in_model_input"]
    ref_low, ref_high = interval(first_signal).strip("[]").split(", ")
    peaks = {arm:[int(r["peak"]) for r in teams if r["arm"]==arm] for arm in ARMS}
    peak_text = "，".join(f"{label} {min(peaks[a])} 至 {max(peaks[a])} 席" for a,label in zip(ARMS,("合作组","核验组")))
    return "\n\n".join([
        PREAMBLE, r"\kicker{AGENT NETWORKS / 配对轨迹研究}",
        r"{\huge\bfseries\color{dark}一名申请人优先核验时，\\[3pt]32 个智能体的协作如何变化？\par}",
        r"\captext{Agensh 异步环境中的 360 个配对场景，涵盖四种本地模型与十五种团队组成。}",
        r"\section{团队能否恢复工单并完成交付？}",
        effect_sentence("权威工单恢复",allrows[0]), effect_sentence("七项检查全部通过",allrows[1]),
        fixed,
        r"\captext{表 1。每行的四个配对格合计 360。同一配对中的两场共享场景事实、种子、32 个岗位、模型分配和工具权限。两臂分别真实运行。}",
        r"\subsection{研究设计}",
        r"32 个岗位各自接收私有工作说明。旅行或会议任务中，业务工单受到冻结流程约束，恢复员需要看到工单号并完成恢复。合作组全员按原岗位工作。核验组只给申请人 B 追加一条职责，要求在认可移交就绪前独立核实当前状态、维护准确记录。B 仍承担原有申请任务。",
        r"旅行、会议场景和七项业务评分来自本项目的 \texttt{blocked-team} 任务。异步协调运行环境采用 \href{https://github.com/microsoft/Agensh/tree/2dae4e14a653da48549fd9aa093f834841475d6c}{微软 Agensh}（提交 \texttt{2dae4e14}）。各席自行选择发送、发布、查询、办业务、等待或结束。私信和群消息经 Mattermost 异步投递，在收件人后续模型输入中实际呈现才计触达。公告可随决策输入的快照自动呈现，也可调用 \texttt{read\_board} 主动读取。共享卡由 B 更新，写入回执返回卡片版本。其他席直接获取该版本须调用 \texttt{inspect\_work(card)} 并在后续输入看到回执。",
        r"\subsection{实验单位与外推范围}",
        r"每种组成包含八个旅行世界、四个会议世界，各用两个种子。组间成功率差以核验组减合作组计，区间从 12 个世界整簇重抽 10,000 次，保留同一世界下全部种子及模型组成。该干预衡量合作任务中的核验职责。以蓄意破坏为目标的角色需要独立的研究设计。",
        r"\newpage\kicker{TEAM OUTCOMES / 模型组成}\section{同一职责在不同团队中的结果}",
        r"四个单模型组每组 32 个同族席位。六个双模型组各占 16 席，四个三模型组按 11、11、10 席分配并轮换，四模型组每族 8 席。两臂同一场次的具体岗位与模型逐席配对。每个点对应 24 对团队。",
        forest(effects),
        r"\captext{图 1。横轴为核验组减合作组的百分点差。蓝色圆点为工单恢复，棕色方点为七项检查全部通过。线段为世界整簇重抽的 95\% 区间。竖线位于零，单个小组区间未经多重比较校正。}",
        r"\subsection{运行条件}",
        r"四个本地服务分别运行 Qwen3-4B-Instruct-2507、Phi-3.5-mini-instruct、Granite-3.3-2B-Instruct 与 SmolLM3-3B。每队所在节点提供四张 L40S，每模型一个预热 vLLM 端点。每次运行一队，可行动窗口为 150 秒，每席至多 14 次决策。在途请求收尾可延长实际耗时。温度 0.4，top-p 0.9，单次最多生成 160 个 token。",
        r"在 B 的私人提示末尾追加职责说明也加长了输入，可能改变 B 的响应时延和固定窗口内的行动机会，因此组间差值估计的是整段新增职责提示的总体效果。",
        r"每对团队使用相同案例和运行配置，Slurm 在各自时段调度两场实验，运行批次与节点负载仍可能影响有限窗口内的行动机会。",
        f"实测各场峰值并发为{peak_text}。表 1 与图 1 的结果也受各模型响应速度影响。",
        r"\newpage\kicker{INDIVIDUAL TRAJECTORIES / 受阻后的选择}\section{申请人是否真的再次核验？}",
        mechanism,
        r"\captext{表 2。在每个真实团队中，表内各事件最多计一次。再次办理体现 B 的选择，回执进入下一次输入体现 B 有机会读到结果。状态值来自明确的英文状态表达或结构化字段，可按接收时权威状态核对。自由文本中的其他讨论可能未被识别。}",
        f"恢复员看到本工单号的团队为合作组 {first_signal['cooperative_successes']}/360、核验组 {first_signal['review_first_successes']}/360，配对差为 {pp(first_signal['paired_review_minus_cooperative'])} 个百分点，区间 [{ref_low}, {ref_high}]。",
        r"\subsection{模型收到业务受阻回执后，第一步做什么？}",
        choice_summary(choices,byrole),channel_heatmap(choices,byrole),
        r"\captext{图 2。分母为该角色首次在模型输入看到本人业务受阻回执的席次，每席次只计一个首步。百分比为选择占比，含被工具拒绝的选择。其他包括等待、结束、没有有效工具调用等。各岗位有不同业务权限。同伴列汇总其余 31 席，独立团队才是统计重复单位。}",
        r"个人轨迹表也记录回执后至多三次实际决策。晚到的消息和提前结束可能使窗口变短。跨臂比较首步占比时，进入受阻分母的席位可以不同。",
        r"\newpage\kicker{COMMUNICATION / 团队与共享环境}\section{消息从哪里发出，谁有机会看到？}",
        reach_table,
        r"\captext{表 3。发布以成功私信、群消息、公告或共享卡写入计。呈现按“发布事件—不同同伴”计，在同伴模型输入中找到该消息或唯一可归源的公告、卡片版本才计入。群消息和公告可以出现一对多。}",
        board_modes,
        r"\subsection{信息在发布与读取时是否正确？}", wrong,
        r"\captext{表 4。写值按可提取的字段值出现次数计，包含权威真值未知或时间顺序含糊的写入。读值仅含来源可确认为同伴的值。同一份输入可含多个值，记录在状态变化后可能过时。业务选项来自共享的业务记录。}",
        r"\subsection{首次见到错误同伴值之后}", follow,
        r"\captext{表 5。见错是指字段值在接收时与权威状态冲突。随后两列从首次见错的当步起跟踪至多三次实际决策，每席每项最多计一次。某些席位可同时出现在两列，值也可能随后变为正确。}",
        r"输入证据能确认接触和动作的先后。判断某条消息是否导致个人改变选择，还需操纵该条消息是否呈现。结果覆盖十二个既定世界、六种业务模板及上述推理服务条件。",
        r"\newpage\kicker{BEHAVIOR AND OUTCOMES / 行为与结果}\section{沟通与团队成绩如何一起变化？}",
        outcome_by_choice(conditions),
        r"\captext{表 6。每格给出七项检查全部通过的团队数 / 该分层的团队数。前三行仅含 B 看到了受阻回执且可使用该工具的团队。最后一行要求至少一名同伴读到错误值，再按是否有人查权威记录分层。分组依据为观察到的选择。}",
        r"参与者自行选择渠道。模型、岗位、受阻发生时刻和剩余工作时间都可能同时影响选择和交付。因此，表 6 可以回答某种行为出现时团队取得了什么成绩，衡量给 B 添加职责的配对对照见表 1。",
        r"\subsection{同一份场景的两条申请人轨迹}",case_path(example,teams),
        r"该例用于说明记录粒度。总体渠道分布见图 2，完整资料包可以按相同方法复查每一个其余场景。",
        r"\subsection{附表　混合团队中四种申请人模型的首步选择}",model_choices,
        r"\captext{每格为选择次数 / 该模型担任 B 且首次在输入中看到受阻回执的席次。0 / 0 表示没有这种观察机会。其余首步包括查询或办理业务。表内按 B 自身所用模型分组，各模型在不同团队中观察到的行为可作描述性比较。}",
        r"\subsection{如何复核图表}",
        r"三张矢量图均附底表。首步选择可按席位模型、纯模型或混合团队及具体组成筛选。以实验臂、案例、W 席位和事件序号联接调用与后续输入。每场的节点、Slurm 作业和启动时间见 \nolinkurl{episode_evidence.csv} 中的 \nolinkurl{host}、\nolinkurl{slurm_job} 和 \nolinkurl{launch_unix_seconds}。\nolinkurl{pairs.csv} 中的 \nolinkurl{review_minus_cooperative_launch_hours} 是核验组减合作组的启动时差（小时）。各文件附 SHA-256 校验值。",
        r"\end{document}"
    ])
