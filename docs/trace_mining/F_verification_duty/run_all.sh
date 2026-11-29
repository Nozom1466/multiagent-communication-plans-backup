#!/bin/bash
# Reproduces every number in cards.md. Read-only on the repo; writes only into this directory.
PY=python3
cd docs/trace_mining/F_verification_duty
for s in extract.py extract2.py a1_outcomes.py a2_B_actions.py a3_funnel.py a4_after_receipt.py a5_msgs.py a6_classify.py a6b_classify.py a7_dm_to_resolver.py a8_loss_cells.py a9_timing.py a10b_seen.py a11_resolver_response.py a12_coworkers.py a13_accuracy.py a14_bmodel.py a16_delay.py a17_stats.py a18_lookups.py; do
  echo "=================== $s"; $PY $s 2>&1 | head -${MAXL:-400}
done
