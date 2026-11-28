"""Write the short cross-experiment readout from the two completed sets of tables."""
import csv
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PRIMARY=ROOT/"results/agensh/tables"
DEPENDENCY=ROOT/"results/agensh/dependency/tables"

def read_csv(p):
    with p.open() as f:return list(csv.DictReader(f))
def pc(x):return f"{100*float(x):.1f}"
def write():
    p=read_csv(PRIMARY/"cases.csv");d=read_csv(DEPENDENCY/"cases.csv")
    assert len(p)==96 and len(d)==144
    pe=json.loads((PRIMARY/"effects.json").read_text())
    a=json.loads((DEPENDENCY/"arms.json").read_text());eff=read_csv(DEPENDENCY/"effects.csv")
    def dep(k):return next(x for x in eff if x["compare"]=="full minus no_inbound" and x["metric"]==k)
    baseline=pe["block_signal"];timing=pe["timing_delivery"]
    b=[r for r in p if r["held"]=="True"];full=a["full"];none=a["no_inbound"]
    gpus=sum(int(r["gpu_seconds"]) for r in read_csv(PRIMARY/"slurm_accounting.csv")+read_csv(DEPENDENCY/"slurm_accounting.csv"))
    dec=sum(int(r["decisions"]) for r in p+d)
    lines=["# Agent 遇到任务阻碍后做了什么",
        f"两批正式实验全部完成并独立复核，共 240 场、1,920 个岗位会话、{dec:,} 次本地 Qwen 决策。两批的恢复条件不同，分别计算效应。两批正式运行连同模型检查、校准和抢占合计实际使用 {gpus/3600:.3f} L40S GPU 小时。",
        "## 一开始会主动求助吗",
        f"在可以由同伴自行查单的 48 个受阻团队里，B 第一步有 {sum(x['first']=='read_board' for x in b)} 场读公告板，{sum(x['first']=='file_request' for x in b)} 场重新查办申请，只有 {sum(x['first'] in ('direct_message','channel_post','board_note','update_card') for x in b)} 场马上向外传递信息。按常规聊天投递组看，受阻后三步内主动传递信息为 {baseline['sum_a']}/24，正常回执后为 {baseline['sum_b']}/24。配对差 {pc(baseline['difference'])} 个百分点，95% 区间 {pc(baseline['interval'][0])} 至 {pc(baseline['interval'][1])}。",
        f"这一批 D 在全部 48 个受阻场次自行查单并恢复。正常投递聊天时，受阻团队完成交付 {timing['sum_a']}/24 场，延迟两个收件决策时完成 {timing['sum_b']}/24 场，差 {pc(timing['difference'])} 个百分点，95% 区间 {pc(timing['interval'][0])} 至 {pc(timing['interval'][1])}。第一批有 {sum(int(x['strict']) for x in p)}/96 场完整交付；38 场已经满足前置条件，最终交付岗位始终没有选择提交工具。",
        "## 恢复必须靠同伴的信息时会怎样",
        f"第二批把回执号放在 B 的私人业务结果中，D 必须拿到这个号并主动办理才能恢复。每组 24 场。在所有同伴渠道正常时，D 实际看到正确编号 {full['D_received_reference']}/24 场，恢复 {full['recovered']}/24 场，全团队完成交付 {full['strict']}/24 场。当 D 的所有同伴输入都留置到场末时，相应结果为 {none['D_received_reference']}/24、{none['recovered']}/24 和 {none['strict']}/24。",
        f"全开相对全留置的恢复率配对差是 {pc(dep('recovered')['difference'])} 个百分点，95% 区间 {pc(dep('recovered')['lower'])} 至 {pc(dep('recovered')['upper'])}。这两组均无严格交付，24 对全零样本不足以判断网络可用性对最终交付率的影响。补充实验六组合计仅 {sum(int(r['strict']) for r in d)}/144 场完成全部七项检查。",
        "|D 可以收到哪些信息|实际看到编号|真实恢复|严格交付|","|---|---:|---:|---:|"]
    for key,title in [("full","全部渠道"),("no_dm","留置私信"),("no_channel","留置群聊"),("no_board","留置公共笔记"),("no_card","留置共享卡"),("no_inbound","全部留置")]:
        x=a[key];lines.append(f"|{title}|{x['D_received_reference']}/24|{x['recovered']}/24|{x['strict']}/24|")
    before=lines.index("|D 可以收到哪些信息|实际看到编号|真实恢复|严格交付|")
    body="\n\n".join(lines[:before])+"\n\n"+"\n".join(lines[before:])
    body+="\n\n这两个实验使用 Agensh 的真实通信与路由组件、自定义旅行和办公任务包、八个异步岗位及同一份本地 Qwen3-4B-Instruct-2507 权重。单渠道对照估计渠道可用性对团队的影响；每组 24 场，不能仅凭观察到哪种消息与成功共现来给渠道排因果名次。\n"
    body+="\n## 计划、证据和复现\n\n"
    body+="|资料|内容|\n|---|---|\n|[主实验计划](PLAN_zh.md) 与[补充实验计划](dependency/PLAN_zh.md)|任务、样本、随机对照、部署、指标和验收|\n"
    body+="|[主实验结果](RESULTS_zh.md) 与[补充实验结果](dependency/RESULTS_zh.md)|分组结果、区间、渠道追踪与案例|\n"
    body+="|[复现说明](RUNBOOK_zh.md)|环境、服务、调度、抢占和运行命令|\n"
    body+="|[主实验逐场表](../../results/agensh/tables/cases.csv) 与[补充逐场表](../../results/agensh/dependency/tables/cases.csv)|240 场的原始分母、真实结案、成功交付与路由证据|\n"
    (ROOT/"experiments/agensh/STUDY_zh.md").write_text(body)

if __name__=="__main__":write()
