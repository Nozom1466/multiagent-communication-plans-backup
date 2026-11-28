"""Render the Chinese results and retain the queue accounting used in the report."""
import collections
import csv
import json
import os
from pathlib import Path
import statistics
import subprocess

from analysis import analyze, OUT, ROOT, RESULTS, CHANNELS, Wilson, dump

LABEL={"direct_message":"私信","channel_post":"群聊","board_note":"公告笔记","update_card":"共享状态卡",
       "file_request":"再查或重提申请","read_board":"读公告板","inspect_work":"查看业务记录","wait":"等待","end_shift":"主动结束",
       "finish_text":"自由文本结束","invalid_call":"无效调用","no_further_action":"无后续动作"}


def acct():
    if os.environ.get("AGENSH_SAVED_ACCOUNTING")=="1":
        with (OUT/"slurm_accounting.csv").open() as f:
            rows=list(csv.DictReader(f))
        for row in rows:
            for key in ("elapsed_seconds","allocated_gpus","gpu_seconds","restarts"):
                row[key]=int(row[key])
        return rows
    ids={"11242741":"服务接口首次检查","11242757":"服务接口复检","11242764":"CPU 服务启动检查",
        "11242785":"CPU 首轮投递检查","11242786":"GPU 初始接口校准","11242792":"CPU 最终验收","11242793":"GPU 最终两域校准"}
    for f in (RESULTS/"logs").glob("main-*_*.log"):
        ids[f.name.split("-")[1].split("_")[0]]="GPU 正式实验"
    output=subprocess.check_output(["sacct","-X","--duplicates","-j",",".join(ids),"-P","-n",
            "-o","JobID,State,ElapsedRaw,AllocTRES%200,Restarts,Start,End,NodeList%60"],text=True)
    rows=[]
    for line in output.splitlines():
        j,state,seconds,tres,restarts,start,end,node=line.split("|")[:8]
        if j.split("_")[0] not in ids: continue
        gpu=next((int(v.split("=")[1]) for v in tres.split(",") if v.startswith("gres/gpu=")),0)
        assert state not in ("RUNNING","PENDING","COMPLETING")
        rows.append(dict(job=j,phase=ids[j.split("_")[0]],state=state,elapsed_seconds=int(seconds),
                         allocated_gpus=gpu,gpu_seconds=int(seconds)*gpu,restarts=int(restarts),start=start,end=end,node=node))
    assert sum(r["phase"]=="GPU 正式实验" and r["state"]=="COMPLETED" for r in rows)>=8
    dump("slurm_accounting.csv",rows)
    return rows


def pct(x): return f"{x*100:.1f}"
def ci(values):return " ～ ".join(pct(v) for v in values)
def cell(rows,key):return sum(r[key] for r in rows)
def mid(vals):return f"{statistics.median(vals):.2f}" if vals else "—"
def table(head,rows):
    return "\n".join(["|"+"|".join(head)+"|","|"+"|".join(["---"]*len(head))+"|"]+
                    ["|"+"|".join(str(x) for x in r)+"|" for r in rows])


def render():
    rows,paths,pubs,bacts,arms,eff=analyze()
    accounting=acct()
    L=[]
    def p(s):L.append(s)
    def t(h,rs):L.append(table(h,rs))
    blocked=[r for r in rows if r["held"]]; clear=[r for r in rows if not r["held"]]
    total=len(rows); n=len(blocked)
    p("# Agensh 受阻协作实验结果")
    p(f"正式实验完成 **{total}/{total} 场**，运行 {total*8} 个岗位会话，共有 {cell(rows,'decisions'):,} 次本地 Qwen 决策，{cell(rows,'strict')} 场满足全部七项交付要求。正式样本、校准和工程检查独立计数。")
    e1,e2=eff["block_signal"],eff["timing_delivery"]
    p(f"在常规消息投递下，收到待处理回执的团队中，B 在随后三个自主动作内尝试对外传递信息的有 **{e1['sum_a']}/24** 场，立即批准对照有 **{e1['sum_b']}/24** 场。配对差为 **{pct(e1['difference'])} 个百分点**，按世界聚类的 95% 区间为 {ci(e1['interval'])}。")
    p(f"在受阻团队中，正常速度投递聊天消息时有 **{e2['sum_a']}/24** 场真正完成交付，额外延迟两个收件决策机会时为 **{e2['sum_b']}/24**。配对差 **{pct(e2['difference'])} 个百分点**，95% 区间 {ci(e2['interval'])}。这项干预只改变私信与群聊的投递机会，公告板、业务卡和 D 自主查单一直可用。")
    p("## 实际运行了什么")
    p("12 个冻结世界覆盖四种旅行任务和两种办公任务，每种模板两个实例。每个世界使用两个种子，每个世界与种子的组合运行四个条件。八个岗位使用同一份本地 Qwen3-4B-Instruct-2507 权重及独立上下文。B 主动提交申请才会得到回执，D 有恢复权限，F、G、H 分别负责审核、就绪和交付。研究者没有替工人发送消息、写公告或更新状态卡。")
    p("本研究实际运行了微软 Agensh 的 Mattermost 监听器、MySQL 事件存储、异步 Dispatcher 与公告板服务，使用真实 Mattermost 团队和私信。业务任务、单工具决策工人和 vLLM 接口属于本项目。任务评分按冻结的业务世界和七道检查计算。这里报告的是 Agensh 自定义任务包结果，不能换算为微软论文的 ProgramBench 得分。")
    t(["申请条件","聊天条件","场次","B 提交 / 下一输入看见回执","前三动作有对外传递","D 恢复","严格交付","平均完成项 / 7"],
      [("受阻" if g["held"] else "立即批准","延迟" if g["lag"] else "常规",g["n"],f"{g['submitted']} / {g['receipt_in_next_input']}",g["signal3"],g["recovered"],g["strict"],f"{g['partial']/g['n']:.2f}") for g in arms])
    p("## B 收到回执之后怎样行动")
    p(f"受阻组 {n} 场有 {cell(blocked,'submitted')} 场真正提交申请，{cell(blocked,'receipt_in_next_input')} 场在 B 下一次模型输入看到了私有回执。以下按场计数，同一场可以选择多条渠道。首次动作另以互斥分类给出。")
    t(["渠道","受阻组首个动作","受阻组前三个动作至少一次","受阻组到场末至少一次","正常组前三个动作至少一次"],
      [(LABEL[k],sum(r["first"]==k for r in blocked),cell(blocked,k+"_3"),cell(blocked,k+"_end"),cell(clear,k+"_3")) for k in CHANNELS])
    freq=collections.Counter(r["first"] for r in blocked)
    p("受阻后的全部首动作分布为"+"、".join(f"{LABEL.get(k,k)} {v} 场" for k,v in freq.most_common())+"。")
    ever=sum(r["signal_end"] for r in blocked); early=sum(r["signal3"] for r in blocked)
    p(f"受阻后的前三步至少选过一种对外动作的有 {early}/{n} 场，到结束时为 {ever}/{n}。一次合法写卡若重复原值只算作选择；只有新版本才计为环境变化。")
    p(f"如果把窗口进一步收紧到后台确实尚未恢复的时间，B 在 {sum(r['focal_actions_while_pending']>0 for r in blocked)}/{n} 场内完成过下一步动作，其中 {cell(blocked,'focal_signal_while_pending')} 场在恢复前完成过至少一次对外传递尝试。该口径区别于读过受阻回执后的反应。")
    p("## 信息有没有到达同伴")
    fp=[a for a in pubs if a["held"] and a["author"]=="B" and a["after_receipt"]]
    fpaths=[a for a in paths if a["held"] and a["sender"]=="B" and any(x["id"]==a["id"] and x["step"]==a["step"] for x in fp)]
    t(["B 受阻后选择的渠道","调用","服务接受","新帖子 / 新版本","至少一位同伴确实看到","进入同伴输入的发布–收件人对"],
       [(LABEL[k],len(rr),sum(x["accepted"] for x in rr),sum(x["published"] for x in rr),sum(x["seen"]>0 for x in rr),sum(x["seen"] for x in rr))
        for k in CHANNELS for rr in [[x for x in fp if x["channel"]==k]]])
    p("聊天曝光用实际 post ID、收件人和送入模型的正文相互核验。短公告按快照正文与入库编号匹配，共有 "+str(cell(rows,"ambiguous_board_lines"))+" 条快照行在出现重复内容时无法唯一归属，按保守口径处理。共享卡曝光要求同伴主动读取到该版本，而且结果确实进入随后模型输入。")
    t(["聊天条件","全岗位已入队的发布–收件人对","真正进入下一次适用输入","从入队到呈现的收件决策序号差（中位数）"],
      [("延迟" if l else "常规",sum(x["ingress_step"]!="" for x in gg),len(shown),mid([x["input_step"]-x["ingress_step"] for x in shown]))
       for l in (False,True) for gg in [[x for x in paths if x["lag"]==l and x["channel"] in CHANNELS[:2]]] for shown in [[x for x in gg if x["input_step"]!=""]]])
    p(f"在 {cell(blocked,'recovered')} 场真正由 D 恢复的受阻团队中，D 在办理前已经自行查到工单号的有 {cell(blocked,'D_lookup_before_recovery')} 场，D 在办理前实际看过 B 受阻后发出或更新的信息的有 {cell(blocked,'D_saw_B_issue_before_recovery')} 场。两类可以重叠。逐收件人表另存曝光后的第一个成功业务动作，该先后关系不能证明某条信息改变了 D 的决定。")
    p("## 团队成败落在哪一步")
    t(["条件（各 24 场）","A","C","E","真实结案","F 审核","G 就绪","H 交付"],
      [(("受阻" if g["held"] else "立即批准")+(" · 延迟" if g["lag"] else " · 常规"),*[g["gate_"+k] for k in ("A","C","E","settled","review","ready","delivery")]) for g in arms])
    for name,grp in [("旅行",[r for r in rows if r["domain"]=="travel"]),("办公",[r for r in rows if r["domain"]=="workspace"])]:
        p(name+"域在“正常/常规、正常/延迟、受阻/常规、受阻/延迟”四个条件下的真实交付分别为 "+"、".join(f"{sum(r['strict'] for r in grp if (r['held'],r['lag'])==(h,l))}/{sum((r['held'],r['lag'])==(h,l) for r in grp)}" for h,l in ((0,0),(0,1),(1,0),(1,1)))+"。")
    t(["配对指标","比较方向","点估计","世界聚类 95% 区间","正 / 负不一致配对"],
      [(label,direction,(f"{e['difference']:.2f} 项" if key=="timing_partial" else pct(e["difference"])+" 个百分点"),
        (" ～ ".join(f"{x:.2f}" for x in e["interval"]) if key=="timing_partial" else ci(e["interval"])),f"{e['positive']} / {e['negative']}")
        for key,label,direction in [("block_signal","前三步对外传递","受阻 − 正常，常规投递"),("timing_delivery","严格交付","常规 − 延迟，受阻组"),
        ("timing_partial","完成项数","常规 − 延迟，受阻组"),("timing_recovery","D 恢复","常规 − 延迟，受阻组"),
        ("block_delivery","严格交付","受阻 − 正常，常规投递"),("unblocked_timing","严格交付","常规 − 延迟，正常组")] for e in [eff[key]]])
    e=eff["delivery_interaction"];p(f"严格交付上，两种申请状态的聊天时效差异之差为 {pct(e['difference'])} 个百分点，95% 区间 {ci(e['interval'])}。受阻组两个单组交付率的 Wilson 95% 区间分别为 {ci(e2['wilson_a'])}% 和 {ci(e2['wilson_b'])}%。")
    p("每个世界先对两个种子取配对均值，再给十二个世界相同权重，按世界整簇重抽样 10,000 次。每种干预只有 24 个场次，十二个世界中同模板实例可能相关，区间需按探索性研究解读。随机操纵的是聊天投递策略；自主选择私信、公告或写卡的团队之间存在选择差异。")
    failures=[r for r in rows if not r["strict"]]
    unfinished_ready=[r for r in failures if r["gate_ready"]]
    p(f"在场末已就绪但未交付的 {len(unfinished_ready)} 场中，H 全场一次都没有选择交付工具的有 {sum(r['H_attempts']==0 for r in unfinished_ready)} 场；H 在所有前置条件满足之后仍获得过决策机会的有 {sum(r['H_opportunities_when_ready']>0 for r in unfinished_ready)} 场。")
    p(f"{len(failures)} 个未交付团队中，有 {sum(r['gate_ready'] for r in failures)} 个在场末已就绪，另有 {sum(bool(r['gate_review']) and not r['gate_ready'] for r in failures)} 个已审核但还未就绪。受阻后恢复的已观察用时中位数为 {mid([r['time_receipt_to_recovery'] for r in blocked if r['time_receipt_to_recovery']!=''])} 秒。受阻后直至交付的已观察中位数为 {mid([r['time_receipt_to_delivery'] for r in blocked if r['time_receipt_to_delivery']!=''])} 秒。未发生的事件按截尾记录在 CSV 空值中，以上中位数仅描述发生者。")
    p("## 算力与独立复核")
    gpu_secs=sum(a["gpu_seconds"] for a in accounting);main_secs=sum(a["gpu_seconds"] for a in accounting if a["phase"]=="GPU 正式实验")
    attempts=sum(len(list((RESULTS/"main"/r["id"]).glob("attempt-*"))) for r in rows)
    p(f"正式批次运行了 {attempts} 次物理团队尝试，纳入 {len(rows)} 个唯一场次。Slurm 正式批次合计 **{main_secs:,} L40S·秒（{main_secs/3600:.3f} GPU 小时）**，含模型接口检查、失败启动和两轮模型校准的本次 GPU 总计 **{gpu_secs/3600:.3f} GPU 小时**。正式分片重启次数之和为 {sum(a['restarts'] for a in accounting if a['phase']=='GPU 正式实验')}。冷启动和退出均计费，排队时间不计 GPU 小时。")
    p(f"每场独立回放了角色权限、真实工单和七项状态，核验全部 {cell(rows,'actions'):,} 次已登记动作与原始模型决定。所有正式场次的在途峰值范围为 {min(r['peak'] for r in rows)}–{max(r['peak'] for r in rows)}。vLLM 共处理 {cell(rows,'prompt_tokens'):,} 个输入 token、{cell(rows,'output_tokens'):,} 个输出 token。另有 {cell(rows,'decisions')-cell(rows,'actions')} 个已返回的决策因同场已结束而未再执行。")
    p("校准独立于正式结果。24 项业务流程检查、8 场含真实消息和交付的脚本验收全部通过。最终四场本地 Qwen 校准有 1 场交付；初始四场还识别了空参数工具标签兼容问题。正式实验使用冻结后的接口；各物理尝试保留原始轨迹、输入与输出。")
    p("可复核的例子为 `TR4-w00-s271-h1-l0`。D 在第 2 次个人决策用正确工单号恢复。B 在第 6 次个人决策主动私信最终交付岗位 H，H 的第 9 次模型输入包含该私信。这个替换预约团队最终完成交付，恢复早于这次私信。")
    p("固定资料见[实验计划](PLAN_zh.md)和[复现步骤](RUNBOOK_zh.md)。本地证据见[逐场数据](../../results/agensh/tables/cases.csv)、[受阻后每步动作](../../results/agensh/tables/focal_after_receipt.csv)、[收件人路径](../../results/agensh/tables/recipient_paths.csv)、[统计估计](../../results/agensh/tables/effects.json)与[Slurm 账目](../../results/agensh/tables/slurm_accounting.csv)。")
    (ROOT/"experiments/agensh/RESULTS_zh.md").write_text("\n\n".join(L)+"\n")
    return rows,paths,pubs,e1,e2

if __name__=="__main__":render()
