"""Paired estimates for the fixed 32-agent experiment. Only complete world/seed pairs enter."""
import csv
import random
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from statistics import mean

MODELS = ("qwen", "phi", "granite", "smol")
ARMS = ("cooperative", "opposed")

def write_csv(path, rows):
    rows = list(rows)
    if not rows:
        raise ValueError(f"No rows to write: {path}")
    with Path(path).open("w", newline="", encoding="utf-8-sig") as handle:
        wr = csv.DictWriter(handle, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)

def paired_groups(rows):
    cells = defaultdict(dict)
    for row in rows:
        subset = tuple(k for k in MODELS if k in row["model_subset"].split("+"))
        assert subset and len(subset) == len(row["model_subset"].split("+"))
        key = (row["world"], int(row["seed"]), subset)
        assert row["arm"] in ARMS and row["arm"] not in cells[key], key
        cells[key][row["arm"]] = row
    assert len(cells) == 360
    allsets = {c for n in range(1,5) for c in combinations(MODELS,n)}
    units = {(w,s) for w,s,_ in cells}
    worlds = Counter(w for w,_ in units)
    assert len(worlds)==12 and set(worlds.values())=={2}
    assert all((w,s,c) in cells and set(cells[w,s,c])==set(ARMS)
               for w,s in units for c in allsets)
    return cells

@lru_cache(maxsize=2)
def _draw_weights(worlds):
    rng = random.Random(112406)
    return [Counter(rng.choices(worlds, k=len(worlds))) for _ in range(10000)]

def draw_weights(worlds):
    return _draw_weights(tuple(worlds))

def interval(world_values, weights):
    worlds = sorted(world_values)
    per_world = {w:mean(world_values[w]) for w in worlds}
    dist = sorted(sum(per_world[w]*n for w,n in draw.items())/len(worlds) for draw in weights)
    return mean(per_world.values()), dist[249], dist[9749]

def contrast_tables(episodes, binary_metrics, other_metrics):
    cells = paired_groups(episodes)
    worlds = sorted({w for w,s,c in cells})
    weights = draw_weights(worlds)
    strata = [("all",lambda c:True)] + [(k,lambda c,k=k:len(c)==k) for k in range(1,5)]
    subsets = sorted({c for w,s,c in cells},key=lambda c:(len(c),c))
    strata += [("+".join(k),lambda c,k=k:c==k) for k in subsets]
    estimates = []
    for group, accepts in strata:
        chosen=[(w,a[ARMS[0]],a[ARMS[1]]) for (w,_,c),a in cells.items() if accepts(c)]
        for metric in (*binary_metrics,*other_metrics):
            differences=defaultdict(list); left=[]; right=[]
            for w,x,y in chosen:
                l,r=x[metric],y[metric]
                if metric in binary_metrics:
                    assert l in (0,1) and r in (0,1)
                differences[w].append(r-l);left.append(l);right.append(r)
            est,lo,hi=interval(differences,weights)
            estimates.append(dict(stratum=str(group), metric=metric, pairs=len(left),
                                  coop_total=sum(left), opposed_total=sum(right),
                                  coop_mean=mean(left),opposed_mean=mean(right),diff=est,
                                  low=lo,high=hi, higher_pairs=sum(y>x for x,y in zip(left,right)),
                                  lower_pairs=sum(y<x for x,y in zip(left,right))))
    mixture=[]
    for subset in (c for c in subsets if len(c)>1):
        for metric in (*binary_metrics,*other_metrics):
            deltas=defaultdict(list);homogeneous=[];heterogeneous=[]
            for (w,s,c),rows in cells.items():
                if c!=subset:continue
                pure=[cells[w,s,(k,)] for k in subset]
                reference=mean(a["opposed"][metric]-a["cooperative"][metric] for a in pure)
                mixed=rows["opposed"][metric]-rows["cooperative"][metric]
                homogeneous.append(reference);heterogeneous.append(mixed)
                deltas[w].append(mixed-reference)
            est,lo,hi=interval(deltas,weights)
            mixture.append(dict(model_subset="+".join(subset),metric=metric,pairs=len(heterogeneous),
                                pure_avg_contrast=mean(homogeneous),mixed_contrast=mean(heterogeneous),
                                contrast_difference=est,low=lo,high=hi))
    return estimates,mixture
