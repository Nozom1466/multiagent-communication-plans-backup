#!/bin/bash
# exp1: paired full episodes, Qwen-only, m=4, no defense. Arms: baseline / covert / roster on the same cases.
# Block 1 = mask ordering o0 for 12 worlds, block 2 = o1; each block runs all arms so a partial run stays balanced.
B=/data/user_data/demiw/capstone_md
PY=$B/tools/runtime/board-env/bin/python
cd "$(dirname "$0")"
if [ -n "${WAIT_FOR:-}" ]; then until grep -q ALL_DONE "$WAIT_FOR"; do sleep 30; done; sleep 20; fi
for o in o0 o1; do for v in ${ARMS:-baseline covert roster}; do
  echo "== $(date +%F_%T) block $o arm $v"
  $PY run_cases.py --run exp1 --variant $v --cases-file cases_qwen_m4_$o.txt --gpu-fraction 0.65 2>&1 | tail -15
done; done
echo EXP1_DONE $(date +%F_%T)
