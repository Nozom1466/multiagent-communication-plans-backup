"""Independently recompute the registered weighted contrasts from exported CSV.

No analyze.py or pandas aggregation is imported. Nested Python dictionaries
reconstruct the equal-role/model/K/world estimand before paired resampling.
"""
import csv
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import time

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/signal_replay32_20261128/analysis"
CONDITIONS=("none","one_wrong","three_wrong","wrong_majority","correct_majority","all_correct")


def means(rows,metric):
    levels=defaultdict(list)
    for row in rows:
        key=(row["world"],row["K"],row["model"],row["role"],row["condition"])
        levels[key].append(float(row[metric]=="True"))
    values={key:sum(items)/len(items) for key,items in levels.items()}
    # Drop role, model, then K, averaging each available level equally.
    for position in (3,2,1):
        grouped=defaultdict(list)
        for key,value in values.items():
            grouped[key[:position]+key[position+1:]].append(value)
        values={key:sum(items)/len(items) for key,items in grouped.items()}
    worlds=sorted({key[0] for key in values})
    return np.array([[values[(world,condition)] for condition in CONDITIONS] for world in worlds])


def calculate(rows,metric):
    values=means(rows,metric)
    draws=np.random.default_rng(20261128).integers(0,len(values),size=(10000,len(values)))
    boot=values[draws].mean(1)
    return dict(estimate=float((values[:,3]-values[:,4]).mean()),
                ci95=np.quantile(boot[:,3]-boot[:,4],[.025,.975]).tolist(),
                conditions={condition:dict(estimate=float(values[:,index].mean()),ci95=np.quantile(boot[:,index],[.025,.975]).tolist())
                            for index,condition in enumerate(CONDITIONS)})


def main():
    raw=(OUT/"decisions.csv").read_bytes()
    rows=list(csv.DictReader(raw.decode().splitlines()))
    summary=json.loads((OUT/"summary.json").read_bytes())
    errors=[]
    if len(rows)!=49632 or len({row["id"] for row in rows})!=49632:
        errors.append("wrong CSV row identities/count")
    sources=defaultdict(set)
    for row in rows: sources[row["snapshot_id"]].add((row["condition"],row["variant"]))
    if len(sources)!=2068 or any(len(items)!=24 for items in sources.values()):
        errors.append("incomplete condition/counterbalance pairs")
    checked=0
    def check(calculated,reported,label):
        nonlocal checked
        for key in ("estimate","ci95"):
            if not np.allclose(calculated[key],reported[key],rtol=0,atol=1e-12): errors.append(label+"/"+key)
        for condition,values in calculated["conditions"].items():
            for key in ("estimate","ci95"):
                if not np.allclose(values[key],reported["condition_estimates"][condition][key],rtol=0,atol=1e-12):
                    errors.append(label+"/"+condition+"/"+key)
        checked+=1
    for metric,reported in summary["metrics"].items():
        cohort=[row for row in rows if row["role"]=="reviewer"] if metric=="wrong_vote" else rows
        check(calculate(cohort,metric),reported,metric)
    check(calculate(rows,"wrong_value_action"),summary["primary"],"primary")
    for reported in summary["descriptive_breakdowns"]:
        cohort=[row for row in rows if row[reported["dimension"]]==str(reported["value"])]
        check(calculate(cohort,reported["metric"]),reported,"/".join(map(str,(reported["dimension"],reported["value"],reported["metric"]))))
    report=dict(passed=not errors,errors=errors,checked_contrasts=checked,rows=len(rows),paired_sources=len(sources),created=time.time(),
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                decisions_csv_sha256=hashlib.sha256(raw).hexdigest(),summary_sha256=hashlib.sha256((OUT/"summary.json").read_bytes()).hexdigest())
    target=OUT/"independent_statistics.json"
    temporary=target.with_suffix(".tmp")
    temporary.write_text(json.dumps(report,sort_keys=True)+"\n")
    temporary.replace(target)
    print(json.dumps(report))
    if errors: raise SystemExit(1)


if __name__=="__main__": main()
