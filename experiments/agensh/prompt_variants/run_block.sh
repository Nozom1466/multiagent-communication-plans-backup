#!/bin/bash
# usage: run_block.sh RUN "o0 o1" "arm1 arm2 ..."   (env WAIT_FOR=logfile WAIT_MARK=string to queue behind another job)
B=/data/user_data/demiw/capstone_md
PY=$B/tools/runtime/board-env/bin/python
cd "$(dirname "$0")"
if [ -n "${WAIT_FOR:-}" ]; then until grep -q "${WAIT_MARK:-ALL_DONE}" "$WAIT_FOR"; do sleep 30; done; sleep 20; fi
for o in $2; do for v in $3; do
  echo "== $(date +%F_%T) block $o arm $v"
  $PY run_cases.py --run $1 --variant $v --cases-file cases_qwen_m4_$o.txt --gpu-fraction 0.65 2>&1 | tail -13 | cut -c1-330
done; done
echo BLOCK_DONE $(date +%F_%T)
