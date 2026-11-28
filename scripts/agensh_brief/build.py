"""Generate the local slide deck, standalone figures, supporting workbook and talking points."""
import argparse
from pathlib import Path
import tempfile

import xlsxwriter

from data import ACTIONS, CHANNELS, ENVIRONMENT, FULL, NETWORK, OUTCOMES, ROOT, SIZES, get_data
from figures import ablations, cover, delivery, environment, personal, private_messages, render_matplotlib, render_pptx

DEST = ROOT / "experiments/agensh/advisor_brief"


def workbook(d,out):
    book=xlsxwriter.Workbook(out/"图表数据.xlsx", {"strings_to_formulas":False, "strings_to_urls":False})
    normal=book.add_format({"font_name":"Microsoft YaHei","font_size":10,"valign":"vcenter"})
    wrapped=book.add_format({"font_name":"Microsoft YaHei","font_size":10,"valign":"vcenter","text_wrap":True})
    title=book.add_format({"font_name":"Microsoft YaHei","font_color":"#FFFFFF","bg_color":"#20475B","bold":True,"valign":"vcenter"})
    formats={"pct":book.add_format({"num_format":"0.0%","font_name":"Microsoft YaHei"}),
             "diff":book.add_format({"num_format":"+0.0;-0.0;0.0","font_name":"Microsoft YaHei"}),
             "rate":book.add_format({"num_format":"0.00","font_name":"Microsoft YaHei"})}
    def sheet(name,cols,widths,rows,styled=None,wrap=False):
        sh=book.add_worksheet(name)
        sh.freeze_panes(1,1)
        sh.hide_gridlines(2)
        sh.write_row(0,0,cols,title);sh.set_row(0,32)
        for c,width in enumerate(widths):
            sh.set_column(c,c,width)
        for row_number,row in enumerate(rows,1):
            assert len(row)==len(cols)==len(widths)
            for i,v in enumerate(row):
                if v is not None:
                    fmt=formats[(styled or {})[i]] if i in (styled or {}) else (wrapped if wrap else normal)
                    sh.write(row_number,i,v,fmt)
            sh.set_row(row_number,42 if wrap else 21)
        sh.autofilter(0,0,len(rows),len(cols)-1)
    sheet("阅读说明",["项目","口径"],[31,105],[
        ("全套实验","Microsoft Agensh 上的旅行与会议任务包。本地 Qwen3-4B-Instruct-2507，480 场、12 个任务情境、两种规模、10 种条件、9,600 条个人轨迹。"),
        ("图 1、3、4、5","私有回执、渠道全开。12 个情境各用种子 617 和 1223，每组 24 场，合计 48 场。在每对任务中，两种规模保留相同经办人和两位恢复员。"),
        ("图 2","同一规模下，全开与五种恢复员入站屏蔽条件逐一配对。含全开共 6 种条件、288 场。每个条件、每种规模 24 场。"),
        ("抽样单位","对同一情境、同一种子先求差。在 12 个情境间整簇重抽样 10,000 次，各自保留两个种子。随机种子 60629。排序后取第 250 和 9750 个估计。图 2 为单项 95% 区间，未作多重比较校正。"),
        ("图 1 的分母","每人只计一次。经办人首次看见本人受阻回执，或恢复员首次看见正确编号，且该次模型输入提交时后台仍待办理。完整岗位名册含 48 位经办人和 96 位恢复员。"),
        ("见号","至少一位恢复员的实际模型输入含本场完整、正确的编号。团队指标可包括办结后才见号的个人，图 1 限定当时尚待办理。"),
        ("三步内私信往返","收件人看到指定私信的当步到个人随后两步内，发私信给原发送者。将回信配给最近尚未配对的原信。双方均见再要求回信进入原发送者模型输入。匹配仅据时序和对象。"),
        ("环境可见","公告分母为全部成功发布，分子为可唯一归到一条原帖且至少一位同伴看见。共享卡分母为实际生成的新版本，分子为经他人主动查阅并进入其后续输入的版本。"),
        ("最终交付","三个正确选项、后台结算、审核、就绪以及最终交付全部满足。额外人手部署在选项、审核就绪和交付岗。"),
        ("图 5 不一致配对","仅 32 人达到 / 仅 8 人达到计为配对方向。世界聚类区间保留组内相关性。图 3 的差值单位为每场次数，图 2 与图 5 的差值单位为百分点。"),
        ("原始证据","逐场数据表的路径从仓库根目录起算。每场均使用 DONE.json 指向的成功归档尝试，包括团队任务失败的场次。核对了 288 场选中事件、结局和任务文件的 SHA-256。"),
        ("复算","在仓库根目录运行 python scripts/agensh_brief/build.py --font /path/to/NotoSansSC.ttf。生成过程核对已发布的逐场表、渠道比较和规模配对区间。")],wrap=True)
    roles={"B":"经办人","R":"恢复员"}
    actions=[]
    for role in ACTIONS:
        for ix,(label,tools) in enumerate(ACTIONS[role]):
            for size in SIZES:
                _,n,total=d["profile"][role,size][ix]
                actions.append([roles[role],size,label,n,total,n/total," + ".join(tools)])
    sheet("图1 首次选择",["岗位","团队规模","图中动作","人数","有效分母","占比","原始工具名"],[16,12,23,12,13,12,46],actions,{5:"pct"})
    exposure=[]
    for job in roles:
        for s in SIZES:
            ps=[p for p in d["people"] if p["job"]==job and p["size"]==s]
            exposure.append([roles[job],s,len(ps),sum(p["included"] for p in ps),
                             sum(p["phase"]=="settled" for p in ps),sum(p["step"] is None for p in ps),
                             d["later"][s] if job=="B" else None])
    sheet("图1 分母",["岗位","团队规模","总人数","首次见到时仍待办理","首次见到时已办结","始终未见目标输入",
                    "后续曾私信恢复员正确编号的经办人"],[16,14,15,24,24,24,44],exposure)
    withhold=[]
    for arm,label in CHANNELS.items():
        for s in SIZES:
            r=d["interventions"][arm,s];n=r["n"]
            withhold.append([label,s,n,r["left"],r["right"],r["left"]/n,r["right"]/n,
                             100*r["diff"],100*r["low"],100*r["high"],r["gain"],r["loss"],arm])
    sheet("图2 渠道干预",["屏蔽的入站渠道","规模","配对数","全开见号场数","屏蔽后见号场数","全开见号率","屏蔽后见号率",
          "差值（百分点）","95% 下限（百分点）","95% 上限（百分点）","仅屏蔽条件见号","仅全开条件见号","条件代码"],
          [22,10,10,18,20,17,17,21,24,24,21,21,26],withhold,{5:"pct",6:"pct",7:"diff",8:"diff",9:"diff"})
    dm=[]
    for metric,label in NETWORK.items():
        r=d["effects"][metric];n=r["n"]
        dm.append([label,n,r["left"],r["right"],r["left"]/n,r["right"]/n,r["diff"],r["low"],r["high"]])
    sheet("图3 私信往返",["统计条件","每组场数","8人 总次数","32人 总次数","8人 次/场","32人 次/场","配对差 次/场","95% 下限 次/场","95% 上限 次/场"],
          [33,14,16,17,16,16,19,20,20],dm,{i:"rate" for i in range(4,9)})
    media=[]
    for k,(label,_,_) in ENVIRONMENT.items():
        for s in SIZES:
            num,den=d["env"][k,s]
            media.append([label,s,num,den,num/den,"成功发布的公告" if k=="board" else "实际生成的卡片版本"])
    sheet("图4 环境可见",["共享载体","团队规模","同伴可见数","发布数或新版本数","可见比例","分母单位"],
          [17,14,18,24,18,27],media,{4:"pct"})
    outcomes=[]
    for metric,label in OUTCOMES.items():
        r=d["effects"][metric];n=r["n"]
        outcomes.append([label,n,r["left"],r["right"],r["left"]/n,r["right"]/n,100*r["diff"],100*r["low"],100*r["high"],r["gain"],r["loss"]])
    sheet("图5 团队交付",["里程碑","每组场数","8人 达到场数","32人 达到场数","8人 比例","32人 比例","配对差（百分点）",
          "95% 下限（百分点）","95% 上限（百分点）","仅32人达到","仅8人达到"],
          [32,13,18,18,15,15,23,24,24,18,17],outcomes,{4:"pct",5:"pct",6:"diff",7:"diff",8:"diff"})
    actor_rows=[[p["case_key"],p["size"],p["who"],roles[p["job"]],p["step"],p["seq"],p["phase"],
                 p["action"],int(p["included"]),p["later_dm_step"],p["later_dm_to"]] for p in d["people"]]
    sheet("逐人 首次输入",["场次","团队规模","人员","岗位","个人步数","输入事件序号","此时后台状态","当步执行的工具","纳入图1（1=是）",
                         "经办人后续首次向恢复员私信正确编号的步数","该私信的收件人"],
          [55,13,13,14,16,19,20,28,22,49,21],actor_rows)
    case_keys=["case_key","world","seed","arm","size","resolver_seen_ticket","restored","ever_ready","strict",
               "deliverer","extra_final_deliverer",*NETWORK,"board_writes","board_reached","card_changed","card_reached","trace_sha","raw_path"]
    case_cols=["场次","情境","种子","条件","团队规模","有恢复员见号","后台办结","曾登记就绪","通过检查并交付","实际交付员","新增交付员提交",
               "发出私信","收件人看见","三步内回发","双方均见","成功公告数","唯一追溯同伴可见的公告","卡片新版本","同伴看见的卡片版本","原始事件 SHA-256","原始事件相对路径"]
    sheet("逐场 288场",case_cols,[57,15,11,25,13,17,16,16,20,17,21,15,15,16,15,16,30,17,25,74,108],
          [[c[k] for k in case_keys] for c in d["cases"]])
    book.close()


def talk(pages,d,out):
    sample=d["effects"]["strict"]
    text=["# 任务受阻后，智能体怎样协作？","",
          "导师汇报用讲图提纲。演示文稿含逐页演讲备注，工作簿含五张图的数值、144 位关键岗位人员的首次输入和 288 场渠道实验的逐场记录。","",
          "[演示文稿](导师汇报.pptx) · [投影版 PDF](导师汇报.pdf) · [图表数据](图表数据.xlsx)","",
          "## 用一分钟讲清楚实验","",pages[0].notes,"",
          f"开场可以直接报最终结果。两组都常把正确编号传到恢复员手里，最终交付的场数却从 {sample['left']}/24 变成 {sample['right']}/24。下面五张图沿着经办人、传递渠道、同伴、共享环境和最终交付解释这个差距出现在哪里。",""]
    for i,p in enumerate(pages[1:],1):
        text.extend([f"## 图 {i}　{p.title}","",f"[打开高清图]({p.slug}.png)","",p.notes,""])
    text.extend(["## 导师追问时可展开的证据","",
                 "若要看一场具体任务，已有时间线逐人标出实际秒数和工具调用。示例中两个团队都办结了申请，32 人组还完成了就绪和交付。全组比较使用全部 24 对。 [逐人时间线](../trajectory/paired_timeline.png)","",
                 "区间以 12 个任务情境为单位整簇重抽样，每个情境保留两个种子。只屏蔽一条渠道的差异有干预对照。单个智能体选择何种工具属于观察性记录。全部结果限定于这一个模型、两类模拟任务和这套扩编配置。 [轨迹研究报告](../trajectory/REPORT_zh.md) · [正式实验报告](../scale32/RESULTS_zh.md)",""])
    (out/"讲图提纲.md").write_text("\n".join(text),encoding="utf-8")


def build(out,font):
    d=get_data()
    pages=[f(d) for f in (cover,personal,ablations,private_messages,environment,delivery)]
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        render_matplotlib(pages,out,tmp,font)
        render_pptx(pages,out)
    workbook(d,out)
    talk(pages,d,out)
    print(f"{len(pages)} slides, {len(pages)-1} figures, {len(d['cases'])} episodes, {len(d['people'])} decision contexts: {out}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DEST)
    parser.add_argument("--font",type=Path,help="CJK TrueType font, preferably Noto Sans SC")
    args=parser.parse_args()
    build(args.out,args.font)
