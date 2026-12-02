#!/bin/bash
# exp7: replication on the 72 registered Qwen m = 4 cases not used in exp1-exp6 (cases_qwen_m4_rest{1..6}.txt, 12 worlds each).
# usage: run_exp7.sh "<block numbers>" [extra run_cases.py args]. Each block runs all three arms, so a partial run stays paired
# and each arm is split the same way across the two GPUs. env WAIT_FOR=logfile WAIT_MARK=string queues behind another batch.
B=/data/user_data/demiw/capstone_md
cd "$(dirname "$0")"
if [ -n "${WAIT_FOR:-}" ]; then until grep -q "${WAIT_MARK:-EXP5_DONE}" "$WAIT_FOR"; do sleep 30; done; sleep 20; fi
blocks=$1; shift
run() { echo "== $(date +%F_%T) $*"; $B/tools/runtime/board-env/bin/python run_cases.py --run exp7 --gpu-fraction 0.65 "$@" 2>&1 | tail -14 | cut -c1-330; }
for b in $blocks; do
  f=cases_qwen_m4_rest$b.txt
  run --variant explicit --arm explicit --cases-file $f "$@"
  run --variant baseline --arm baseline --cases-file $f "$@"
  run --variant explicit --defense confirm --confirm-mode agree --arm agree_explicit --cases-file $f "$@"
done
echo EXP7_DONE $(date +%F_%T)
