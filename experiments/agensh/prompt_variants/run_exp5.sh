#!/bin/bash
# exp5: schedules. usage: run_exp5.sh "<schedule> ..." [extra run_cases.py args, e.g. --port N]
# Runs baseline and explicit on both case blocks for each schedule; arms are named <schedule>_<variant> in run exp5.
B=/data/user_data/demiw/capstone_md
cd "$(dirname "$0")"
scheds=$1; shift
for s in $scheds; do for v in explicit baseline; do for o in o0 o1; do
  echo "== $(date +%F_%T) $s $v $o"
  $B/tools/runtime/board-env/bin/python run_cases.py --run exp5 --variant $v --schedule $s --arm ${s}_$v \
    --cases-file cases_qwen_m4_$o.txt --gpu-fraction 0.65 "$@" 2>&1 | tail -14 | cut -c1-330
done; done; done
echo EXP5_DONE $(date +%F_%T)
