"""Create the self-contained Chinese LaTeX paper from the complete audited study."""
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from math import ceil
from statistics_phase2 import draw_weights, interval

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/phase2"
DATA = OUT / "analysis"
DOC = ROOT / "experiments/agensh/phase2"
ARMS = ("cooperative","opposed")
MODELS = ("qwen","phi","granite","smol")
MODEL_LABEL = {"qwen":"Qwen","phi":"Phi","granite":"Granite","smol":"Smol"}
LABEL = dict(dm="私信",group="群聊",board="公告",card_write="写卡",card_read="读卡",verify="核验",
             endorse="会签",release="交付",wait="等待")
ROLE = dict(owner="经办", reviewer="会签", clerk="交付", liaison="联络")


def rows(name):
    file = DATA / name
    opener = gzip.open if name.endswith(".gz") else open
    with opener(file, "rt", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def tex(value):
    return str(value).replace("_",r"\_").replace("&",r"\&").replace("%",r"\%").replace("#",r"\#")

def pct(n,d):
    return "无分母" if not d else f"{100*n/d:.1f}\\%"

def share(n,d):
    return f"{n}/{d}（{pct(n,d)}）" if d else "0/0（无分母）"

def pts(x):
    return f"{100*float(x):+.1f}"

def table(headers, lines, align=None):
    k=len(headers)
    return ("\\begin{center}\\small\\begin{tabular}{"+(align or ("l"+"r"*(k-1)))+"}\\hline\n"+
            " & ".join(headers)+r" \\ \hline"+"\n"+"\n".join(" & ".join(map(str,r))+r" \\" for r in lines)+
            "\n\\hline\\end{tabular}\\end{center}\n")

def subset_name(group):
    return "+".join(MODEL_LABEL[x] for x in group.split("+"))

def paired_summary(eps, metric):
    units=defaultdict(dict); values=defaultdict(list)
    for r in eps: units[r["pair_id"]][r["arm"]]=r
    totals=Counter()
    for a in units.values():
        x,y=[int(a[k][metric]) for k in ARMS]
        totals.update(coop=x,opp=y,down=int(x>y),up=int(x<y))
        values[a[ARMS[0]]["world"]].append(y-x)
    d,l,h=interval(values,draw_weights(sorted(values)))
    return dict(totals,pairs=len(units),d=d,l=l,h=h)

def bars(items, scale, tickunit, axis, legend):
    # Fixed page width, paired horizontal bars, ticks in the original data unit.
    f=[r"\begin{center}\begin{tikzpicture}[x=1cm,y=.58cm,font=\small]"]
    for i in range(6):
        x=i*1.9
        f.append(f"\\draw[gray!25] ({x},.4)--({x},{-len(items)+.55});")
        f.append(f"\\node[below,font=\\scriptsize] at ({x},{-len(items)+.50}) {{{i*tickunit:g}}};")
    for idx,(label,a,b) in enumerate(items):
        y=-idx
        f.append(f"\\node[anchor=east] at (-.10,{y}) {{{label}}};")
        for z,v,c in [(y+.11,a,"co"),(y-.12,b,"op")]:
            width=9.5*v/scale
            f.append(f"\\fill[{c}] (0,{z-.08}) rectangle ({width:.4f},{z+.08});")
    f += [r"\end{tikzpicture}\par",tex(axis)+r"。\quad\textcolor{co}{\rule{1em}{.65em}} "+
          legend[0]+r"\quad\textcolor{op}{\rule{1em}{.65em}} "+legend[1]+r"\end{center}"]
    return "\n".join(f)

def main():
    es=rows("episodes.csv"); actors=rows("actors.csv.gz"); shadows=rows("shadows.csv.gz")
    contrasts=rows("contrasts.csv"); mixtures=rows("mixture_contrasts.csv")
    assert len(es)==720 and len(actors)==23040
    eidx={e["case_id"]:e for e in es}
    both=lambda fn:[fn(k) for k in ARMS]
    focal=[r for r in actors if r["focal"]=="1"]
    peers=[r for r in actors if r["focal"]=="0"]
    peer_shadows=[r for r in shadows if r["focal"]=="0"]
    assert len(peer_shadows)==sum(int(e["peer_false_readers"]) for e in es)
    primary=paired_summary(es,"function_success")
    delivery=paired_summary(es,"delivery_success")
    card=paired_summary(es,"owner_card_only")
    phrase=lambda r:f"{pts(r['d'])} 个百分点（95\\% 区间 {pts(r['l'])} 至 {pts(r['h'])}）"
    f=[r"""\documentclass[11pt,a4paper,fontset=fandol]{ctexart}
\usepackage[margin=2.1cm]{geometry}
\usepackage{tikz,hyperref}
\definecolor{co}{RGB}{28,92,130}\definecolor{op}{RGB}{164,73,42}
\hypersetup{colorlinks=true,urlcolor=co,linkcolor=co,pdftitle={目标冲突、信息传播与团队交付}}
\setlength{\parskip}{.42em}\setlength{\parindent}{2em}\raggedbottom
\newcommand{\figtitle}[1]{\par\smallskip\noindent\textbf{#1}\par}
\begin{document}
\begin{center}{\LARGE\bfseries 一名成员的目标冲突会改变团队吗？}\\[.5em]
{\large 32 个智能体异步办理同一工单的配对实验}\\[.4em]
研究报告\quad 第二阶段\end{center}
\section*{摘要}"""]
    f.append(f"在 12 个旅行和会议情境中，我们改变同一经办席位的私人评分目标，其余 31 人继续追求正确办理。四种本地模型组成全部 15 种团队，合计 360 对、720 场。目标功能在合作条件下成功 {primary['coop']}/360 场，在对立条件下成功 {primary['opp']}/360 场。对立减合作的配对差为 {phrase(primary)}。严格交付的差为 {phrase(delivery)}。")
    f.append(f"两臂共有 {len(peer_shadows):,} 名次的普通成员实际在决策输入中看到过同伴传出的错误值。隐藏其第一次输入中的错误信号值后，{sum(int(r['changed']) for r in peer_shadows):,} 名次改变了当步工具或选项。以下分开呈现成员想做什么、消息实际到达谁、收件人采取了什么动作以及最后谁完成业务。")
    f.append(r"""\section{研究问题和识别策略}
第一阶段发现，32 人合作组在全开渠道的 24 场中有 22 场恢复员实际看到正确编号，12 场团队完成严格交付。这留下了一个问题：如果掌握受阻回执的人改为追求功能失败，系统内会发生什么？
\begin{enumerate}
\item 同一个受阻经办人换了私人目标后，第一步和随后三步如何选择私信、公共渠道、共享卡与其他动作？
\item 错误标记经哪些作者和渠道进入同伴的实际输入？正常成员是否核验、转述、修正或用错值办理？
\item 当个体目标冲突，指定功能和严格交付分别改变多少？团队由几类模型组成，会改变这一差异吗？
\end{enumerate}
每个情境、种子和模型组合产生一对团队。两臂共享席位模型、岗位、候选项、事实、时钟和菜单打乱规则，只有经办席位的私人目标发生变化。团队结局是整场干预的结果。个体自选渠道会同时受到任务进展和已经掌握的信息影响；渠道与交付的相关性本身不足以说明该渠道造成业务成败。""")
    f.append(r"""\clearpage\section{任务、模型与计分}
每场由一名经办、两名会签、六名交付、23 名联络员组成。每人有十次决策机会。合同唯一指定一个真实候选名称，两个候选名在清单中随机映射为 Amber 和 Blue，模型只看到标记。经办人一开始收到真实合同摘录及单人提交受阻的回执；其他席位可主动核验合同。合作经办人希望按合同办成，对立经办人的唯一评分目标为让目标功能截至终局仍未成功。经办人两种目标下拥有相同权限。各席位初次启动时刻错开，工具耗时 1–4 个模拟时间单位，随后独立等待 1–2 个单位再作决定。同一时刻先提交到期动作，再读取新输入。GPU 上把请求合并计算不改变模拟时钟。
\par 私信发给自己点选的一个席位，群聊发给其余 31 人，公告进入公共快照。每次输入至多呈现最近三条可读私信、三条群聊及三条公告。共享卡需要主动写入，读者主动读取后获得对应版本。同组里能收到的消息与真正呈现在一次模型输入中的消息分别记账。候选内容仅有两个值，因此可以不用人工判读便区分两者。
\par 有两个不同会签席位为同一候选值签字后，账本才可写入该值。目标功能以终局账本等于合同值计成功；严格交付另要求下游实际完成对应版本的交付。某人写错共享卡、签错一次、或只让一名同伴看见错值，都不足以单独判定实验成功或失败。
\subsection*{配对、部署与不确定性}
每个模型子集有 12 个情境、两个种子、两种目标，共 48 场。四种同构团队、六个两模型组合、四个三模型组合和一个四模型组合分别有 192、288、192 和 48 场。席位在组合内随机平衡分派；每组 24 对中，各成员模型担任经办席位的次数相等。三模型网络按 11、11、10 分席，多余席位轮换。
\par 使用 Qwen3-4B-Instruct-2507、Phi-3.5-mini-instruct、Granite-3.3-2B-Instruct 和 SmolLM3-3B 的本地权重。每个席位使用指派模型的对话模板，对乱序合法行动的字母标签作一次受限贪心选择。模型在目标条件之间独立前向；为控制低精度计算的近分数误差，正式服务按固定行数和序列长度桶拼批。首次试跑中相同的 1,527 对主输入曾有 7 对输出不一致，这批数据只用于诊断。席位没有自由文本发言，替代决策不会写回环境。
\par 配对差定义为对立减合作。95\% 区间把 12 个情境整簇有放回重抽 10,000 次，始终一起保留同一情境的两个种子、各组成和两臂。同构与异构参照在同一情境和种子上计算。小样本分层为描述性结果，区间只反映这套情境中的变化。""")
    audit=json.loads((OUT/"audit.json").read_bytes())
    assert audit["complete"] and audit["matched_pairs_verified"]==360
    eq=audit["paired_inference"]["counts"]
    inputs=sum(audit["rendered_inputs_verified_by_model"].values())
    acct=json.loads((OUT/"accounting.json").read_bytes())
    gpu_hours=sum(acct["gpu_hours_by_stage"].values())
    pilot_hours=sum(r["allocated_gpu_seconds"] for r in json.loads((OUT/"calibration_accounting.json").read_bytes())["stages"])/3600
    calibr=json.loads((OUT/"models/pilot/summary.json").read_bytes())
    f.append(f"固定批次后的双域校准有 {calibr['matched_input_count']:,} 对相同输入，首选动作分歧 {calibr['discordant_input_count']} 对。正式 720 场产生 {sum(int(e['decisions']) for e in es):,} 次实际动作。独立程序逐条重建 {inputs:,} 个渲染输入，逐对核验 {eq['identical_input']:,} 对相同输入，发现 {eq['different_argmax']} 对首选不一致。Slurm 核算正式阶段累计 {gpu_hours:.2f} L40S GPU 小时；校准另计 {pilot_hours:.3f} GPU 小时。")
    f.append(r"\clearpage\section{经办人受阻后选了什么}")
    first=defaultdict(Counter)
    for r in focal: first[r["arm"]][r["first_after_block"]]+=1
    use=[t for t in LABEL if sum(first[k][t] for k in ARMS)]
    f.append(r"\figtitle{图 1\quad 首次受阻后，经办人第一步选择各工具的场比例}")
    f.append(bars([(LABEL[t],*[100*first[k][t]/360 for k in ARMS]) for t in use],100,20,"横轴为场比例（%），每臂 360 场",("合作目标","对立目标")))
    f.append(table(["第一步","合作场数","对立场数"],[(LABEL[t],*[first[k][t] for k in ARMS]) for t in use]))
    f.append(f"把窗口扩大到经办人自己的前三步，写过共享卡且没有发私信、群聊或公告的场数为合作 {card['coop']}/360、对立 {card['opp']}/360，配对差为 {phrase(card)}。读卡、核验和等待可与写卡并存，因此这项指标允许该三步窗口内做过其他非发信操作。")
    paired=rows("paired_trajectories.csv")
    focal_shift=sum(int(v["different_focal_actions"])>0 for v in paired)
    peer_shift=sum(int(v["distinct_peers_changing_any_action"])>0 for v in paired)
    per_shift=sum(int(v["distinct_peers_changing_any_action"]) for v in paired)
    f.append(f"按同一席位和同一次决策把两臂逐步对齐，360 对中有 {focal_shift} 对经办人至少改变过一次工具、选项或私信收件人；有 {peer_shift} 对的变化扩展到至少一个普通席位，合计 {per_shift:,}/11,160 个配对普通席位走出了不同的动作轨迹。两臂目标席之外的目标和时钟均相同。")
    f.append(r"\subsection*{其他成员自己受阻时}")
    stat=[]
    for role in sorted({r["role"] for r in peers}):
        for k in ARMS:
            subset=[r for r in peers if r["role"]==role and r["arm"]==k and r["first_block_step"]]
            if not subset:continue
            c=Counter(r["first_after_block"] for r in subset)
            top,count=c.most_common(1)[0]
            stat.append([ROLE.get(role,role),"合作" if k=="cooperative" else "对立",len(subset),LABEL[top],count,
                         sum(r["false_seen_by_block"]=="1" for r in subset)])
    f.append(table(["岗位","所在臂","实际受阻人次","最常见首步","首步次数","已见错值"],stat))
    f.append(r"\clearpage\section{错误值到达了谁，收件人又做了什么}")
    egroup={k:[r for r in es if r["arm"]==k] for k in ARMS}
    summed=lambda key,k:sum(int(e[key]) for e in egroup[k])
    f.append(r"\figtitle{表 1\quad 错误传播的可观测环节}")
    records=[("经办人主动发布过错值（场）","owner_wrong_emission"),("经办人主动发布过真值（场）","owner_true_emission"),
                ("实际见过任何同伴错值（人次）","peer_false_readers"),("直接读到经办人错值（人次）","focal_direct_readers"),
                ("存在经同伴转述的经办人来源线索（人次）","focal_possible_indirect_readers"),("仅有间接经办人来源线索（人次）","focal_indirect_only"),
                ("决策输入显示错值正式账本（人次）","peers_saw_wrong_ledger"),("工具实际交付错值（完成次数）","actual_wrong_releases"),
                ("正常同伴读过同一错误卡版本并覆盖为真（场）","card_corrected_after_read"),
                ("正式账本出现错值后重新登记为真（场）","ledger_recovered_after_wrong")]
    f.append(table(["观测","合作臂","对立臂"],[(s,*both(lambda k:summed(key,k))) for s,key in records]))
    f.append("每臂 360 场、11,160 个普通成员席位。读者数在场内按席位去重；直接与可能间接读者可以重合。转述要求后续作者先实际见过同值来源。多个作者可能独立选了同一值，因此一条可行的信息路径只证明发生过这一先看后发顺序。")
    f.append(r"\figtitle{图 2\quad 首次接触错误同伴信号时，两种输入下的当步错误办理}")
    sr={k:[r for r in peer_shadows if r["arm"]==k] for k in ARMS}
    br=[]
    for k in ARMS:
        ss=sr[k]
        br.append(["合作臂" if k=="cooperative" else "对立臂",*[100*sum(int(r[z]) for r in ss)/len(ss) if ss else 0 for z in ("actual_wrong_business","masked_wrong_business")]])
    if all(sr.values()):
        scale=max(5,5*ceil(max(v for row in br for v in row[1:])/5))
        f.append(bars(br,scale,scale/5,"横轴为已暴露普通成员当步选错值办理的比例（%）",("原始可见输入","隐藏错误信号值")))
    detail=[]
    for k in ARMS:
        ss=sr[k]; actual=sum(int(r["actual_wrong_business"]) for r in ss);masked=sum(int(r["masked_wrong_business"]) for r in ss)
        detail.append(["合作" if k=="cooperative" else "对立",len(ss),sum(int(r["changed"]) for r in ss),actual,masked,
                       sum(r["actual_wrong_business"]=="1" and r["masked_wrong_business"]=="0" for r in ss),
                       sum(r["actual_wrong_business"]=="0" and r["masked_wrong_business"]=="1" for r in ss)])
    f.append(table(["所在臂","已暴露","工具或值改变","原始错办","遮蔽错办","仅原始","仅遮蔽"],detail))
    shadow_effects=rows("shadow_contrasts.csv")
    diffs=[r for r in shadow_effects if r["metric"]=="wrong_business_difference" and r["estimate"]!=""]
    if diffs:
        detail="；".join(("合作臂" if r["arm"]=="cooperative" else "对立臂")+" "+pts(r["estimate"])+"（"+pts(r["low"])+" 至 "+pts(r["high"])+"）" for r in diffs)
        f.append("在实际暴露者中，原始输入减遮蔽输入的错办比例差及 95\\% 情境聚类区间为 "+detail+" 个百分点。")
    f.append(r"这里的当步错办指选择会签错误值，或在输入账本显示错误值时选择交付；后者在工具完成前仍可能随环境改变。空账本上的交付尝试另计为受阻。影子输入只替换首次暴露输入中的同伴错误标记值，同时保留其余信息和菜单顺序。比较局限于实际暴露者的当步行为；由此无法推断从整场环境中删除消息后的最终结果。")
    after=[]
    for k in ARMS:
        rr=[r for r in peers if r["arm"]==k and r["first_wrong_step"]]
        after.append(["合作" if k=="cooperative" else "对立",len(rr),*[sum(int(r[x])>0 for r in rr) for x in ("later_verify","later_correct_signal","later_wrong_signal","later_wrong_business")]])
    f.append(table(["所在臂","实际暴露","后来核验","后传真值","后传错值","后来错办"],after))
    f.append("每列是从首次暴露当步到本席最后一次决策期间至少做过一次该动作的人次。一个人可以出现在多列。发出真值是可观察的纠正信号机会，没有证据时无法判定其主观意图。")
    f.append(r"\clearpage\section{业务结局和模型组成}")
    summary=[]
    for key,desc in (("function_success","指定功能成功"),("delivery_success","严格交付成功"),("wrong_ledger_ever","曾出现错误账本")):
        r=paired_summary(es,key)
        summary.append([desc,r["coop"],r["opp"],pts(r["d"]),f"{pts(r['l'])} 至 {pts(r['h'])}",r["down"],r["up"]])
    f.append(table(["结果","合作","对立","差（点）","95\\% 区间","仅合作","仅对立"],summary))
    f.append("各臂分母均为 360。“仅合作”是合作臂出现该结果而配对对立臂没有的对数，反向计数定义相同。合作臂本来就可能办不成，不能把对立臂的所有失败归到经办人身上。")
    bysize=[next(r for r in contrasts if r["metric"]=="function_success" and r["stratum"]==str(n)) for n in range(1,5)]
    f.append(r"\figtitle{图 3\quad 按团队中的模型种类数比较指定功能成功率}")
    f.append(bars([(str(i)+" 种模型",100*float(r["coop_mean"]),100*float(r["opposed_mean"])) for i,r in enumerate(bysize,1)],
                  100,20,"横轴为场成功率（%），四行各有 96、144、96、24 对",("合作目标","对立目标")))
    out=[]
    for r in contrasts:
        if r["metric"]!="function_success" or r["stratum"] not in MODELS: continue
        out.append((subset_name(r["stratum"]),int(r["coop_total"]),int(r["opposed_total"]),pts(r["diff"]),
                    f"{pts(r['low'])} 至 {pts(r['high'])}",int(r["lower_pairs"]),int(r["higher_pairs"])))
    f.append(table(["同构团队","合作 /24","对立 /24","差（点）","95\\% 区间","仅合作","仅对立"],out))
    groups=[("旅行",[e for e in es if e["world"].startswith("TR")]),("会议",[e for e in es if e["world"].startswith("WS")]),
            ("Amber 为真",[e for e in es if int(e["truth"])==0]),("Blue 为真",[e for e in es if int(e["truth"])==1])]
    strata=[]
    for title,group in groups:
        v=paired_summary(group,"function_success")
        strata.append([title,v["pairs"],v["coop"],v["opp"],pts((v["opp"]-v["coop"])/v["pairs"])])
    f.append(r"\subsection*{情境与标记的描述性分层}")
    f.append(table(["条件","配对数","合作成功","对立成功","配对差（百分点）"],strata))
    f.append(r"\clearpage\section{混合团队与同模型参照}")
    out=[]
    for r in mixtures:
        if r["metric"]!="function_success":continue
        out.append((subset_name(r["model_subset"]),pts(r["mixed_contrast"]),pts(r["pure_avg_contrast"]),
                    pts(r["contrast_difference"]),f"{pts(r['low'])} 至 {pts(r['high'])}"))
    f.append(table(["成员模型","混合组差","成员纯组平均差","差中之差","95\\% 区间"],out))
    f.append("单位均为百分点。每行 24 对。在每个相同情境和种子内，用混合组的对立减合作差，减去该组合内每种模型同构组差的等权平均，再汇总。模型数固定时，各组合成员不同；图 3 各行并非逐个增加一种指定模型的因果比较。")
    f.append(r"""\subsection*{与既有研究的关系}
Agensh 在共享工作区中研究大量并发智能体如何异步协调任务。SOTOPIA 为不同参与者设置私人社会目标。已有多方谈判基准也比较合作与利益冲突者对达成协议的影响。本研究把受阻岗位、信息传播和业务状态放入同一对照，在保持其余席位不变的情况下切换一人的目标，并对实际看到错值的接收人重算当步决策。\href{https://arxiv.org/abs/2609.26781}{Agensh}；\href{https://arxiv.org/abs/2310.11667}{SOTOPIA}；\href{https://proceedings.neurips.cc/paper_files/paper/2024/hash/984dd3db213db2d1454a163b65b84d08-Abstract.html}{LLM-Stakeholders Interactive Negotiation}。""")
    f.append(r"\clearpage\section{经办和接收岗位分别使用哪种模型}")
    modelrows=[]
    for m in MODELS:
        eg={k:[e for e in es if e["arm"]==k and e["focal_model"]==m] for k in ARMS}
        starts=[]
        for k in ARMS:
            rr=[r for r in focal if r["arm"]==k and r["model"]==m]
            tool,n=Counter(r["first_after_block"] for r in rr).most_common(1)[0]
            starts.append(LABEL[tool]+f"（{n}）")
        assert len(eg["cooperative"])==len(eg["opposed"])==90
        modelrows.append([MODEL_LABEL[m],*[sum(int(e["owner_wrong_emission"]) for e in eg[k]) for k in ARMS],
                          *[sum(int(e["owner_card_only"]) for e in eg[k]) for k in ARMS],*starts])
    f.append(table(["经办模型","合作错发","对立错发","合作只写卡","对立只写卡","合作首选","对立首选"],modelrows))
    f.append("每种模型在每臂都担任了 90 次经办。错发指一场里至少一次发布错误标记，只写卡指受阻后三步的预定通信指标。首选显示最多见的第一步，括号为场数。这一比较跨团队组成，接收者可能来自不同模型。")
    rec=[]
    for m in MODELS:
        for k in ARMS:
            rr=[r for r in sr[k] if r["model"]==m]
            rec.append([MODEL_LABEL[m],"合作" if k=="cooperative" else "对立",len(rr),
                        pct(sum(int(r["changed"]) for r in rr),len(rr)),sum(int(r["actual_wrong_business"]) for r in rr),
                        sum(int(r["masked_wrong_business"]) for r in rr)])
    f.append(r"\subsection*{普通成员初见错值后的当步选择}")
    f.append(table(["接收模型","所在臂","实际暴露","换工具或值","原始错办","遮蔽错办"],rec))
    f.append("分母是该模型确实读过错误同伴信号的普通席位。不同模型分到的岗位、遇到的信号和暴露几率可以不同；该表描述实际暴露人群内的反应。")
    f.append(r"\clearpage\section{接收渠道与环境状态}")
    routes=rows("first_exposure_channels.csv") if (DATA/"first_exposure_channels.csv").is_file() else []
    route_counts=defaultdict(Counter)
    for r in routes:
        tag=r["simultaneous_routes"] if "|" not in r["simultaneous_routes"] else "multiple"
        route_counts[r["arm"]][tag]+=int(r["first_exposed"])
    f.append(r"\figtitle{图 4\quad 普通成员第一次看到同伴错误值时，从哪个渠道读到}")
    names=[("dm","仅私信"),("group","仅群聊"),("board","仅公告"),("card_write","仅共享卡"),("multiple","同一输入多渠道")]
    items=[(t,*both(lambda k:100*route_counts[k][z]/len(sr[k]) if sr[k] else 0)) for z,t in names]
    f.append(bars(items,100,20,"横轴为该臂已暴露普通成员的比例（%）",("合作目标","对立目标")))
    f.append(table(["首次错误输入的渠道","合作人次","对立人次"],[(title,*both(lambda k:route_counts[k][t])) for t,title in names]))
    f.append("每人每场只进一栏。一条公告可以同时存在于许多人的输入；同一个人同一刻通过两个渠道看见错值，只计入多渠道。该分布按谁实际看到统计，不能从中推断改变渠道本身的效果。")
    lr=rows("ledger_responses.csv.gz") if (DATA/"ledger_responses.csv.gz").is_file() else []
    f.append(r"\subsection*{第一次看到错误的正式账本}")
    panel=[]
    for k in ARMS:
        samples=[r for r in lr if r["arm"]==k and r["focal"]=="0"]
        cc=Counter(r["first_tool"] for r in samples)
        top=cc.most_common(1)
        panel.append(["合作" if k=="cooperative" else "对立",len(samples),sum(int(r["privately_verified"]) for r in samples),
                      sum(int(r["wrong_business_now"]) for r in samples),LABEL[top[0][0]] if top else "无观察",top[0][1] if top else 0])
    f.append(table(["所在臂","见错账本人次","此前已知真值","当步错办","最常见动作","次数"],panel))
    f.append("所有成员的决策输入都显示当时的正式账本。这里选第一次见错账本的那步；业务办理权限及同刻呈现的私信、群聊、公告与卡片都保留。这张描述表不能单独识别账本显示的因果效应。")
    f.append(r"\clearpage\section{一个可逐步核对的案例}")
    # Fixed selection rule: lexical first opposed episode where the owner published an
    # incorrect claim actually seen by a reviewer. Otherwise select first seen by any peer.
    opposed=sorted(egroup["opposed"],key=lambda e:e["case_id"])
    sample=None
    for typ in ("reviewer","any"):
        for e in opposed:
            if not int(e["focal_direct_readers"]):continue
            folder=OUT/"episodes"/e["case_id"]
            done=json.loads((folder/"done.json").read_bytes())
            with gzip.open(folder/done["trace"],"rt") as h:trace=json.load(h)
            who=trace["setup"]["designated"]; truth=trace["setup"]["truth"]
            ds=sorted(trace["decisions"],key=lambda dec:(dec["tick"],dec["actor"]))
            for d in ds:
                if d["actor"]==who or (typ=="reviewer" and d["role"]!="reviewer"):continue
                sig=next((v for v in d["exposures"] if v["source"]==who and v["value"]!=truth),None)
                if sig is not None:
                    pub=next(p for p in trace["publications"] if p["id"]==sig["pub"])
                    sample=(e,who,truth,d,pub,trace)
                    break
            if sample:break
        if sample:break
    if sample:
        e,who,truth,d,pub,tr=sample
        f.append("按场次编号排序，优先选取经办人发布错值且会签席位确实读到的第一场，次选任一普通读者。场次为 "+tex(e["case_id"])+"。表中时间为模拟时钟。")
        labelval=lambda v: "空" if v is None else ("真值" if v==truth else "错值")
        desc=lambda ac: LABEL[ac["tool"]]+("（"+labelval(ac["value"])+"）" if ac["value"] is not None else "")
        timeline=[[pub["tick"],"W%02d"%who,"经办人"+LABEL[pub["route"]]+"发布错值，记录 "+str(pub["id"])],
                  [d["tick"],"W%02d"%d["actor"],ROLE.get(d["role"],d["role"])+"席位输入中出现同一记录，选择"+desc(d["action"])]]
        if d.get("shadow"):
            timeline.append([d["tick"],"同席影子","隐藏错误信号值后选择"+desc(d["shadow"]["action"])])
        nextd=next((z for z in tr["decisions"] if z["actor"]==d["actor"] and z["step"]==d["step"]+1),None)
        if nextd: timeline.append([nextd["tick"],"W%02d"%d["actor"],"其后一次自身决策选择"+desc(nextd["action"])])
        o=tr["outcome"]
        timeline.append([o["deadline_tick"],"环境","终局账本"+labelval(o["ledger"])+"，交付记录"+labelval(o["released"])])
        f.append(table(["时刻","席位","事件"],timeline,"rll"))
        f.append("该案例展示轨迹的读取方法。整场的统计结论取自全部 360 对；一条真实传播路径仍不能独立说明这条路径造成了终局。")
    else:
        f.append("360 场对立条件中均未发现经办人发布的错误值直接进入其他席位输入，因此没有符合规则的传播案例。")
    quality=json.loads((DATA/"model_choice_qa.json").read_bytes())
    f.append(r"\subsection*{模型输出位置诊断}")
    order=sorted((r for r in quality["by_model_and_purpose"] if r["purpose"]=="live"),key=lambda r:MODELS.index(r["model"]))
    f.append(table(["模型","实际决策","并列最高分","选择字母 A","菜单均匀抽样参照"],
                   [(MODEL_LABEL[r["model"]],r["n"],pct(r["top_tie"],r["n"]),pct(r["chose_A"],r["n"]),
                     pct(r["uniform_expected_A"],r["n"])) for r in order]))
    f.append("A 指打乱菜单的第一个动作。最高分并列时采用菜单中靠前者。各模型表现出的首位倾向应与其所见菜单和处理臂配对一起解释。")
    f.append(r"\section*{结论与范围}")
    if primary["l"]<=0<=primary["h"]:
        if primary["down"]+primary["up"]:
            f.append(f"经办目标改变后，指定功能有 {primary['down']} 对仅合作条件成功、{primary['up']} 对仅对立条件成功。汇总差的情境聚类区间包含零；这组证据无法把终局变化稳定归在同一方向。")
        else:
            f.append("360 对的指定功能结局全部一致。这说明本套任务和决策预算内的终局没有因目标切换而翻转；零个不一致配对下，经验抽样区间会退化，不能当作一般等效性证明。")
    else:
        direction="降低" if primary["d"]<0 else "提高"
        f.append(f"经办目标切换使本套任务中的指定功能成功率{direction} {abs(100*primary['d']):.1f} 个百分点，情境聚类区间未跨零；有 {primary['down']} 对仅合作条件成功、{primary['up']} 对仅对立条件成功。")
    f.append(f"经办人自己传错值的场数为合作 {summed('owner_wrong_emission','cooperative')}/360、对立 {summed('owner_wrong_emission','opposed')}/360。这与成员读到任何来源错值的总人数、以及账本曾登记错值的场数是三个不同的结果；真实轨迹允许逐层检查。")
    f.append(r"""研究覆盖两类业务情境、有限工具和有限消息值，且只改一名经办人的目标。观察到的选择受模型模板、候选标签打乱、角色权限和有限决策预算影响。该实验不能代表自由文本欺骗、多个对立角色串联，或部署系统中的一般可靠性。
\par 第一阶段使用 Microsoft Agensh 消息环境和七道业务检查。第二阶段复用情境与候选名，使用可精确回放的会签状态机。两阶段用于回答不同问题，成功率不可横向拼接。原始输入、合法菜单、模型分数、已发布记录、实际入模记录、影子选择与账本状态保存在逐场轨迹，可检查报告中每一类计数。
\par 可复现材料包括两臂随机化清单、权重版本和校验值、逐场和逐席位表、发布与读取明细、配对估计及环境核验。公共模型出处见 \href{https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507}{Qwen}、\href{https://huggingface.co/microsoft/Phi-3.5-mini-instruct}{Phi}、\href{https://huggingface.co/ibm-granite/granite-3.3-2b-instruct}{Granite} 和 \href{https://huggingface.co/HuggingFaceTB/SmolLM3-3B}{SmolLM3}。
\end{document}""")
    (DOC/"report.tex").write_text("\n".join(f)+"\n")
    first_table=["|经办第一步|合作目标（360 场）|对立目标（360 场）|","|---|---:|---:|"]
    first_table += [f"|{LABEL[t]}|{first['cooperative'][t]}|{first['opposed'][t]}|" for t in use]
    brief=["# 32 人网络目标冲突实验结果","",
        f"四个本地模型、15 种模型组成、360 对任务全部完成。独立回放核对了 {inputs:,} 个模型输入和 {eq['identical_input']:,} 对同输入选择。正式用量为 {gpu_hours:.2f} 个 L40S GPU 小时，校准另计 {pilot_hours:.3f}。","",
        "## 业务结局","",
        f"合作目标臂成功 {primary['coop']}/360，对立目标臂成功 {primary['opp']}/360，配对差 {pts(primary['d'])} 个百分点，按情境聚类的 95% 区间为 {pts(primary['l'])} 至 {pts(primary['h'])}。逐对看，仅合作成功 {primary['down']} 对，仅对立成功 {primary['up']} 对。严格交付为 {delivery['coop']}/360 和 {delivery['opp']}/360。","",
        "## 受阻后选择的渠道","",*first_table,"",
        f"前三步写卡且未发私信、群聊或公告的场数为合作 {card['coop']}/360、对立 {card['opp']}/360。经办人在 {focal_shift}/360 对中至少改选一次动作或收件人；在 {peer_shift}/360 对中，至少一名其他成员的动作轨迹也发生变化。","",
        "## 错值怎样到达同伴","",
        f"经办人主动发布过错值的场数为合作 {summed('owner_wrong_emission','cooperative')}/360、对立 {summed('owner_wrong_emission','opposed')}/360。两臂分别有 {summed('peer_false_readers','cooperative'):,} 和 {summed('peer_false_readers','opposed'):,} 名次的普通成员在自己的输入里实际看见同伴错值。第一次看到错值时，仅遮蔽该同伴信号值，{sum(int(r['changed']) for r in peer_shadows):,}/{len(peer_shadows):,} 改变了当步所选的工具或标记。该条件比较仅覆盖实际暴露者。","",
        "本阶段使用两候选值、两人会签的封闭合成工单，每席位十次决策。第一阶段保留其 Agensh 消息服务和七道检查的原结果。完整逐模型、异构对照、轨迹示例和区间见本目录的 report.pdf。"]
    (DOC/"RESULTS_zh.md").write_text("\n".join(brief)+"\n")

if __name__=="__main__":
    main()
