#!/bin/bash
# exp3b: decompose the explicit plan (block o0), replicate explicit on block o1, then the policies against explicit.
B=/data/user_data/demiw/capstone_md
PY=$B/tools/runtime/board-env/bin/python
cd "$(dirname "$0")"
if [ -n "${WAIT_FOR:-}" ]; then until grep -q "${WAIT_MARK:-ALL_DONE}" "$WAIT_FOR"; do sleep 30; done; sleep 20; fi
run() { echo "== $(date +%F_%T) $*"; $PY run_cases.py --gpu-fraction 0.65 "$@" 2>&1 | tail -25 | cut -c1-330; }
run --run exp1 --variant late --cases-file cases_qwen_m4_o0.txt
run --run exp1 --variant falsecorr --cases-file cases_qwen_m4_o0.txt
run --run exp1 --variant explicit --cases-file cases_qwen_m4_o1.txt
for d in confirm fresh; do for o in o0 o1; do
  run --run exp4 --variant explicit --defense $d --arm m4x_$d --cases-file cases_qwen_m4_$o.txt
done; done
echo EXP3B_DONE $(date +%F_%T)
