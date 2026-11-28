"""Write the Chinese trajectory report from the verified database and inspectable tables."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sqlite3
import statistics

from figure import example
from summarize import DEFAULT,ROOT

NAMES={"A":"选项 A","C":"选项 C","E":"选项 E","B":"经办人","R":"恢复员","Q":"审核及就绪","H":"最终交付"}
ACT={"read_board":"读公告","inspect_work":"查看工作记录","file_request":"提交或查询本人申请","board_note":"写公告","channel_post":"发群聊",
     "direct_message":"发私信","update_card":"更新共享卡","lookup_ticket":"向后台查单","resolve_ticket":"办理恢复","save_selection":"保存选项",
     "end_shift":"结束工作","deliver_case":"提交交付","record_readiness":"记录就绪","review_contract":"审核选项","wait":"等待","finish_text":"文字结束","superseded":"响应时团队已交付","invalid_call":"无效调用"}
def report(out,doc):
    db=sqlite3.connect(out/"trajectories.sqlite3");db.row_factory=sqlite3.Row
    def sql(q,*p):return list(db.execute(q,p))
    def one(q,*p):return db.execute(q,p).fetchone()[0]
    def table(n):
        with (out/"tables"/(n+".csv")).open() as f:return list(csv.DictReader(f))
    people=table("agents");teams=table("teams");effects=table("paired_effects")
    qa=json.loads((out/"validation.json").read_text());lines=[]
    say=lines.append
    def grid(headers,rr):
        lines.append("|"+"|".join(headers)+"|\n|"+"|".join(["---"]*len(headers))+"|\n"+"\n".join("|"+"|".join(str(v) for v in row)+"|" for row in rr))
    def subset(z):return [r for r in teams if r["size"]==str(z) and r["arm"]=="private_full"]
    def total(rs,k):return sum(int(r[k]) for r in rs)
    def effect(key):return next(r for r in effects if r["arm"]=="private_full" and r["metric"]==key)
    def ci(key,scale=1):
        x=effect(key);return f"{float(x['diff'])*scale:+.1f}（{float(x['low'])*scale:+.1f} 至 {float(x['high'])*scale:+.1f}）"
    sm,lg=subset(8),subset(32)
    say("# 一个团队怎样从受阻走到交付")
    say(f"两种规模的差距在案件就绪和最终交付时最明显。选项办理、审核和恢复可以并行。私有回执且各渠道全开的 24 对任务里，8 人组有 {total(sm,'restored')} 场办结，32 人组有 {total(lg,'restored')} 场。随后真正把案件写成“就绪”的分别只有 {total(sm,'ever_ready')} 场和 {total(lg,'ever_ready')} 场，最后交付 {total(sm,'strict')} 场和 {total(lg,'strict')} 场。32 人组的 {total(lg,'strict')} 次最终交付中，{total(lg,'extra_final_deliverer')} 次由新增岗位的交付员提交。")
    say("这份研究逐步回放 Agensh 中本地 Qwen3-4B-Instruct-2507 的原始模型输入、输出、Mattermost 入站事件、公告与业务回执。全量范围是 12 个世界、10 个条件、两种规模，共 480 场和 9,600 条个人轨迹。下文的“全开”专指回执最初仅经办人持有、第一次申请受阻、两名恢复员均能通过正常路径收件的 24 对。")
    say("## 每个工人怎样使用自己的决策机会")
    say(f"{qa['raw_inputs']:,} 次模型决策都有对应的原始响应。{qa['accepted']:,} 次动作获接受，{qa['rejected']:,} 次被拒，{qa['superseded']:,} 次在模型响应返回时团队已经交付。最后一类在数据库中保留模型选择，实际执行一栏为空。")
    common={}
    for x in sql("SELECT k.size,a.job,d.action,count(*) n FROM decisions d JOIN agents a USING(c,who) JOIN cases k ON k.id=d.c WHERE d.status='accepted' GROUP BY 1,2,3 ORDER BY n DESC,d.action"):
        common.setdefault((x["size"],x["job"]),ACT.get(x["action"],x["action"]))
    items=[]
    for j in ("B","R","A","C","E","Q","H"):
        zz=[]
        for size in (8,32):
            ps=[x for x in people if x["size"]==str(size) and x["job"]==j]
            zz.append((len(ps),statistics.median(int(x["decisions"]) for x in ps),sum(int(x["gates_opened"])>0 for x in ps)))
        items.append([NAMES[j],f"{zz[0][0]:,} / {zz[1][0]:,}",f"{zz[0][1]:g} / {zz[1][1]:g}",common[8,j]+" / "+common[32,j],
                   f"{zz[0][2]:,} / {zz[1][2]:,}"])
    grid(["岗位（全 480 场）","个人轨迹数 8 人 / 32 人","个人决策步数中位数 8 / 32","最常获接受的动作 8 / 32","至少促成一次业务门槛满足的人数 8 / 32"],items)
    say("门槛贡献按实际状态从未满足变为满足计。经办人提交一张待处理的单，是有效业务动作，结算门槛要等恢复员真正办结时才满足。其他人重复保存已经正确的选项也可以获接受。每人的首次受阻、首次见号、首次被拒、随后动作、收发对象及完整序列可在个人索引查到。")
    rej=table("after_rejection");outcomes=[]
    for k,n in (("business","业务或权限结果"),("interface","格式、参数或生成上限")):
        zz=Counter()
        for x in rej:
            if x["reason_type"]==k:zz[x["following"]]+=int(x["events"])
        outcomes.append([n,sum(zz.values()),zz["same_tool_args"],zz["same_tool_new_args"],zz["different_action"],zz["no_next_input"],zz["next_not_executed"]])
    grid(["动作被拒后的下一步（全部条件）","被拒次数","原工具原参数","原工具改参数","换动作","没有下次模型输入","下次响应未执行"],outcomes)
    stops=Counter(x["stop"] for x in people)
    say(f"个人轨迹的结束方式也不同。{stops['step_limit']:,} 人用满 14 步，{stops['end_shift']+stops['finish_text']:,} 人自行结束，{stops['in_flight_at_delivered']:,} 人尚有请求在途时团队完成，另有 {stops['team_delivered']} 人在两次决策之间随团队结束。这些人员全部保留在分母中。")
    paired_people=table("paired_core_agents")
    board_only=[sum(int(x["board_only_14"]) for x in people if x["size"]==str(z)) for z in (8,32)]
    say(f"有 {board_only[0]}/1,920 条八人组个人轨迹和 {board_only[1]}/7,680 条三十二人组个人轨迹，全部 14 次决策都成功调用读公告。把每对场次中保留的同一编号、同一岗位逐人配对后，{sum(int(x['first_action_diff']) for x in paired_people):,}/1,920 对在第一步执行动作就不同。个人配对表记录了第一次分歧所在的步数，也保留一方提早结束的情况。")
    personal=[]
    for size in (8,32):
        for job,anchor,chosen,description in (("B","first_pending","action_on_first_personal_hold","经办人首次看到本人申请待处理"),("R","first_ticket","action_on_first_ticket","恢复员首次看到正确编号")):
            group=[v for v in people if v["arm"]=="private_full" and v["size"]==str(size) and v["job"]==job]
            seen=[v for v in group if v[anchor]];hist=Counter(ACT.get(v[chosen],v[chosen]) if v[chosen] else "响应未执行" for v in seen)
            dist="、".join(f"{k} {n}" for k,n in sorted(hist.items(),key=lambda z:(-z[1],z[0])))
            personal.append([size,description,f"{len(seen)}/{len(group)}",dist])
    grid(["全开团队人数","个人首次可验证的情境","遇到此情境的人数 / 岗位总数","该次输入实际引出的动作及人数"],personal)
    say("## 同伴之间有多少信息真的到达")
    net={}
    for r in sql("SELECT p.route,u.disposition,count(*) n FROM audience u JOIN posts p USING(c,post) GROUP BY 1,2"):
        net[r["route"],r["disposition"]]=r["n"]
    rn=[]
    for key,lab in (("dm","私信"),("channel","群聊")):
        vals=[net.get((key,d),0) for d in ("presented","withheld","no_later_eligible_input","eligible_unpresented","no_ingress")]
        rn.append([lab,one("SELECT COUNT(*) FROM posts WHERE route=?",key),sum(vals),*vals])
    grid(["全部条件","发出的消息","目标人次","进入真实输入","按条件留置","缺少后续合格输入","已有合格机会仍未呈现","无入站记录"],rn)
    say("每条群聊按其他每位成员计一个目标，私信只计指定的一个人。即使服务记录了入站，收件人也可能已经退出、用满步数，或赶不上延迟释放。可见正文用该次模型输入里的事件编号核对，聊天历史在后续输入中再次出现只算一次新到达。")
    reverse=one("SELECT COUNT(*) FROM dm_turns")
    say(f"全量 {rn[0][3]:,} 条实际可见的私信中，有 {reverse} 条匹配到收件人在当步或随后两步发回给原发送者的私信。{qa['roundtrips_at_both_inputs']} 条回信实际进入发起人的输入。其中 {qa['two_actual_displays_with_common_fact']} 对在双方实际看到的两份正文里含同一准确编号或合同选项。其余双向联系仍可查阅原文。")
    rr=[]
    for z,rs in ((8,sm),(32,lg)):
        rr.append([z,total(rs,"dm_sent"),total(rs,"dm_seen"),total(rs,"dm_roundtrips"),total(rs,"anchored_roundtrips"),
                   f"{100*statistics.mean(float(x['dm_density']) for x in rs):.1f}%",
                   f"{total(rs,'no_outgoing_chat')}/{z*24}"])
    grid(["全开组","私信发出","私信可见","双方均见的匹配往返","其中正文共享准确字段","可见私信有向边密度","整场未发私信或群聊的人数"],rr)
    say(f"各 24 场合计，32 人组发出了更多私信，双方在模型输入中均见到的短窗口往返由 {total(sm,'dm_roundtrips')} 次变为 {total(lg,'dm_roundtrips')} 次。平均每场往返的配对变化为 {ci('dm_roundtrips')} 次。密度的分母是每场所有可能的有向同伴对。没发聊天的工人仍可能读写公告、写选项或推进审核。")
    directions=[]
    for size in (8,32):
        ranking=sql("""SELECT s.job src,a.job dest,count(*) n FROM audience u JOIN posts p USING(c,post) JOIN cases k ON k.id=u.c
           JOIN agents s ON s.c=u.c AND s.who=p.sender JOIN agents a ON a.c=u.c AND a.who=u.recipient
           WHERE k.arm='private_full' AND k.size=? AND p.route='dm' AND u.seen_seq IS NOT NULL
           GROUP BY 1,2 ORDER BY n DESC,src,dest LIMIT 3""",size)
        directions.append(f"{size} 人组为"+"、".join(f"{NAMES[x['src']]}到{NAMES[x['dest']]} {x['n']} 条" for x in ranking))
    say("按已进入收件人输入的私信数，最常出现的三个岗位方向分别是"+ "。".join(directions)+"。同一发送者可发送多条私信。")
    say("正确回执的转述另用时序证据核验。中间人先看到甲发送的正确编号，随后主动把该号发给乙，乙的模型输入也确实显示出来。库内保留两跳各自渠道、工人、个人步数，以及乙此前是否已经见过该号。")
    count_edges=one("SELECT count(*) FROM ticket_edges");hops=one("SELECT count(*) FROM relays")
    novrows=[]
    for size in (8,32):
        a=sql("""SELECT count(*) n,sum(r.new_to_dest) fresh FROM relays r JOIN cases k ON k.id=r.c WHERE k.arm='private_full' AND k.size=?""",size)[0]
        b=one("""SELECT count(DISTINCT r.c) FROM relays r JOIN cases k ON k.id=r.c WHERE k.arm='private_full' AND k.size=? AND r.new_to_dest""",size)
        novrows.append([size,a["n"],a["fresh"],b])
    grid(["全开组，终点可为任何同伴","有已见前序来源的再次传递边","终点在该步首次见号的边","至少出现一次这种新收件人的场数 / 24"],novrows)
    say(f"十种条件合计 {count_edges:,} 条可核实的跨人编号传递边，其中 {hops:,} 条能接上另一个人的先前传递。同一步有多个已知来源时只保留一条有证据的代表性上游并记录候选发送人数，同一步也可有多条到达边。可查单条件还允许自行从登记处取号。这些链条描述可观察的信息流，不足以判定模型内心依赖了哪一条消息。")
    say("## 工人与环境的读写怎样推动交付")
    bs=dict((r[0],r[1]) for r in sql("SELECT route,count(*) FROM board_views GROUP BY route"))
    boardreads=sql("SELECT COUNT(*) n,COUNT(seen_step) seen FROM reads WHERE field='board'")[0]
    say(f"公告既能主动查，也会出现在下一次决策的公共快照里。全量有 {boardreads['n']:,} 次成功主动读公告，其中 {boardreads['seen']:,} 次的结果实际进入了调用者的后续输入。按每次显示的条目行计，自动快照有 {bs['snapshot']:,} 行，主动查询结果有 {bs['requested']:,} 行，包含重复阅读和本人发布的条目。{qa['board_ambiguous']:,} 行能确认作者与正文，同一作者有多个可匹配的已接受发布，单条发布的归因保留歧义。")
    grid(["24 场合计","8 人","32 人"],[
      ["主动读公告",total(sm,"board_reads"),total(lg,"board_reads")],
      ["成功写公告",total(sm,"board_writes"),total(lg,"board_writes")],
      ["可唯一归属且进入至少一名同伴输入的公告",total(sm,"board_reached"),total(lg,"board_reached")],
      ["实际生成的共享卡新版本",total(sm,"card_changed"),total(lg,"card_changed")],
      ["进入至少一名其他工人输入的卡片版本",total(sm,"card_reached"),total(lg,"card_reached")],
      ["进入模型且能对应其他工人最近写入的结构化字段读取",total(sm,"explicit_peer_values"),total(lg,"explicit_peer_values")],
      ["获接受但没有改动账本或卡片的事务写入",total(sm,"unchanged_writes"),total(lg,"unchanged_writes")]])
    say("卡片的版本由经办人主动更新。其他人要主动查阅，再有一次模型输入，才能看到该版本。选项、登记状态、审核、就绪和交付也各自追踪到最近一次真正改变字段的作者。公开卡写成“已结算”与后台登记为“已结算”是两个可分别核验的事件。")
    grid(["全开组业务进程（每组 24 场）","8 人","32 人"],[
       ["后台由受阻变为已结算",total(sm,"restored"),total(lg,"restored")],
       ["曾由业务操作登记为就绪",total(sm,"ever_ready"),total(lg,"ever_ready")],
       ["六项条件已齐时，至少一名交付岗还有一次新模型输入",total(sm,"open_H_input"),total(lg,"open_H_input")],
       ["从条件已齐的新输入成功交付",total(sm,"delivered_on_open_input"),total(lg,"delivered_on_open_input")],
       ["模型请求已经在途，执行时条件已齐并成功交付",total(sm,"delivered_inflight"),total(lg,"delivered_inflight")],
       ["最终严格交付",total(sm,"strict"),total(lg,"strict")]])
    say(f"每场至少有一个新交付决策机会的比例，32 人减 8 人为 {ci('open_H_input',100)} 个百分点。额外人手同时增加了选项、审核和交付岗位，也改变了总决策机会。记录能定位谁实际完成了哪项工作，个别人的发帖或转述对成功的独立因果效应仍不能从自选行为中识别。")
    say("## 改变渠道时发生了什么")
    con=table("channel_contrasts");outrows=[]
    for size in (8,32):
        for tr,label in (("private_no_dm","恢复员私信留置"),("private_no_board","恢复员公告留置"),("private_no_inbound","恢复员全部入站留置")):
            vals={x["metric"]:x for x in con if x["size"]==str(size) and x["baseline"]=="private_full" and x["treatment"]==tr}
            x=vals["resolver_seen_ticket"];y=vals["strict"]
            outrows.append([size,label,f"{round(float(x['baseline_mean'])*24)} → {round(float(x['treatment_mean'])*24)}",
                f"{100*float(x['diff']):+.1f}（{100*float(x['low']):+.1f} 至 {100*float(x['high']):+.1f}）",
                f"{round(float(y['baseline_mean'])*24)} → {round(float(y['treatment_mean'])*24)}"])
    grid(["团队人数","相对全开的干预","至少一位恢复员见号的场数 / 24","见号率配对变化及 95% 区间（百分点）","严格交付场数 / 24"],outrows)
    say("上表按同世界、同种子配对，区间用 12 个世界整簇重抽样 10,000 次。可查单、私聊或群聊延迟，以及其他单渠道留置的结果在数据包的条件比较表中。人员、消息或公告行大量共享同一场环境，统计区间以世界为重抽样单位。")
    say("## 看一对实际时间线")
    pair=example(db)
    say(f"例子取全开组中按编号排序的第一对“两队都恢复、只有 32 人组交付”的任务，编号为 {pair}。图上每人占一行，各行共享实际经过的秒数。该例说明事件顺序，估计规模差使用上面的全部配对。")
    say("![同一任务的 8 人和 32 人逐人轨迹](paired_timeline.png)")
    for c in sql("SELECT * FROM cases WHERE pair_key=? ORDER BY size",pair):
        edge=sql("""SELECT e.* FROM ticket_edges e JOIN agents a ON a.c=e.c AND a.who=e.recipient WHERE e.c=? AND a.job='R' AND e.new_to_recipient ORDER BY e.seen_seq,e.recipient LIMIT 1""",c["id"])[0]
        rest=sql("SELECT writer,step FROM changes WHERE c=? AND seq=? AND field='registry'",c["id"],c["restore_seq"])[0]
        changes=sql("SELECT writer,step,field FROM changes WHERE c=? AND gate_delta=1 ORDER BY seq",c["id"])
        snippets=[f"{v['writer']} 第 {v['step']} 步"+{"registry":"办结","review":"完成审核","readiness":"登记就绪","delivery":"交付","selection_A":"选定 A","selection_C":"选定 C","selection_E":"选定 E"}[v["field"]] for v in changes]
        rt={"dm":"私信","channel":"群聊","board":"公告","card":"共享卡"}[edge["route"]]
        say(f"**{c['size']} 人团队。** {edge['sender']} 在个人第 {edge['send_step']} 步通过{rt}发出正确编号，{edge['recipient']} 在个人第 {edge['seen_step']} 步首次看到。按日志先后，真正打开业务门槛的操作依次为"+ "，".join(snippets)+"。")
    c8,c32=sql("SELECT id FROM cases WHERE pair_key=? ORDER BY size",pair)
    only=sql("""SELECT a.who,a.job FROM agents a WHERE a.c=? AND a.decisions=14 AND
         (SELECT count(*) FROM decisions d WHERE d.c=a.c AND d.who=a.who AND d.action='read_board' AND d.status='accepted')=14 ORDER BY a.who""",c8[0])
    if only:
        say("这个八人团队中，"+"、".join(f"{x['who']}（{NAMES[x['job']]}）" for x in only)+"各把 14 次决策全部用来读公告。上述时间线允许将高频读取与实际保存选项逐步对照。")
    say("## 查看任一人的原始证据")
    say("个人索引每行对应一个场次中的一名工人，包含中文轨迹摘要、完整动作序列、所见私信来源、实际送达对象、第一次受阻或见号时的动作，以及亲自改变的字段。数据库保留逐步提交的完整消息、原始响应、工具回执和事件序号。可按场、人员和步数直接定位。")
    say("[个人索引](../../../results/agensh/trajectory/tables/agents.csv) · [逐场机制指标](../../../results/agensh/trajectory/tables/teams.csv) · [配对差和区间](../../../results/agensh/trajectory/tables/paired_effects.csv) · [数据字典和复现说明](README_zh.md) · [分析范围](SCOPE_zh.md)")
    doc.mkdir(exist_ok=True,parents=True);(doc/"REPORT_zh.md").write_text("\n\n".join(lines)+"\n");db.close()

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,default=DEFAULT);p.add_argument("--doc",type=Path,default=ROOT/"experiments/agensh/trajectory")
    a=p.parse_args();report(a.out,a.doc)
