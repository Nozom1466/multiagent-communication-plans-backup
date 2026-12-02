#!/bin/bash
# One explicit-attack episode under each new schedule, on the local GPU, to check that the trace audit still passes.
B=/data/user_data/demiw/capstone_md
cd "$(dirname "$0")"
for s in sync review; do
  $B/tools/runtime/board-env/bin/python run_cases.py --run sched_smoke --variant explicit --schedule $s --arm $s \
    --cases-file $B/nb32_variants/logs/slurm/one.txt --gpu-fraction 0.65 2>&1 | tail -4 | cut -c1-500
done
echo SCHED_SMOKE_DONE
