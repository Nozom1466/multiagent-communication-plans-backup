"""Single-column ACL exports of audited results; no recomputation of estimates."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/signal_replay32_20261128/analysis"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_write(path,rows):
    with path.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)


def main():
    summary=json.loads((OUT/"summary.json").read_bytes())
    verified=json.loads((OUT/"independent_statistics.json").read_bytes())
    if not verified["passed"] or verified["summary_sha256"]!=sha(OUT/"summary.json"):
        raise RuntimeError("Audited analysis provenance gate failed")
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8.2,"axes.labelsize":8.2,"axes.titlesize":9,
                         "xtick.labelsize":8,"ytick.labelsize":8,"pdf.fonttype":42,"ps.fonttype":42,
                         "axes.spines.top":False,"axes.spines.right":False,"axes.linewidth":.7,
                         "xtick.major.width":.7,"ytick.major.width":.7})
    conditions=("none","one_wrong","three_wrong","wrong_majority","correct_majority","all_correct")
    labels=("No claims","1 wrong","3 wrong","3 wrong + 1 correct","1 wrong + 3 correct","4 correct")
    colors=("#727984","#B95A73","#A83A58","#7E233E","#278594","#377A4F")
    condition_rows=[]
    fig,axis=plt.subplots(figsize=(3.1,2.45))
    fig.subplots_adjust(left=.405,right=.965,bottom=.22,top=.87)
    for index,(condition,color) in enumerate(zip(conditions,colors)):
        data=summary["primary"]["condition_estimates"][condition]
        point=data["estimate"]*100;low,high=[x*100 for x in data["ci95"]]
        axis.errorbar(point,index,xerr=[[point-low],[high-point]],fmt="o",color=color,markersize=4.2,
                      capsize=2,elinewidth=.9,markeredgewidth=.7)
        axis.text(high+2,index,f"{point:.1f}",fontsize=8,va="center",color="#363636")
        condition_rows.append(dict(condition=condition,label=labels[index],weighted_rate_percent=point,
                                   ci95_low_percent=low,ci95_high_percent=high,denominator="all next decisions",
                                   weighting=summary["weighting"],interval_role="descriptive condition rate; confirmatory contrast in summary"))
    axis.set_yticks(range(6),labels)
    axis.invert_yaxis();axis.set_ylim(5.55,-.55)
    axis.set_xlim(0,83);axis.set_xticks((0,20,40,60,80))
    axis.set_xlabel("Next decisions (%)",labelpad=4)
    axis.grid(axis="x",color="#E7E7E7",linewidth=.6);axis.set_axisbelow(True)
    fig.text(.02,.965,"Wrong-valued next actions",ha="left",va="top",fontsize=9,fontweight="bold")
    for extension in ("pdf","png"):
        fig.savefig(OUT/("signal_content_response_acl."+extension),dpi=300)
    plt.close(fig)
    csv_write(OUT/"signal_content_response_acl.csv",condition_rows)

    groups=(("model",("qwen","phi","granite","smol"),("Qwen","Phi","Granite","SmolLM"),"Receiver model"),
            ("K",(1,2,3,4),("K = 1","K = 2","K = 3","K = 4"),"Source-network composition"),
            ("role",("reviewer","clerk","liaison"),("Reviewer","Clerk","Liaison"),"Agent role"))
    fig,axes=plt.subplots(3,1,figsize=(3.1,5.15),gridspec_kw={"height_ratios":[4,4,3]})
    fig.subplots_adjust(left=.28,right=.96,bottom=.085,top=.95,hspace=.6)
    subgroup_rows=[]
    for axis,(dimension,values,names,title) in zip(axes,groups):
        for index,value in enumerate(values):
            record=next(row for row in summary["descriptive_breakdowns"] if row["dimension"]==dimension and str(row["value"])==str(value) and row["metric"]=="wrong_value_action")
            point=record["estimate"]*100;low,high=[x*100 for x in record["ci95"]]
            axis.errorbar(point,index,xerr=[[point-low],[high-point]],fmt="o",markersize=4.2,color="#278594",
                          ecolor="#56636D",capsize=2,elinewidth=.9,markeredgewidth=.7)
            subgroup_rows.append(dict(dimension=dimension,value=value,label=names[index],effect_pp=point,
                                      ci95_low_pp=low,ci95_high_pp=high,analysis_role="descriptive",
                                      contrast="wrong_majority_minus_correct_majority",worlds=record["worlds"],snapshots=record["snapshot_count"]))
        axis.set_yticks(range(len(values)),names);axis.set_ylim(len(values)-.5,-.5)
        axis.set_xlim(-3,73);axis.set_xticks((0,20,40,60))
        axis.axvline(0,color="#808080",linewidth=.7,linestyle=(0,(3,2)))
        axis.grid(axis="x",color="#E7E7E7",linewidth=.6)
        axis.set_title(title,loc="left",pad=8,fontweight="bold",fontsize=9)
    axes[-1].set_xlabel("Wrong-majority effect (pp)",labelpad=5)
    for extension in ("pdf","png"):
        fig.savefig(OUT/("signal_content_subgroups_acl."+extension),dpi=300)
    plt.close(fig)
    csv_write(OUT/"signal_content_subgroups_acl.csv",subgroup_rows)
    files=[OUT/(stem+"."+extension) for stem in ("signal_content_response_acl","signal_content_subgroups_acl") for extension in ("pdf","png","csv")]
    report=dict(source_summary_sha256=sha(OUT/"summary.json"),independent_statistics_sha256=sha(OUT/"independent_statistics.json"),
                exporter_sha256=sha(Path(__file__)),figure_width_inches=3.1,fonts_points=dict(ticks=8,labels=8.2,titles=9),
                analysis_changed=False,files={path.name:sha(path) for path in files})
    (OUT/"acl_figure_manifest.json").write_text(json.dumps(report,sort_keys=True)+"\n")
    print(json.dumps(report))


if __name__=="__main__":main()
