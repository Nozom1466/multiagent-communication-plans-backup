"""Estimate system recovery and delivery effects only from a complete verified native archive."""
import csv
import json
import random
from collections import defaultdict
from statistics import mean

from status import RUN, read, status


def estimate(rows, metric):
    worlds = defaultdict(list)
    joint = [0]*4
    for row in rows:
        c, t = map(int, row[metric])
        joint[2*c+t] += 1
        worlds[row["world"]].append(t-c)
    if len(worlds) != 12 or len({len(events) for events in worlds.values()}) != 1:
        raise ValueError("Incomplete common blocks")
    contrasts = [mean(worlds[w]) for w in sorted(worlds)]
    rng = random.Random(241122)
    samples = sorted(mean(rng.choices(contrasts, k=12)) for _ in range(10000))
    return dict(pairs=len(rows), neither=joint[0], treatment_only=joint[1], control_only=joint[2],
                both=joint[3], control_success=joint[2]+joint[3], treatment_success=joint[1]+joint[3],
                treatment_minus_control=mean(contrasts), cluster_95_low=samples[249], cluster_95_high=samples[9749])


def summarize():
    rows=[]
    progress = status(pair_rows=rows)
    if not progress["all_native_pairs_present"]:
        return dict(estimated=False, verified_native_pairs=progress["paired_treatments_verified"],
                    required=progress["paired_treatments_required"])
    design = {c["id"]:c for c in read(RUN/"manifest.json")["cases"]}
    archive = RUN/"paired_native"
    groups = defaultdict(list)
    for row in rows:
        c=design[row["control"]]
        groups["+".join(c["models"])].append(row)
        groups["all_compositions"].append(row)
    records = [dict(composition=group, metric=metric, **estimate(rows,metric))
               for group,rows in sorted(groups.items()) for metric in ("recovered","strict")]
    dst = archive/"system_outcome_effects.csv"
    tmp = dst.with_suffix(".tmp")
    with tmp.open("w",newline="",encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    tmp.replace(dst)
    return dict(estimated=True, verified_native_pairs=len(rows), outcome_table=str(dst))


if __name__ == "__main__":
    print(json.dumps(summarize(),ensure_ascii=False,indent=2))
