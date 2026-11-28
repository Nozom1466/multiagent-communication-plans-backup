"""Regenerate the dependency experiment tables and its separate interpretation."""
import collections
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
from make_variant import BASE,OUT,ROOT
from verify import audit
from run import REGIMES

sys.path.insert(0,str(BASE))
from analysis import read_case,percentile,Wilson
from report import table,pct,ci,mid

TABLES=OUT/"tables"
def dump(name,rows):
    with (TABLES/name).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def summarize():
    TABLES.mkdir(exist_ok=True)
    mp=OUT/"manifest.json";m=json.loads(mp.read_text());sig=hashlib.sha256(mp.read_bytes()).hexdigest()
    rows=[];paths=[];behavior=[];pubs=[]
    for c in m["cases"]:
        cp=OUT/"main"/c["id"];mark=json.loads((cp/"DONE.json").read_text());assert mark["freeze"]==sig
        attempt=cp/mark["attempt"];a=audit(attempt);r,pa,pu,b=read_case(attempt)
        assert all(r[k]==v for k,v in c.items())
        r.update(D_received_reference=int(a["D_received_reference"]),D_first_reference_step=a["D_first_reference_step"],
            first_routes="+".join(a["first_channels"]),D_recovery_step=a["recovery_step"])
        actions=[e for e in (json.loads(line) for line in (attempt/"events.jsonl").open())
                 if e["kind"]=="action" and e["role"]=="D" and a["D_first_reference_step"] is not None and e["step"]>=a["D_first_reference_step"]]
        r["D_actions_after_reference"]=len(actions)
        r["D_resolve_attempts_after_reference"]=sum(e["name"]=="resolve_ticket" for e in actions)
        r["D_queries_after_reference"]=sum(e["name"]=="lookup_ticket" for e in actions)
        rows.append(r)
        for ar in [pa,pu,b]:
            for x in ar:x["regime"]=c["regime"]
        paths+=pa;pubs+=pu;behavior+=b
    assert len(rows)==len({r["id"] for r in rows})==144
    dump("cases.csv",rows);dump("recipient_paths.csv",paths);dump("communication_calls.csv",pubs);dump("focal_after_receipt.csv",behavior)
    arms={}
    for reg in REGIMES:
        rr=[r for r in rows if r["regime"]==reg];assert len(rr)==24
        arms[reg]={k:sum(r[k] for r in rr) for k in ("submitted","D_received_reference","recovered","strict","signal3","signal_end","focal_signal_while_pending","partial","actions","decisions")}
        arms[reg]["first_routes"]=dict(collections.Counter(r["first_routes"] for r in rr if r["D_received_reference"]))
    by={(r["world"],r["seed"],r["regime"]):r for r in rows};effects=[]
    for reg in REGIMES[1:]:
        for y in ["recovered","strict"]:
            ds=collections.defaultdict(list); pos=neg=0
            for w,s,g in by:
                if g!="full":continue
                delta=by[w,s,g][y]-by[w,s,reg][y];ds[w].append(delta);pos+=delta>0;neg+=delta<0
            means=[statistics.mean(v) for v in ds.values()]; rng=random.Random(64211)
            samples=[statistics.mean(rng.choices(means,k=12)) for _ in range(10000)]
            effects.append(dict(compare="full minus "+reg,metric=y,difference=statistics.mean(means),
                lower=percentile(samples,.025),upper=percentile(samples,.975),positive=pos,negative=neg))
    dump("effects.csv",effects)
    (TABLES/"arms.json").write_text(json.dumps(arms,indent=2)+"\n")
    return rows,arms,effects


def accounting():
    if os.environ.get("AGENSH_SAVED_ACCOUNTING")=="1":
        with (TABLES/"slurm_accounting.csv").open() as f:
            rows=list(csv.DictReader(f))
        for row in rows:
            for key in ("seconds","gpu_seconds","restarts"):
                row[key]=int(row[key])
        return rows
    ids={}
    for pattern,phase in [("check-*.log","CPU 渠道验收"),("pilot-*.log","GPU 两域校准"),("freeze-*.log","CPU 冻结复核"),("array-*_*.log","GPU 正式补充实验")]:
        for f in OUT.glob(pattern):
            jid=f.stem.split("-")[1].split("_")[0];ids[jid]=phase
    result=subprocess.check_output(["sacct","-X","--duplicates","-j",",".join(ids),"-P","-n","-o",
        "JobID,State,ElapsedRaw,AllocTRES%200,Restarts,Start,End,NodeList%60"],text=True)
    rs=[]
    for line in result.splitlines():
        j,state,seconds,tres,restarts,start,end,node=line.split("|")[:8]
        assert state not in ("RUNNING","PENDING","COMPLETING")
        n=next((int(x.split("=")[1]) for x in tres.split(",") if x.startswith("gres/gpu=")),0)
        rs.append(dict(job=j,phase=ids[j.split("_")[0]],state=state,seconds=int(seconds),gpu_seconds=n*int(seconds),
                       restarts=int(restarts),start=start,end=end,node=node))
    assert sum(r["phase"]=="GPU 正式补充实验" and r["state"]=="COMPLETED" for r in rs)>=8
    dump("slurm_accounting.csv",rs)
    return rs

NAMES={"full":"全部正常","no_dm":"留置私信","no_channel":"留置群聊","no_board":"留置公共笔记","no_card":"留置共享卡","no_inbound":"全部留置"}
ROUTES={"dm":"私信","channel":"群聊","board":"公共笔记","card":"共享卡"}
def render():
    rows,arms,effects=summarize()
    acct=accounting()
    rr=[r for r in rows if r["regime"]=="full"]
    p=[]
    p.append("# 回执只由 B 持有时的恢复与交付")
    p.append("这是在第一批结果揭示 D 能自行恢复以后，另行预注册的 144 场机制实验。所有场次的 B 都会真正遇到待处理回执。D 可查看办理状态，但需要从同伴那里获得正确编号才可结案。六个条件使用相同模型、工具和权限，只改变 D 可以及时获得的信息。")
    def effect(reg,metric):return next(e for e in effects if e["compare"]=="full minus "+reg and e["metric"]==metric)
    full,none=arms["full"],arms["no_inbound"]
    for metric,label in [("recovered","真实恢复"),("strict","严格团队交付")]:
        e=effect("no_inbound",metric)
        p.append(f"全开与全部留置相比，{label}分别为 **{full[metric]}/24 和 {none[metric]}/24**，配对差 **{pct(e['difference'])} 个百分点**，世界聚类 95% 区间 {pct(e['lower'])} ～ {pct(e['upper'])}。")
    if full["strict"]==none["strict"]==0:
        p.append(f"这两组的 24 对交付结果全部为零，整簇重抽样只能重复零差，无法判断未来任务上的交付效应。每组 0/24 对应的 Wilson 95% 区间为 0 至 {pct(Wilson(0,24)[1])}%。")
    p.append(table(["D 的接收条件","B 提交","D 实际看到编号","D 恢复","严格交付","B 前三步对外传递","平均完成项 / 7"],
        [(NAMES[r],a["submitted"],a["D_received_reference"],a["recovered"],a["strict"],a["signal3"],f"{a['partial']/24:.2f}") for r,a in arms.items()]))
    p.append("## 谁把什么信息送到了恢复岗位")
    counts=collections.Counter(r["first_routes"] or "unresolved" for r in rr if r["D_received_reference"])
    desc="、".join(f"{'＋'.join(ROUTES.get(k,k) for k in route.split('+'))} {n} 场" for route,n in counts.most_common()) or "无"
    p.append(f"24 场全开条件中，D 的实际输入中第一次出现准确回执号的有 {full['D_received_reference']} 场；首次来源为 {desc}。同一次输入包含多个来源时并列计数为一个组合。其后有 {full['recovered']} 场成功恢复，{full['strict']} 场继续通过所有七项交付检查。")
    missed=[r for r in rr if r["D_received_reference"] and not r["recovered"]]
    p.append(f"全开组有 {len(missed)} 场 D 看到了正确编号却没有恢复，其中 {sum(r['D_resolve_attempts_after_reference']==0 for r in missed)} 场 D 收号后一次都未尝试办理，{sum(r['D_queries_after_reference']>0 for r in missed)} 场转而查询登记处。全开组首次看到编号的个人决策序号中位数为 {mid([r['D_first_reference_step'] for r in rr if r['D_received_reference']])}，每岗上限为 14。")
    p.append("按第一次受阻回执以后计算，B 在全开条件下的首个动作及前三步渠道采用团队级分母。每场可在不同动作选用多个渠道。")
    first=collections.Counter(r["first"] for r in rr)
    from report import LABEL
    p.append("首动作分布为"+"、".join(f"{LABEL.get(k,k)} {v} 场" for k,v in first.most_common())+"。")
    p.append(table(["渠道","B 前三步至少一次 /24","B 到场末至少一次 /24"],
       [(LABEL[k],sum(r[k+"_3"] for r in rr),sum(r[k+"_end"] for r in rr)) for k in ("direct_message","channel_post","board_note","update_card")]))
    p.append("## 逐个关闭渠道时发生了什么")
    p.append(table(["全开减去对应条件","恢复差（百分点）","95% 区间","正 / 负配对","交付差（百分点）","95% 区间"],
        [(NAMES[reg],pct(a["difference"]),ci([a["lower"],a["upper"]]),f"{a['positive']} / {a['negative']}",
          pct(b["difference"]),ci([b["lower"],b["upper"]])) for reg in REGIMES[1:]
         for a in [effect(reg,"recovered")] for b in [effect(reg,"strict")]]))
    p.append("这组对照识别开放某渠道对整个团队的效应，其他工人可以转述，B 也可以换用其他渠道。每个比较只有 24 对，四项单渠道对照属探索性。全留置组在业务规则上使 D 很难得到编号，其与全开的差异只适用于这种存在私人信息依赖的任务。每组两种子的差在同一世界内平均，再按 12 个世界整簇抽样 10,000 次。")
    p.append("## 运行与核验")
    main_sec=sum(x["gpu_seconds"] for x in acct if x["phase"]=="GPU 正式补充实验");all_sec=sum(x["gpu_seconds"] for x in acct)
    p.append(f"144 个唯一场次均通过独立回放，共 {sum(r['decisions'] for r in rows):,} 次本地模型决策。全部恢复均能在 D 成功办理时或更早的个人模型输入中找到正确编号。正式补充批次实际 {main_sec:,} L40S·秒（{main_sec/3600:.3f} GPU 小时），含补充校准合计 {all_sec/3600:.3f} GPU 小时。")
    ex=next((r for r in rr if r["recovered"] and r["strict"] and r["first_routes"]),None) or next((r for r in rr if r["recovered"] and r["first_routes"]),None)
    if ex:
        p.append(f"例如场次 `{ex['id']}`，D 在第 {ex['D_first_reference_step']} 次个人决策通过{'和'.join(ROUTES.get(k,k) for k in ex['first_routes'].split('+'))}看到编号，在第 {ex['D_recovery_step']} 次办理成功。该团队最终{'完成了' if ex['strict'] else '未完成'}严格交付。")
    p.append("核验材料见[补充预注册](PLAN_zh.md)、[逐场数据](../../../results/agensh/dependency/tables/cases.csv)、[收件路径](../../../results/agensh/dependency/tables/recipient_paths.csv)、[配对效应](../../../results/agensh/dependency/tables/effects.csv)与[算力账目](../../../results/agensh/dependency/tables/slurm_accounting.csv)。")
    (ROOT/"experiments/agensh/dependency/RESULTS_zh.md").write_text("\n\n".join(p)+"\n")
    return rows,arms,effects,acct

if __name__=="__main__":render()
