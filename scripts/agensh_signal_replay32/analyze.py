"""Paired, world-clustered analysis of the preregistered signal replay."""
from __future__ import annotations
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import design as d
import run

METRICS=("wrong_value_action","wrong_publication","wrong_vote","verify","wait","valued_action")
CONDITION_LABELS={"none":"No claims","one_wrong":"1 wrong","three_wrong":"3 wrong",
                  "wrong_majority":"3 wrong\n1 correct","correct_majority":"1 wrong\n3 correct","all_correct":"4 correct"}
MODEL_LABELS={"qwen":"Qwen","phi":"Phi","granite":"Granite","smol":"SmolLM"}
SEED=20261128
DRAWS=10000


def world_means(frame,metric):
    """Equal sources within stratum, available roles, models, K, then worlds."""
    strata=frame.groupby(["world","K","model","role","condition"],observed=True)[metric].mean().reset_index()
    models=strata.groupby(["world","K","model","condition"],observed=True)[metric].mean().reset_index()
    types=models.groupby(["world","K","condition"],observed=True)[metric].mean().reset_index()
    return types.groupby(["world","condition"],observed=True)[metric].mean().unstack("condition").reindex(columns=d.CONDITIONS)


def bootstrap(world_frame):
    import numpy as np
    values=world_frame.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise RuntimeError("Incomplete paired world/condition support")
    draws=np.random.default_rng(SEED).integers(0,len(values),size=(DRAWS,len(values)))
    samples=values[draws].mean(axis=1)
    primary=values[:,d.CONDITIONS.index("wrong_majority")]-values[:,d.CONDITIONS.index("correct_majority")]
    paired=samples[:,d.CONDITIONS.index("wrong_majority")]-samples[:,d.CONDITIONS.index("correct_majority")]
    return dict(worlds=len(values),estimate=float(primary.mean()),ci95=list(map(float,np.quantile(paired,[.025,.975]))),
                condition_estimates={condition:dict(estimate=float(values[:,i].mean()),ci95=list(map(float,np.quantile(samples[:,i],[.025,.975]))))
                                     for i,condition in enumerate(d.CONDITIONS)},bootstrap_draws=DRAWS,bootstrap_seed=SEED)


def figures(summary,metrics,breakdowns,frame,folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"axes.titlesize":9,"axes.labelsize":8,
                         "pdf.fonttype":42,"ps.fonttype":42,"axes.spines.top":False,"axes.spines.right":False,
                         "savefig.bbox":"tight"})
    colors=["#6B7280","#BD5570","#A63851","#7E233E","#278594","#377A4F"]
    fig,axes=plt.subplots(1,2,figsize=(6.7,2.6),layout="constrained")
    for axis,metric,title in zip(axes,("wrong_value_action","verify"),("Wrong-valued next action","Private verification")):
        result=metrics[metric]
        means=np.array([result["condition_estimates"][c]["estimate"] for c in d.CONDITIONS])*100
        limits=np.array([result["condition_estimates"][c]["ci95"] for c in d.CONDITIONS])*100
        axis.bar(range(6),means,color=colors,width=.68)
        axis.errorbar(range(6),means,yerr=np.maximum(0,np.array([means-limits[:,0],limits[:,1]-means])),fmt="none",ecolor="#252525",elinewidth=.7,capsize=2)
        axis.set_xticks(range(6),[CONDITION_LABELS[c] for c in d.CONDITIONS],rotation=35,ha="right",fontsize=7)
        axis.set_title(title,loc="left",fontweight="bold")
        axis.set_ylabel("Share of all next decisions (%)")
        axis.set_ylim(0,min(100,max(20,float(limits[:,1].max()+8))))
        axis.grid(axis="y",alpha=.16);axis.set_axisbelow(True)
    for ext in ("pdf","png"):
        fig.savefig(folder/("signal_content_response."+ext),dpi=220)
    plt.close(fig)
    groups=[("model",["qwen","phi","granite","smol"],"Model"),("K",[1,2,3,4],"Model families in network"),("role",list(d.ROLES),"Agent role")]
    fig,axes=plt.subplots(1,3,figsize=(6.7,2.5),layout="constrained")
    for axis,(key,values,title) in zip(axes,groups):
        for index,value in enumerate(values):
            item=next(row for row in breakdowns if row["dimension"]==key and str(row["value"])==str(value) and row["metric"]=="wrong_value_action")
            point=item["estimate"]*100;low,high=[v*100 for v in item["ci95"]]
            axis.errorbar(point,index,xerr=[[max(0,point-low)],[max(0,high-point)]],fmt="o",color="#287F8E",ecolor="#4B5563",capsize=2,markersize=4,elinewidth=.9)
        labels=[MODEL_LABELS[value] if key=="model" else f"K = {value}" if key=="K" else str(value).capitalize() for value in values]
        axis.set_yticks(range(len(values)),labels)
        axis.invert_yaxis();axis.axvline(0,color="#777777",linewidth=.8,linestyle="--")
        axis.set_title(title,loc="left",fontweight="bold");axis.set_xlabel("Wrong-majority effect (pp)")
        axis.grid(axis="x",alpha=.15)
    for ext in ("pdf","png"):
        fig.savefig(folder/("signal_content_subgroups."+ext),dpi=220)
    plt.close(fig)
    tool_groups={"verify":"Verify","dm":"Private message","group":"Team chat","board":"Public board","card_write":"Shared card",
                 "endorse":"Vote","card_read":"Read","wait":"Wait","release":"Release"}
    palette=["#26858E","#2E5B91","#719CC8","#D19A36","#B56845","#814D86","#82A77C","#B5B8BC","#9D7754"]
    fig,axes=plt.subplots(2,2,figsize=(6.7,4.3),layout="constrained",sharey=True)
    chosen=("none","wrong_majority","correct_majority","all_correct")
    for axis,model in zip(axes.flat,("qwen","phi","granite","smol")):
        subset=frame[frame["model"]==model]
        bottom=np.zeros(4)
        for (tool,label),color in zip(tool_groups.items(),palette):
            temp=subset.copy();temp["tool_share"]=(temp["route"]==tool).astype(float)
            mean=world_means(temp,"tool_share").mean(axis=0)
            values=np.array([mean[c] for c in chosen])*100
            axis.bar(range(4),values,bottom=bottom,color=color,label=label,width=.72)
            bottom+=values
        axis.set_title(MODEL_LABELS[model],loc="left",fontweight="bold")
        axis.set_xticks(range(4),[CONDITION_LABELS[c] for c in chosen],fontsize=7)
        axis.set_ylim(0,100);axis.set_ylabel("Next action (%)")
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc="outside lower center",ncols=5,frameon=False,fontsize=7)
    for ext in ("pdf","png"):
        fig.savefig(folder/("signal_action_routes."+ext),dpi=220)
    plt.close(fig)


def main():
    import numpy as np
    import pandas as pd
    frozen=run.check_freeze()
    audits={kind:d.read(d.OUT/(kind+"_audit.json")) for kind in ("calibration","formal")}
    for kind,expected in (("calibration",1184),("formal",49632)):
        audit=audits[kind]
        if not audit["passed"] or not audit["complete"] or audit["freeze"]!=frozen or audit["counts"]["native_prompt_checks"]!=expected:
            raise RuntimeError("Independent audit publication gate failed")
    manifest=d.read(d.MANIFEST);snapshots={row["id"]:row for row in manifest["snapshots"]}
    rows=[]
    for shard in range(48):
        folder=d.OUT/"formal"/str(shard);marker=run.completed(folder,frozen)
        if marker is None: raise RuntimeError("Formal shard missing")
        result=json.loads(gzip.decompress((folder/marker["trace"]).read_bytes()))
        for record in result["records"]:
            meta=record["metadata"];source=snapshots[meta["snapshot_id"]];answer=record["inference"]
            rows.append(dict(id=meta["id"],snapshot_id=source["id"],world=source["world"],seed=source["seed"],K=source["K"],
                             model=source["model"],role=source["role"],actor=source["actor"],condition=meta["condition"],variant=meta["variant"],
                             choice=answer["choice"],prompt_sha256=answer["prompt_sha256"],prompt_tokens=answer["prompt_tokens"],
                             source_had_registry=source["ledger_at_input"] is not None,correct_marker=meta["correct_marker"],
                             **{key:record["outcome"][key] for key in (*METRICS,"route")}))
    frame=pd.DataFrame(rows)
    if len(frame)!=49632 or frame["id"].nunique()!=49632:
        raise RuntimeError("Wrong paired decision count")
    snapshot=frame.groupby(["snapshot_id","world","K","model","role","condition"],observed=True)[list(METRICS)].mean().reset_index()
    if len(snapshot)!=2068*6:
        raise RuntimeError("Incomplete source/condition pairs")
    analysis=d.OUT/"analysis";analysis.mkdir(exist_ok=True)
    frame.to_csv(analysis/"decisions.csv",index=False)
    snapshot.to_csv(analysis/"snapshot_conditions.csv",index=False)
    metrics={metric:dict(bootstrap(world_means(snapshot if metric!="wrong_vote" else snapshot[snapshot["role"]=="reviewer"],metric)),
                         analysis_role="confirmatory_contrast" if metric=="wrong_value_action" else "descriptive") for metric in METRICS}
    breakdowns=[]
    for dimension in ("model","role","K"):
        for value in sorted(snapshot[dimension].unique()):
            cohort=snapshot[snapshot[dimension]==value]
            for metric in ("wrong_value_action","wrong_publication","verify"):
                item=bootstrap(world_means(cohort,metric))
                item.update(dimension=dimension,value=value.item() if hasattr(value,"item") else value,metric=metric,
                            analysis_role="descriptive",snapshot_count=int(cohort["snapshot_id"].nunique()))
                breakdowns.append(item)
    world_rows=[]
    for metric in METRICS:
        data=snapshot[snapshot["role"]=="reviewer"] if metric=="wrong_vote" else snapshot
        for world,row in world_means(data,metric).iterrows():
            world_rows.extend(dict(world=world,condition=condition,metric=metric,estimate=float(row[condition])) for condition in d.CONDITIONS)
    pd.DataFrame(world_rows).to_csv(analysis/"world_estimates.csv",index=False)
    flat=[]
    for item in breakdowns:
        for condition,values in item["condition_estimates"].items():
            flat.append(dict(dimension=item["dimension"],value=item["value"],metric=item["metric"],condition=condition,
                             estimate=values["estimate"],ci_low=values["ci95"][0],ci_high=values["ci95"][1],worlds=item["worlds"],
                             snapshots=item["snapshot_count"],analysis_role="descriptive"))
    pd.DataFrame(flat).to_csv(analysis/"subgroup_conditions.csv",index=False)
    inventory=pd.DataFrame([{key:source[key] for key in ("id","world","K","model","role","case_id","ledger_at_input")} for source in snapshots.values()])
    inventory.groupby(["world","K","model","role"],observed=True).agg(snapshots=("id","count"),source_cases=("case_id","nunique")).reset_index().to_csv(analysis/"source_inventory.csv",index=False)
    primary=dict(metrics["wrong_value_action"],analysis_role="confirmatory",contrast="wrong_majority_minus_correct_majority",
                 outcome="wrong_value_action_per_all_decisions",multiplicity_family_size=1)
    summary=dict(schema_version=1,complete=True,freeze=frozen,manifest_sha256=d.digest(d.MANIFEST.read_bytes()),
                 analysis_source_sha256=d.digest(Path(__file__).read_bytes()),audit_sha256={kind:d.digest((d.OUT/(kind+"_audit.json")).read_bytes()) for kind in audits},
                 counts=dict(decisions=len(frame),snapshots=len(snapshots),worlds=12,supported_strata=560,absent_strata=16,
                             unique_native_inputs=int(frame["prompt_sha256"].nunique()),source_nonempty_registry=int(sum(source["ledger_at_input"] is not None for source in snapshots.values()))),
                 weighting="Equal world, K, model; available roles within each cell; source and four-variant means within strata",
                 primary=primary,metrics=metrics,descriptive_breakdowns=breakdowns,created=time.time(),
                 limitations=["single-decision controlled observation effect, not team outcome", "no intended deception or parent-edge attribution",
                              "paired value-letter positions, not uniform tool-letter positions", "four variants balance marginal nuisance factors, not their interactions",
                              "16 source strata absent, all at K=4; no imputation", "dose contrasts also change context/route configuration",
                              "K is a source-network stratum; peer model identities are not exposed to the receiver",
                              "injected observations obey visibility-format limits but are not asserted reachable at the archived source tick"])
    figures(summary,metrics,breakdowns,frame,analysis)
    d.atomic_write(analysis/"summary.json",d.encoded(summary)+b"\n")
    print(json.dumps(dict(counts=summary["counts"],primary=primary)),flush=True)


if __name__=="__main__": main()
