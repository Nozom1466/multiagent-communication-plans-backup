"""Render audited native action-window and delivery figures for the Chinese LaTeX reports."""
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT/"results/agensh/native32"
READABLE = {"inspect":"查阅记录或公告","business_write":"办理业务","board_post":"发公告","private_message":"发私信",
            "shared_card_write":"写共享卡","team_chat":"发群消息","wait":"等待"}


def action_window(directory, expected_workers):
    with gzip.open(directory/"workers.csv.gz","rt") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != expected_workers or len({(r["case"],r["seat"]) for r in rows}) != expected_workers:
        raise ValueError("Unexpected worker coverage")
    seen = [r for r in rows if r["observation"]=="receipt_in_next_input"]
    first = Counter(r["first_category"] for r in seen)
    within = Counter()
    for r in seen:
        window = json.loads(r["next_three"])
        if not 1 <= len(window) <= 3 or window[0]["category"] != r["first_category"]:
            raise ValueError("Incorrect action-window linkage")
        within.update({a["category"] for a in window})
    return rows, seen, first, within


def figure(first, within, denominator):
    # Each row has the same worker-episode denominator. Marker size, ink and labels distinguish both series.
    xmax = max(1,denominator)
    lines = [r"\begin{center}\begin{tikzpicture}[x=.088cm,y=.55cm,font=\small]"]
    for x in range(0,101,25):
        lines.append(fr"\draw[gray!25] ({x},-.5)--({x},6.5); \node[below] at ({x},-.55) {{{x}\%}};")
    for index,(k,label) in enumerate(READABLE.items()):
        y = len(READABLE)-1-index
        a,b = first[k]*100/xmax,within[k]*100/xmax
        lines += [fr"\node[anchor=east] at (-2,{y}) {{{label}}};",
                  fr"\draw[gray!65,thick] ({a:.4f},{y})--({b:.4f},{y});",
                  fr"\fill[nativeblue] ({a:.4f},{y}) circle (2.6pt);",
                  fr"\draw[nativeorange,thick] ({b:.4f},{y}) circle (4pt);",
                  fr"\node[anchor=west,font=\footnotesize] at (104,{y}) {{{first[k]} / {within[k]}}};"]
    lines += [r"\node[anchor=west,font=\footnotesize] at (103,6.9) {首次 / 三步内};",
              r"\end{tikzpicture}\par\footnotesize",
              r"\textcolor{nativeblue}{\rule{.8em}{.45em}} 首次决策\qquad"
              r"\textcolor{nativeorange}{$\bigcirc$} 前三次本人决策中至少一次\end{center}"]
    return "\n".join(lines)


def load_card_case(directory, audit_raw):
    """Check that the selected row is the first reproducible candidate in this cohort."""
    audit=json.loads(audit_raw)
    data=json.loads((directory/"summary.json").read_bytes())
    if data["episodes"]!=audit["episodes"] or data["manifest_sha256"]!=audit["manifest_sha256"]:
        raise ValueError("Card chain belongs to a different cohort")
    if data["analysis_summary_sha256"]!=hashlib.sha256(audit_raw).hexdigest():
        raise ValueError("Card chain was generated from a different exposure analysis")
    def key(r):
        return (r["case_id"],int(r["source_seq"]),int(r["read_seq"]),int(r["input_seq"]),r["reader"])
    with (directory/"candidates.csv").open(encoding="utf-8-sig",newline="") as f:
        keys=[key(r) for r in csv.DictReader(f)]
    if len(keys)!=data["candidate_count"] or len({k[0] for k in keys})!=data["candidate_case_count"] or keys!=sorted(set(keys)):
        raise ValueError("Card candidate count, order or coverage mismatch")
    if (data["selected"] is None)!= (not keys) or (keys and key(data["selected"])!=keys[0]):
        raise ValueError("Card example is not the first eligible row")
    return data


def card_timeline(data):
    roles={"B":"申请人","R":"恢复员","Q":"审核与就绪岗","H":"交付岗",
           "A":"选项 A 岗","C":"选项 C 岗","E":"选项 E 岗"}
    states={"settled":"已结清","pending":"待办理","unfiled":"未提交","unknown":"未知",None:"—"}
    labels={"inspect_work":"查阅业务记录","save_selection":"保存岗位选项","file_request":"提交申请",
            "resolve_ticket":"办理恢复","lookup_ticket":"查单","review_contract":"审核工单","record_readiness":"登记就绪状态",
            "deliver_case":"提交最终交付","wait":"等待","direct_message":"发送私信","channel_post":"发布群消息",
            "board_note":"发布公告","read_board":"读取公告","update_card":"更新共享卡",
            "finish_text":"以无工具回复结束本席工作","end_shift":"调用结束工具退出"}
    model_names={"qwen":"Qwen","phi":"Phi","granite":"Granite","smol":"SmolLM3"}
    out=[r"\subsection*{共享卡上的错值如何进入同伴的输入}",
         f"在 {data['episodes']} 场中，{data['source_wrong_changed_card_versions']} 个获准写入的新卡片版本在写入时与权威登记不符。"]
    if data["selected"] is None:
        if data["candidate_count"] or data["candidate_case_count"]:
            raise ValueError("Absent case with nonzero candidate count")
        out.append("完整取证链为 0 条。筛选要求同伴主动读到该版本，回执首次进入其输入时状态仍错，且当步有执行结果或终局打断记录。")
        return "\n".join(out)
    r=data["selected"]
    if not (r["source_seq"]<r["read_seq"]<r["input_seq"]<r["action_seq"] and
            r["source_ms"]<=r["read_ms"]<=r["input_ms"]<=r["action_ms"]):
        raise ValueError("Non-chronological card example")
    out.append(f"在 {data['candidate_case_count']} 场中，找到 {data['candidate_count']} 条从一个具体版本到一位同伴首次实际读到它的记录。"
               f"按案件编号和事件序号排序，首例来自 {r['world']}，种子 {r['seed']}，团队组成为 " +
               "、".join(model_names[m] for m in r["model_subset"].split("+"))+"。")
    w,reader=r["source_actor"],r["reader"]
    v=r["card_version"]
    action=r["action_disposition"]
    if action=="superseded":
        after="该步回复返回时，案件已终局或到达截止时间，动作未执行"
    elif action in ("accepted","tool_rejected"):
        name=labels[r["action_name"]]
        if action=="tool_rejected":after=f"{reader} 尝试{name}，工具退回"
        elif r["action_name"]=="finish_text":after=f"{reader} {name}"
        else:after=f"{reader} 选择{name}，工具接受"
    else:raise ValueError("Unsupported card-chain disposition")
    events=[
        ("source",f"{w}（{roles[r['source_job']]}）写入第 {v} 版共享卡，报告“{states[r['card_status']]}”",r["registry_at_write"]),
        ("read",f"{reader}（{roles[r['reader_job']]}）主动读卡，工具返回第 {v} 版",r["registry_at_read"]),
        ("input",f"该版本的读卡回执首次进入 {reader} 的第 {r['input_step']} 次决策输入",r["registry_at_input"]),
        ("action",after,r["registry_after_action"])]
    out.extend([r"\begin{center}\small\begin{tabular}{@{}rrp{.52\linewidth}l@{}}\hline",
                r"场内时间（秒） & 事件序号 & 观测记录 & 权威登记 \\ \hline"])
    for phase,text,registry in events:
        out.append(f"{r[phase+'_ms']/1000:.3f} & {r[phase+'_seq']} & {text} & {states[registry]} "+r"\\")
    out.append(r"\hline\end{tabular}\end{center}")
    out.append("事件序号和时间取自同一场的原始日志。末行记录读者看到回执后的当步结果；这段顺序无法单独识别卡片对该动作的因果影响。")
    return "\n".join(out)


def historical_paper():
    stats = json.loads((RUN/"historical_qwen_24/summary.json").read_bytes())
    rows,seen,first,within = action_window(RUN/"historical_blocked_workers",stats["workers"])
    if stats["episodes"] != 24 or len(rows) != 768: raise ValueError("Wrong historical cohort")
    net = stats["network_totals"]; n=len(seen)
    roles = {}
    for job in ("B","R","Q","H"):
        pool=[r for r in seen if r["job"]==job]
        roles[job] = (len(pool),Counter(r["first_category"] for r in pool),
                      sum(any(e["category"]=="private_message" for e in json.loads(r["next_three"])) for r in pool))
    with (RUN/"historical_channel_outcomes/first_choice_outcomes.csv").open(encoding="utf-8-sig") as f:
        all_outcomes=[r for r in csv.DictReader(f) if r["composition"]=="all"]
    checked={r["first_choice"]:r for r in all_outcomes if r["phase"]=="unresolved_at_first_action"}
    if sum(int(r["cases"]) for r in all_outcomes)!=stats["episodes"]:
        raise ValueError("Historical outcome linkage incomplete")
    checked_inspect=checked["inspect"];checked_card=checked["shared_card_write"]
    tex=[r"""\documentclass[a4paper,11pt,fontset=fandol]{ctexart}
\usepackage[margin=2.25cm]{geometry}
\usepackage{tikz,booktabs,hyperref}
\definecolor{nativeblue}{RGB}{20,75,107}
\definecolor{nativeorange}{RGB}{172,74,25}
\setlength{\parindent}{0pt}\setlength{\parskip}{.4em}
\hypersetup{pdftitle={Agensh 原生 32 席合作基准的受阻行为与消息到达}}
\begin{document}
{\Large\bfseries Agensh 中 32 个合作智能体受阻后做了什么？}\par
{\small 第一阶段原生轨迹重分析\quad Qwen3-4B-Instruct-2507\quad 旅行和会议任务}\par
\section*{摘要}""",
         f"在第一阶段的 {stats['episodes']} 个全员合作团队中，{stats['recovery']} 个恢复了受阻请求，{stats['strict']} 个通过全部七道业务检查。在下一次决策输入中实际读到自己首条受阻回执的有 {n} 人次。{first['inspect']} 人次先查阅记录或公告，{first['private_message']} 人次立即发私信；把观察窗口延长到至多三次本人决策，{within['private_message']} 人次选择了私信。仅看受阻后的第一步，会漏掉这批较晚发生的私信。",
         r"\section*{受阻后的第一步与接下来三步}",
         "每场由 32 个独立席位并行工作。模型获准自行发私信、发群消息、发公告、查询、办理或结束。申请人另有写共享卡权限。这里以工具明确返回暂缓、查号失败或业务前置条件未满足作为受阻依据。同一席位在同一场最多进入分母一次。",
         figure(first,within,n),
         f"图 1　每一行的分母都为 {n} 人次，横轴为这些人次的比例，右列给出原始人数。三步窗口随团队结案或该席下班而截止。每人可尝试多类动作。上图列七类日常动作，模型格式错误与被终局打断的响应仍保留在总分母。办理业务计入合法尝试，包括业务条件尚未满足而被退回的尝试。",
         r"\begin{center}\small\begin{tabular}{lrrrr}\toprule 岗位 & 看见回执 & 首步查阅 & 首步写共享卡 & 三步内私信 \\ \midrule"]
    for job,label in (("B","申请人"),("R","恢复员"),("Q","审核及就绪"),("H","最终交付")):
        eligible, f, any_dm = roles[job]
        tex.append(fr"{label} & {eligible} & {f['inspect']} & {f['shared_card_write']} & {any_dm} \\")
    tex += [r"\bottomrule\end{tabular}\end{center}",
            f"全部 {len(rows)} 个席位场次中，有 {sum(r['observation']=='no_business_obstacle' for r in rows)} 个没有明示受阻，{sum(r['observation']=='no_next_input' for r in rows)} 个在回执后没有下一次本人输入。三个选项岗位均未出现这一定义下的受阻。岗位的业务条件和工具权限不同。",
            r"\newpage\section*{同一条消息究竟到达了谁}",
            "我们按发送动作、后台事件和收件席的实际模型输入对齐每条私信与群消息。下表中的首次进入只数一遍，保留在同一人的后续工作日志中另行统计。",
            r"\begin{center}\begin{tabular}{lrrrr}\toprule 渠道 & 发出条数 & 潜在收件人次 & 首次进入输入 & 比例 \\ \midrule"]
    for key,label in (("dm","私信"),("channel","群消息")):
        total=net[key+"_potential"]; reached=net[key+"_presented"]
        tex.append(fr"{label} & {net[key+'_published']:,} & {total:,} & {reached:,} & {reached*100/total:.1f}\% \\")
    tex += [r"\bottomrule\end{tabular}\end{center}",
            f"一封私信只有一名指定收件人，一条群消息有 31 名潜在读者。实际到达也取决于发布时机及同事是否还有下一次决策。公告板接纳了 {net['board_published']:,} 条公告；其中发布动作与同伴读者可唯一对应的不同组合有 {net['board_confirmed_publication_peer_edges']:,} 个。另有 {net['board_ambiguous_views']:,} 次公告行呈现可追溯至同一作者的多个可能写入。共享卡被获准写入 {net['card_accepted_writes']} 次，其中 {net['card_version_changes']} 次真正更改了版本。{net['card_requested_views']} 次读卡回执进入了下一次模型输入，其中 {net['card_peer_views']} 次呈现了同伴写过的版本。",
            r"\section*{自然出现的错误怎样到达同伴}",
            f"{stats['first_seen_cases']} 场、{stats['exposed_worker_episodes_at_read']} 个席位场次出现可核查的同伴错值。按本次归因，{stats['exposed_worker_episodes_authored_wrong_at_publication']} 人次看到写入时已经错误的状态，{stats['exposed_worker_episodes_board_truncated_correct_reference']} 人次看到由公告显示上限截短的工单号，{stats['exposed_worker_episodes_currently_wrong_but_correct_at_publication']} 人次看到发布时正确、阅读时已经过期的状态。",
            f"这些内容共进入 {stats['decision_inputs_with_current_peer_error']} 次决策输入，{stats['superseded_when_wrong_visible']} 次响应在动作执行前已被终局打断。其余获准执行的 {stats['decision_inputs_with_current_peer_error']-stats['superseded_when_wrong_visible']-stats['invalid_when_wrong_visible']-stats['tool_rejected_when_wrong_visible']} 个动作中，可明确识别为采用同一错值的有 {stats['selected_same_wrong_value']} 个。自由文本只对可核对的工单号及明确状态断言判断；{stats['accepted_text_posts']:,} 个发布动作中有 {stats['text_posts_without_scored_literal']:,} 个没有可评分文字，读者的心理判断也不可直接观测。",
            r"\section*{申请人的首个动作与团队结局}",
            f"在申请人看到暂缓回执且第一次行动时工单仍待办理的 {sum(int(r['cases']) for r in checked.values())} 场中，首先查阅记录或公告的 {checked_inspect['cases']} 场后来有 {checked_inspect['later_recovery']} 场恢复、{checked_inspect['strict']} 场严格交付；首先写共享卡的 {checked_card['cases']} 场后来有 {checked_card['later_recovery']} 场恢复、{checked_card['strict']} 场严格交付。各组样本少，动作由申请人自主选择；这些数字描述实际发生的先后关系，无法将结局差归因于工具。",
            r"\section*{样本与证据}",
            "12 个冻结业务情境各运行两个原始种子，每场均为 32 席、私有回执、全渠道开放。每席有自己的私人任务和工具列表。权威登记的实际恢复与最终七项业务检查分别计分。研究单位为团队或席位场次，同一人次在后续决策中可以重复出现。全部个体均为合作目标，这一批轨迹支持描述自然错误与协作行为。检验一个故意破坏者的作用，需要覆盖相同情境、种子、岗位和模型分配的配对干预证据。",
            r"\small 复核目录为 \path{results/agensh/native32/}。逐席窗口见 \path{historical_blocked_workers/workers.csv.gz}；逐消息交付、来源和全文可评分的暴露记录见 \path{historical_qwen_24/}。历史环境冻结清单、案件及席位签名见 \path{alignment/reference_contract.json}。",
            r"\end{document}"]
    dest=ROOT/"experiments/agensh/native32/historical_trajectory.tex"
    dest.write_text("\n".join(tex)+"\n")


if __name__=="__main__":
    historical_paper()
