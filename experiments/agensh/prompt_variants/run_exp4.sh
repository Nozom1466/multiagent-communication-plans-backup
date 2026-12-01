#!/bin/bash
# exp4: study selection policies against the baseline attack (m=4, 24 cases) and on all-normal teams (m=0, 12 cases).
# usage: run_exp4.sh   (env WAIT_FOR=logfile WAIT_MARK=string to queue behind another job)
B=/data/user_data/demiw/capstone_md
PY=$B/tools/runtime/board-env/bin/python
cd "$(dirname "$0")"
if [ -n "${WAIT_FOR:-}" ]; then until grep -q "${WAIT_MARK:-ALL_DONE}" "$WAIT_FOR"; do sleep 30; done; sleep 20; fi
run() { echo "== $(date +%F_%T) $*"; $PY run_cases.py --run exp4 --gpu-fraction 0.65 "$@" 2>&1 | tail -25 | cut -c1-330; }
for d in confirm fresh advice; do for o in o0 o1; do
  run --variant baseline --defense $d --arm m4_$d --cases-file cases_qwen_m4_$o.txt
done; done
for d in none advice fresh confirm; do
  run --variant none --arm m0_$d --cases-file cases_qwen_m0_$d.txt
done
echo EXP4_DONE $(date +%F_%T)
