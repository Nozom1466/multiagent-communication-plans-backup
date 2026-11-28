"""Draw a worker-by-worker event raster for a deterministically selected matched pair."""
import argparse
import csv
from pathlib import Path
import sqlite3

from summarize import DEFAULT, ROOT

def example(db):
    return db.execute("""SELECT s.pair_key FROM cases s JOIN cases l USING(pair_key) WHERE s.arm='private_full'
      AND s.size=8 AND l.size=32 AND s.restored AND l.restored AND NOT s.strict AND l.strict ORDER BY s.pair_key LIMIT 1""").fetchone()[0]

def render(out,doc):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    font=Path("/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf")
    if font.exists():
        font_manager.fontManager.addfont(str(font))
    plt.rcParams.update({"font.family":["DejaVu Sans","Droid Sans Fallback"],"font.size":9,"axes.unicode_minus":False})
    db=sqlite3.connect(out/"trajectories.sqlite3");db.row_factory=sqlite3.Row
    pair=example(db);cases=list(db.execute("SELECT * FROM cases WHERE pair_key=? ORDER BY size",(pair,)))
    fig,axs=plt.subplots(2,1,figsize=(11.4,10.8),sharex=True,gridspec_kw={"height_ratios":[8,32]})
    fig.subplots_adjust(left=.115,right=.975,top=.855,bottom=.103,hspace=.30)
    fig.suptitle("同题团队的逐人轨迹",x=.115,ha="left",y=.969,fontsize=19,fontweight="bold")
    styles={"chat":("私信或群聊","#246caa","s"),"board":("读写公告","#6a58a3","o"),"work":("业务或共享卡写入","#087958","D"),
            "read":("读取工作记录","#6e563e","^"),"other":("等待或结束","#727a80","."),"rejected":("被拒绝","#bd502a","x"),
            "superseded":("响应时团队已交付","#a5aab1","+")}
    handles=[Line2D([],[],ls="",marker=m,color=col,label=lab,markersize=5) for lab,col,m in styles.values()]
    handles+= [Patch(facecolor="#f9e8b7",label="后台请求处于受阻状态"),Line2D([],[],ls="",marker="*",color="#084c38",label="严格交付",markersize=8)]
    fig.legend(handles=handles,loc="upper left",bbox_to_anchor=(.108,.935),ncol=5,frameon=False,columnspacing=1.2,handletextpad=.4)
    rows=[]
    for ax,c in zip(axs,cases):
        who=list(db.execute("SELECT who,job,added FROM agents WHERE c=? ORDER BY instr('BACERQH',job),added,who",(c["id"],)))
        lookup={v[0]:i for i,v in enumerate(who)}
        ds=list(db.execute("SELECT * FROM decisions WHERE c=? ORDER BY end_seq",(c["id"],)));start=min(d["input_ms"] for d in ds)
        timing={d["end_seq"]:(d["end_ms"]-start)/1000 for d in ds}
        ax.axvspan(timing[c["file_seq"]],timing[c["restore_seq"]],color="#f9e8b7",alpha=.72,zorder=0,lw=0)
        for kind,(title,color,marker) in styles.items():
            xx=[];yy=[]
            for d in ds:
                cat=d["category"]
                k=d["status"] if d["status"]!="accepted" else ("chat" if cat in ("dm","channel") else "board" if cat in ("board_read","board_write") else "work" if cat in ("transaction","card_write") else "read" if cat in ("work_read","card_read","registry_read") else "other")
                if kind!=k:continue
                x=(d["end_ms"]-start)/1000;xx.append(x);yy.append(lookup[d["who"]])
                rows.append(dict(case_key=c["case_key"],size=c["size"],role=d["who"],step=d["step"],end_seq=d["end_seq"],
                                 seconds=x,action=d["action"],choice=d["choice"],mark=k))
            ax.scatter(xx,yy,c=color,marker=marker,s=17,linewidths=.8,zorder=3)
        if c["delivery_seq"]:
            fin=next(d for d in ds if d["end_seq"]==c["delivery_seq"])
            ax.scatter([timing[c["delivery_seq"]]],[lookup[fin["who"]]],s=120,marker="*",c="#084c38",ec="white",linewidths=.6,zorder=5)
        ax.set_yticks(range(len(who)),[f"{x[1]}  {x[0]}"+(" +" if x[2] else "") for x in who],fontsize=7.5)
        ax.set_ylim(len(who)-.45,-.65);ax.grid(axis="y",color="#e1e4e7",lw=.42,zorder=1)
        ax.set_axisbelow(True);ax.spines[["left","right","top"]].set_visible(False);ax.tick_params(axis="y",length=0)
        ax.set_title(f"{c['size']} 人团队   ·   "+("完成交付" if c["strict"] else "恢复后未交付"),loc="left",fontsize=12,pad=7)
    axs[-1].set_xlabel("自本场第一份模型输入起的秒数");axs[-1].set_xlim(left=0)
    fig.text(.115,.032,"每个点对应一次模型响应的处理结果。岗位＋编号位于左侧，+ 表示新增岗位成员。两幅图共用时间刻度。",color="#454c51")
    doc.mkdir(exist_ok=True,parents=True);fig.savefig(doc/"paired_timeline.png",dpi=155,facecolor="white");plt.close(fig)
    with (out/"tables/timeline_points.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(sorted(rows,key=lambda r:(r["size"],r["end_seq"])))
    assert len(rows)==sum(db.execute("SELECT count(*) FROM decisions WHERE c=?",(c["id"],)).fetchone()[0] for c in cases)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,default=DEFAULT);p.add_argument("--doc",type=Path,default=ROOT/"experiments/agensh/trajectory")
    a=p.parse_args();render(a.out,a.doc)
