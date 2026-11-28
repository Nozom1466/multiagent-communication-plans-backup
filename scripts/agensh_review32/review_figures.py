"""Standalone vector figures and the exact plotted numbers for the 32-seat study."""
from collections import Counter, defaultdict
import csv
import json

from review_typeset import ARMS, PREAMBLE, ROUTES, channel_cells, channel_heatmap, forest, require

ROUTE_ORDER = ("dm","channel","board","card")
LABELS = {"cooperative":"合作组","review_first":"核验组"}
FIGURE_STEMS = ("review32_fig1_outcomes","review32_fig2_first_choices","review32_fig3_peer_reach")
FIGURE_HEIGHTS = (15.5,10.2,11.5)
REACH_CAPTION = "每组 360 队，每队 32 席。每队每渠道对已在输入中看到同伴发布的读者去重，无确认读者记 0。私信和群消息异步投递。公告可随输入快照自动呈现，也可主动读取。共享卡须主动查卡并看到查询回执。公告和卡片均需唯一归源。柱高同时反映发送选择和渠道的呈现机制。"


def reach_summary(records, teams):
    """Retain zero-publication teams in the denominator for every observed arm."""
    expected={(t["arm"],t["case"]) for t in teams}
    seen=set()
    counts=defaultdict(Counter)
    for r in records:
        a,case,route=r["arm"],r["case"],r["route"]
        key=(a,case,route)
        require((a,case) in expected and route in ROUTE_ORDER and key not in seen,"Unexpected team or duplicate reach cell")
        seen.add(key)
        ids=json.loads(r["recipient_ids"])
        total=int(r["confirmed_unique_peer_recipients"])
        pairs=int(r["confirmed_publication_recipient_pairs"])
        publications=int(r["publications"])
        require(int(r["team_seats"])==32 and len(ids)==len(set(ids))==total and set(ids)<={f"W{i:02}" for i in range(1,33)}
                and 0<=total<=32 and total<=pairs<=31*publications and (route!="dm" or pairs<=publications),
                "Reported distinct recipients do not match their IDs or publication count")
        bucket=counts[a,route]
        bucket.update(teams=1,peer_recipient_seat_episodes=total)
    require(seen=={(a,c,k) for a,c in expected for k in ROUTE_ORDER},"Missing team-specific reach denominator")
    return [dict(arm=a,route=route,route_zh=ROUTES[route],teams=b["teams"],
                 peer_recipient_seat_episodes=b["peer_recipient_seat_episodes"],
                 mean_confirmed_unique_peer_recipients=b["peer_recipient_seat_episodes"]/b["teams"])
            for route in ROUTE_ORDER for a in ARMS if (a,route) in counts for b in [counts[a,route]]]


def reach_plot(records):
    index={(r["arm"],r["route"]):r for r in records}
    arms=[a for a in ARMS if any(key[0]==a for key in index)]
    require(bool(arms),"No observed teams for the reach plot")
    colors={"cooperative":"azure","review_first":"copper"}
    plot=[r"\begin{center}\begin{tikzpicture}[x=.34cm,y=.78cm,font=\small]"]
    for tick in (0,8,16,24,32):
        plot.append(fr"\draw[grid] ({tick},-.35)--({tick},4.8);\node[below] at ({tick},-.4) {{{tick}}};")
    for j,k in enumerate(ROUTE_ORDER):
        y=4.08-j*1.26
        plot.append(fr"\node[anchor=east] at (-.8,{y:.2f}) {{{ROUTES[k]}}};")
        for i,a in enumerate(arms):
            row=index[a,k]
            value=row["mean_confirmed_unique_peer_recipients"]
            offset=(.19,-.19)[i] if len(arms)==2 else 0
            yy=y+offset
            color=colors[a]
            plot.append(fr"\fill[{color}] (0,{yy-.11:.2f}) rectangle ({value:.5f},{yy+.11:.2f});")
            if value>27.5:
                plot.append(fr"\node[anchor=east,fill=white,inner sep=1pt] at ({value-.15:.5f},{yy:.2f}) {{{value:.2f}}};")
            else:
                plot.append(fr"\node[anchor=west,inner sep=1.6pt] at ({value:.5f},{yy:.2f}) {{{value:.2f}}};")
    plot.append(r"\node at (16,-1.30) {每队实际读到同伴发布的平均席数};")
    plot.append(r"\end{tikzpicture}\end{center}")
    legend="\\qquad ".join(r"{\color{"+colors[a]+r"}\rule{9pt}{5pt}} "+LABELS[a] for a in arms)
    return r"\begin{center}"+legend+r"\end{center}"+"\n"+"\n".join(plot)


def single_figure(stage,stem,title,chart,caption,records,tests,compile_pdf,height):
    """Generate one independently usable vector PDF, LaTeX source and CSV."""
    require(bool(records),"Figure requires observed data")
    pre=PREAMBLE.replace("margin=23mm,top=20mm,bottom=20mm",f"paperwidth=19cm,paperheight={height}cm,margin=.85cm")
    figure="\n\n".join([pre,r"\pagestyle{empty}\thispagestyle{empty}",r"{\Large\bfseries\color{dark}"+title+r"\par}",
                          chart,r"\captext{"+caption+"}",r"\end{document}"])
    tex=stage/(stem+".tex");tex.write_text(figure,encoding="utf-8")
    csv_path=stage/(stem+".csv")
    with csv_path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=tuple(records[0]));writer.writeheader();writer.writerows(records)
    pdf=compile_pdf(stage,stem,[tuple(tests)])
    return tex,pdf,csv_path


def build_figures(stage, effects, choices, byrole, recipients, compile_pdf):
    primary=[row for (group,metric),row in effects.items() if group!="ALL" and metric in ("recovered","strict")]
    require(len(primary)==30, "Figure 1 requires fifteen mixtures and both primary outcomes")
    require(len(recipients)==8 and all(r["teams"]==360 for r in recipients),"Figure 3 requires 360 teams on each arm")
    plotted=[]
    for row in primary:
        fields=("composition","metric","pairs","worlds","cooperative_successes","review_first_successes","cooperative_only",
                "review_first_only","both","neither","cooperative_rate","review_first_rate","paired_review_minus_cooperative",
                "world_cluster_low","world_cluster_high","bootstrap_draws")
        plotted.append({k:row[k] for k in fields})
    plotted.sort(key=lambda r:(len(r["composition"].split("+")),r["composition"],r["metric"]))
    title="图 1　核验职责对恢复和交付的影响"
    f1=single_figure(stage,FIGURE_STEMS[0],title,forest(effects),
       r"横轴为核验组减合作组的成功率差（百分点）。蓝色圆点为权威工单恢复，棕色方点为七项检查全部通过。每种组成 24 对，线段为按 12 个世界整簇重抽的 95\% 区间，未经多重比较校正。",
       plotted,("恢复和交付的影响","百分点","Qwen","Smol"),compile_pdf,FIGURE_HEIGHTS[0])
    f2=single_figure(stage,FIGURE_STEMS[1],"图 2　首次看到受阻回执后，成员选择什么？",channel_heatmap(choices,byrole),
       r"B 为申请人，同伴为每队其余 31 席。各列只含在模型输入看到本人首份受阻回执的席次，最后一行给出分母。百分比为首步选择所占比例，包括被工具拒绝的选择。每种条件各 360 队。",
       channel_cells(choices,byrole),("成员选择什么","受阻席次","写共享卡","其他"),compile_pdf,FIGURE_HEIGHTS[1])
    f3=single_figure(stage,FIGURE_STEMS[2],"图 3　四种渠道在每队实际触达多少同伴？",reach_plot(recipients),
       REACH_CAPTION,
       recipients,("每队实际触达多少同伴","平均席数","私信","共享卡"),compile_pdf,FIGURE_HEIGHTS[2])
    return (*f1,*f2,*f3)
