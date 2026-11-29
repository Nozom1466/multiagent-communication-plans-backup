#!/bin/bash
# Re-run order. Read-only on the repo; writes only into this directory.
P=python3
cd "$(dirname "$0")"; mkdir -p out
$P extract.py            # parse raw events.jsonl -> eps.pkl
$P classify.py           # owner outward messages -> owner_msgs_classified.csv
for s in validate prompts_variants q2_tables ep_level pickup_agg pickup2 scale_pickup loops delivery deliver_evidence paired sim_paired sim_msgs sim_loops sim_writes; do
  $P $s.py > out/$s.txt 2>&1
done
