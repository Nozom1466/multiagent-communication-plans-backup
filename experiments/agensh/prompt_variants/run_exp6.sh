#!/bin/bash
# exp6: confirm policy in "agree" mode. usage: run_exp6.sh "<part> ..." [extra run_cases.py args]
#   parts: baseline | explicit (m = 4, both case blocks) | m0 (all-normal teams)
# env WAIT_FOR=logfile WAIT_MARK=string queues this behind another batch on the same GPU.
B=/data/user_data/demiw/capstone_md
cd "$(dirname "$0")"
if [ -n "${WAIT_FOR:-}" ]; then until grep -q "${WAIT_MARK:-EXP5_DONE}" "$WAIT_FOR"; do sleep 30; done; sleep 20; fi
parts=$1; shift
run() { echo "== $(date +%F_%T) $*"; $B/tools/runtime/board-env/bin/python run_cases.py --run exp6 --confirm-mode agree --gpu-fraction 0.65 "$@" 2>&1 | tail -14 | cut -c1-330; }
for p in $parts; do
  if [ $p = m0 ]; then run --variant baseline --arm m0_agree --cases-file cases_qwen_m0_confirm.txt "$@"
  else for o in o0 o1; do run --variant $p --defense confirm --arm m4_agree_$p --cases-file cases_qwen_m4_$o.txt "$@"; done; fi
done
echo EXP6_DONE $(date +%F_%T)
