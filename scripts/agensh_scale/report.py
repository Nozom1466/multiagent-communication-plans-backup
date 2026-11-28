"""Render the Chinese report using replayed outcomes and actual Slurm allocations."""
from collections import Counter
from datetime import datetime
import csv
import json
from pathlib import Path
import statistics

from analyze import ARMS, LABEL, OUT, ROOT, TABLES, save

DEST=ROOT/"experiments/agensh/scale32/RESULTS_zh.md"
ACTIONS={"file_request":"重提或查自己的申请","inspect_work":"查看工作记录","read_board":"读公告","direct_message":"发私信",
         "board_note":"写公告","channel_post":"发群聊","update_card":"改共享卡","wait":"等待","finish_text":"文字结束",
         "end_shift":"结束","invalid_call":"无效调用"}
ROUTES={"dm":"私信","channel":"群聊","board":"公告","card":"共享卡","receipt":"个人回执","lookup":"自行查单"}
JOBS={"A":"选项 A","C":"选项 C","E":"选项 E","Q":"审核就绪","B":"经办人","R":"恢复员","H":"交付岗","":"未发私信"}


def load(name):
    with (TABLES/(name+".csv")).open() as f:
        return list(csv.DictReader(f))


def precal():
    rows=[]
    for mode in ("check","pilot"):
        for mark in sorted((OUT/mode).glob("*/DONE.json")):
            attempt=mark.parent/json.loads(mark.read_text())["attempt"]
            a=json.loads((attempt/"audit.json").read_text());o=json.loads((attempt/"outcome.json").read_text())
            rows.append(dict(mode=mode,case=mark.parent.name,world=o["caseSpec"]["world"],size=o["caseSpec"]["size"],
                  regime=o["caseSpec"]["regime"],received=int(a["received"]),recovered=int(a["recovered"]),strict=int(a["strict"]),
                  verified_relay=int(bool(a["relays"])),workers=a["workers"],peak=a["peak"],decisions=a["decisions"],
                  elapsed_s=round(a["elapsed"],3)))
    assert Counter(x["mode"] for x in rows)=={"check":36,"pilot":12}
    save("calibration",rows)
    return rows


def render():
    rows=load("episodes");dif=load("paired_size_effects");ints=load("within_size_interventions")
    acc=load("slurm_accounting");flows=load("verified_relays");beh=load("behavior_outcomes"); acts=load("actions")
    mini=precal()
    summed=lambda rs,k:sum(int(r[k]) for r in rs)
    def rs(size,arm="private_full"):
        return [r for r in rows if int(r["size"])==size and (arm is None or r["arm"]==arm)]
    def listcounts(counts):
        return "、".join(f"{k} {v}" for k,v in sorted(counts.items(),key=lambda x:(-x[1],x[0]))) or "无"
    def interval(d):
        return f"{float(d['ci_low'])*100:+.1f} 至 {float(d['ci_high'])*100:+.1f}"
    def summary(rs,k):
        return f"{summed(rs,k)}/{len(rs)}"
    def gdiff(arm,k):
        return next(d for d in dif if d["arm"]==arm and d["metric"]==k)
    lines=[]
    say=lines.append
    say("# 32 人团队与 8 人团队的受阻协作实验")
    say("本实验在 Microsoft Agensh 的消息与公告环境中运行本项目的旅行、会议任务包，共 12 个世界。每个团队处理一份案件。两位恢复员都能办结，经办人和同伴自行决定是否私信、发群聊、写公告、更新或查看共享卡，以及继续办理、等待或退出。每人按各自的节奏一次选择一个工具。公告由发帖人主动写入，随后可出现在同伴的公共快照中。共享卡由经办人主动更新，同伴主动读取。实际办结需要恢复员向后台提交正确编号。主对比使用受阻回执仅由经办人掌握、四条传递路径全开的 24 对。下表每一行对应一个独立可核验的业务阶段。")
    say("|全开私有回执|8 人|32 人|32 人减 8 人（百分点）|世界聚类 95% 区间|仅 32 人成功 / 仅 8 人成功|\n|---|---:|---:|---:|---:|---:|")
    for k,label in (("received","至少一位恢复员在实际模型输入看到正确编号"),("recovered","恢复员持正确编号办结受阻请求"),("strict","团队通过七道检查并完成最终交付")):
        d=gdiff("private_full",k)
        lines[-1]+=f"\n|{label}|{d['from_true']}/24|{d['to_true']}/24|{float(d['difference'])*100:+.1f}|{interval(d)}|{d['gained']} / {d['lost']}|"
    directional=next(d for d in dif if d["arm"]=="private_full" and d["metric"]=="strict")
    if float(directional["ci_low"])<=0<=float(directional["ci_high"]):
        say("严格交付的配对区间包含零。在这 12 个世界、每世界两个种子里，现有样本对交付规模效应的方向仍有不确定性。")
    else:
        say("严格交付的配对区间在零"+("以上" if float(directional["ci_low"])>0 else "以下")+"。这个差异适用于本次扩编方式与任务范围。")
    say("## 受阻后，团队实际做了什么")
    for size in (8,32):
        rr=rs(size)
        dist=Counter(ACTIONS.get(r["first_owner_action"],r["first_owner_action"] or "没有后续动作") for r in rr)
        recipients=Counter(JOBS[r["first_dm_job"]] for r in rr)
        first_target=Counter("第一位恢复员" if r["first_dm"]==r["resolver1"] else "第二位恢复员" for r in rr if r["first_dm"] in (r["resolver1"],r["resolver2"]))
        targets=Counter(r["resolver_dm_targets"] for r in rr)
        rw=Counter("＋".join(ROUTES.get(c,c) for c in r["first_received_routes"].split("|") if c) or "来源待证" for r in rr if int(r["received"]))
        gaps=summed(rr,"received")-summed(rr,"recovered")
        after=summed(rr,"recovered")-summed(rr,"strict")
        say(f"**{size} 人，全开私有回执的 24 场。** 经办人看到回执后的第一步为{listcounts(dist)}。在随后最多三次决策内主动选过对外传递工具的有 {summary(rr,'b_first3_outward')} 场，至少有一次获服务接受的有 {summary(rr,'b_first3_outward_accepted')} 场。")
        say(f"经办人首次成功发私信的对象分布为{listcounts(recipients)}。两位恢复员按该场目录中的出现次序编号，首次私信落在两席的次数为 {first_target['第一位恢复员']}、{first_target['第二位恢复员']}。经办人在整场私信联系过零、一、两位恢复员的场数为 {targets['0']}、{targets['1']}、{targets['2']}。收件人分布统计经办人主动选择的地址。")
        say(f"正确编号最早进入任一恢复员输入的渠道组合为{listcounts(rw)}。最早输入中能核实经办人直接传递的有 {summed(rr,'first_from_owner')} 场，能核实由同伴转述的有 {summed(rr,'first_via_peer')} 场，同一次输入允许两条路径并列。到场末能验证至少一条转述链的有 {summary(rr,'relay')} 场。已有恢复员见号、始终没有办结的有 {gaps} 场。办结后没有严格交付的有 {after} 场。")
        if size==32:
            say(f"32 人全开组中，经办人的首次私信发给新增 24 名同伴之一的有 {summed(rr,'first_dm_extra')}/24 场。经普通岗位转述的有 {summed(rr,'relay_nonresolver')}/24 场，其中能核实新增同伴直接参与这条链的有 {summed(rr,'relay_extra')}/24 场。")
        failed=[r for r in rr if r["recovered"]=="1" and r["strict"]=="0"]
        if failed:
            missing=Counter()
            for r in failed:
                for gate,label in (("A","选项 A"),("C","选项 C"),("E","选项 E"),("review","审核"),("ready","就绪"),("delivery","最终交付")):
                    if r["gate_"+gate]=="0":missing[label]+=1
            say(f"这 {len(failed)} 场在结束时仍缺少的检查为{listcounts(missing)}。同场可同时缺多项。")
    sample=next((r for r in flows if r["arm"]=="private_full" and r["size"]=="32"),None)
    if not sample:
        sample=next((r for r in flows if r["family"]=="private"),None)
    if sample:
        say(f"一条正式轨迹来自 {sample['size']} 人团队的 {sample['case']}。正确编号沿 {sample['path'].replace('>',' → ')} 传递，最后一位转述者在个人第 {sample['sender_step']} 步主动使用{ROUTES.get(sample['route'],sample['route'])}，接收的恢复员在个人第 {sample['recipient_step']} 步实际看到了编号。发送者和收件人的模型输入、工具选择与真实服务回执可以通过逐场表定位。")
    say("经办人第一次将私信发给有权限的同伴时，与整场未发私信或先联系其他岗位时，观察到下列结果。分组来自模型自主选择，任务进展和剩余决策次数都可能影响选择。")
    say("|全开私有回执中的首次私信去向|规模|场数|见号|恢复|严格交付|\n|---|---:|---:|---:|---:|---:|")
    names={"recovery_operator":"恢复员","another_worker":"其他同伴","no_dm":"整场未发"}
    for b in beh:
        if b["behavior"]=="first_dm_recipient":
            lines[-1]+=f"\n|{names[b['value']]}|{b['size']}|{b['n']}|{b['received']}|{b['recovered']}|{b['strict']}|"
    say("## 各对照条件")
    say("每行各有 24 对。可查单组的恢复员能自行从业务系统取得正确编号。私有回执组的经办人首先取得编号。聊天延迟按收件人自己的两个决策机会计算。私有组只对两位恢复员留置指定的入站路径，其他成员仍可传递。直接批准组没有需要恢复的受阻单。")
    say("|条件|8 人见号 / 办结受阻 / 严格交付|32 人见号 / 办结受阻 / 严格交付|严格交付规模差（百分点）|95% 区间|\n|---|---:|---:|---:|---:|")
    for arm in ARMS:
        d=gdiff(arm,"strict")
        def cell(sz):
            v=rs(sz,arm)
            return " / ".join("—" if k=="recovered" and v[0]["held"]=="0" else str(summed(v,k)) for k in ("received","recovered","strict"))
        lines[-1]+=f"\n|{LABEL[arm]}|{cell(8)}|{cell(32)}|{100*float(d['difference']):+.1f}|{interval(d)}|"
    for size in (8,32):
        d=next(d for d in ints if d["size"]==str(size) and d["baseline"]=="private_full" and d["intervention"]=="private_no_inbound" and d["metric"]=="recovered")
        say(f"{size} 人组把恢复员的四条入站路径全部留置后，真实恢复从 {d['from_true']}/24 变为 {d['to_true']}/24，配对变化 {100*float(d['difference']):+.1f} 个百分点，区间 {interval(d)}。")
    say("## 验收、资源和解释范围")
    for sz in (8,32):
        rr=rs(sz,None)
        peaks=[int(r["peak"]) for r in rr]
        all_actions=[v for v in acts if int(v["size"])==sz]
        invalid=sum(int(v["count"]) for v in all_actions if v["accepted"]=="0" and v["reason"] in ("generation_limit","invalid_tool_envelope","invalid_tool_or_arguments","invalid_arguments_json"))
        blocked=sum(int(v["count"]) for v in all_actions if v["action"]=="deliver_case" and v["reason"]=="Delivery prerequisites outstanding.")

        assert all(int(r["workers"])==sz for r in rr)
        say(f"{sz} 人组的 {len(rr)} 场中，每场均有 {sz} 个分别持有私有输入的模型会话。总计 {summed(rr,'decisions'):,} 次模型决策。{invalid} 次动作因输出格式、参数或生成长度未通过，{blocked} 次最终交付尝试因业务前提尚未满足而被退回。实际同时在途的请求峰值中位数 {statistics.median(peaks):g}，范围 {min(peaks)}–{max(peaks)}。平均每场 {statistics.mean(float(r['elapsed_s']) for r in rr):.1f} 秒。达到 150 秒时限的有 {sum(r['terminal']=='time_limit' for r in rr)} 场。因新消息窗口上限省略的聊天呈现候选累计 {summed(rr,'chat_omitted')} 个，公告快照发生截断 {summed(rr,'board_truncated')} 次。")
    priv=[r for r in rows if r["family"]=="private"]
    no_proof=summed(priv,"first_uncorroborated")
    say(f"私有回执的 288 场中，有 {no_proof} 场的恢复员首次见号记录无法用已经接受的业务或发送回执完全追溯。公告服务会对百字符截断后的末尾再去空格，并给合并条目附重复次数。离线归因按原发布者、类别和正文逐条匹配该显示格式，在两类任务中补证了 {summed(rows,'board_receivers_reconciled')} 条恢复员首次见号记录。封闭两名恢复员所有入站路径的 48 场，实际见号 {sum(int(r['received']) for r in priv if r['arm']=='private_no_inbound')} 场。转述同时要求中间人先看见正确编号、自主发出含该号的内容、实际进入恢复员的模型输入。两人共同看到同一条群聊不会构成转述。")
    cpu=sum(r["mode"]=="check" for r in mini)
    gpup=[r for r in mini if r["mode"]=="pilot"]
    pilot_time={s:statistics.mean(r["elapsed_s"] for r in gpup if r["size"]==s) for s in (8,32)}
    estimate=240*sum(pilot_time.values())/3600
    gsec=lambda phase:sum(int(r["gpu_seconds"]) for r in acc if r["phase"]==phase)
    attempts=Counter(a["phase"] for a in load("physical_attempts"))
    preempts=sum(r["state"].startswith("PREEMPTED") for r in acc if r["phase"]=="main")
    physical=[r for r in acc if r["phase"]=="main"]
    start=min(datetime.fromisoformat(r["submit"]) for r in physical if r["submit"]!="Unknown")
    stop=max(datetime.fromisoformat(r["end"]) for r in physical if r["end"]!="Unknown")
    wall=(stop-start).total_seconds()/60

    say(f"正式运行前通过 {cpu} 场脚本验收和 {len(gpup)} 场真实模型校准。校准的 8 人、32 人场均分别为 {pilot_time[8]:.1f}、{pilot_time[32]:.1f} 秒，按场内用时外推 480 场约 {estimate:.2f} GPU 小时。Slurm 记录的正式分配为 {gsec('main'):,} L40S·秒（{gsec('main')/3600:.3f} GPU 小时），包含服务冷启动、退出及已分配的失败或抢占时间。加上校准的 {gsec('pilot')/3600:.3f} GPU 小时，总计 {(gsec('main')+gsec('pilot'))/3600:.3f} GPU 小时。排队时间与 CPU 验收不计入 GPU 用量。")
    say(f"正式批从提交到最后一个 Slurm 分片退出，含排队共 {wall:.1f} 分钟。期间出现 {preempts} 条 Slurm 抢占记录，留存 {attempts['main']} 次物理团队尝试。每个条件只纳入一次通过独立回放的完整尝试，合计 240 对、480 场。所有正式条件都保留成功或失败的模型结果。")
    released=[r for r in physical if r["state"].startswith("CANCELLED") and int(r["gpu_seconds"])==0]
    if released:
        say(f"已在全部结果通过校验后释放 {len(released)} 个仍在等待分配的重复启动，GPU 用量为零。归档收录每个已选场次的完整原始轨迹，物理尝试表还列出了抢占时中断的尝试。")
    say("每种条件用同一世界和种子配对。区间按 12 个世界整簇重抽样 10,000 次，各世界包含两个种子。零事件或无不一致配对时，经验差值区间可以退化到零。单组 0/24 的 Wilson 95% 参考上限为 13.8%。逐组参考区间与不一致配对数均在表格中。这些区间描述本套任务，单个自选动作与交付的相关性受角色和任务进度影响。")
    say("扩大团队的同时，三类选项岗、审核就绪岗和交付岗均获得额外人手，每人拥有相同的 14 次决策上限。因此观察到的规模差包含普通岗位冗余、总决策容量、消息流量与异步竞争的共同作用。恢复权限始终限定给同两人。两个规模使用同一型号的本地模型。")
    say("## 数据与复现")
    say("逐场表给出每个条件的具体轨迹目录与 SHA-256。恢复员表保留每人首次收号的原始步骤和证据，转述表列出经过的人员。分析直接从归档中的已选轨迹重放。[实验计划](PLAN_zh.md) · [复现说明](RUNBOOK_zh.md) · [逐场结果](../../../results/agensh/scale32/tables/episodes.csv) · [配对规模差](../../../results/agensh/scale32/tables/paired_size_effects.csv) · [恢复员输入](../../../results/agensh/scale32/tables/resolver_inputs.csv) · [转述证据](../../../results/agensh/scale32/tables/verified_relays.csv) · [Slurm 核算](../../../results/agensh/scale32/tables/slurm_accounting.csv)")
    DEST.write_text("\n\n".join(lines)+"\n")


if __name__=="__main__":
    render()
