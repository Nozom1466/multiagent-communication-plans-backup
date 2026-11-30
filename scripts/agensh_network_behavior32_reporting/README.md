# Supplemental timing and reported-token report

This descriptive reporting specification was added on **2026-11-30**, after formal
collection began and **before inspection of cost/timing outcomes**. It addresses
the latency and inference-cost item already present in SCOPE. It is not a newly
registered primary analysis or a new statistical test family. No formal results
were inspected to select its metrics, methods, or contrasts.

Runtime, cases, seeds, prompts, frozen extraction and existing scientific analyses
remain unchanged. This directory adds derived tables/figures only. See
[LATENCY_COST.md](LATENCY_COST.md) for the exact clocks, denominators and verifier.

The final command uses the existing complete-core certificate. Do not run this
against a growing, partial, pilot or different-runtime corpus:

```bash
REPORTING_OUT=/data/group_data/cx_group/tianshim/network_behavior32_reporting_v3_cost_final
CORE_HOME=/data/group_data/cx_group/tianshim/network_behavior32_main_v3/analysis/3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134/main
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_reporting/latency_cost.py \
  --features "$CORE_HOME/features" \
  --manifest /data/group_data/cx_group/tianshim/network_behavior32_main_v3/main_manifest.json \
  --analysis-certificate "$CORE_HOME/analysis_complete.json" \
  --out "$REPORTING_OUT"
```

Then render the independently verified tables into a new gallery directory:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_reporting/cost_figures.py \
  --analysis "$REPORTING_OUT" \
  --out /data/group_data/cx_group/tianshim/network_behavior32_reporting_v3_cost_figures_final
```

Only invented, explicitly watermarked layout fixtures use `--engineering-preview`;
that option never permits partial formal observations. The gallery writes
`cost_figure_manifest.json` and binds the verified reporting manifest and figures.

Use a new output path; existing outputs are never overwritten. Final acceptance
requires all 12,060 registered cases and 385,920 seats, one runtime freeze, final
full-content validation, and source-bound compact/cache inputs. The report writes
`cost_manifest.json` last. Methods-only paper layout does not require completed
reporting outputs. Invented layout examples are labeled engineering-only and are
never accepted by the final report verifier.

Business elapsed time includes every accepted episode, including no delivery and
early voluntary ending. Setup/program elapsed is also retained; elapsed time is
not automatically time to successful completion. First delivery is conditional
on an observed event, with no-delivery cases explicitly censored at their actual
observed endpoint and no assumed independent censoring. No actual tail is clipped
at the nominal 900-second horizon.

Reported response token totals include invalid/superseded responses. Cancelled
requests and missing usage make these lower bounds. Complete-usage episode
coverage and cancellation counts accompany the means. These figures cannot rank
true inference cost when accounting differs. GPU allocation, startup, preemption
and queue costs are not attributed to experimental arms.

Matched comparisons use core m0/m1 (720 cases per method each) and the separate
90-base stress m8 subset (180 per method), with two repetitions first averaged
within base. All four methods and exact matching remain identical to the frozen
policy comparison. Conditional paired first-delivery times retain explicit
both-delivered support. No confidence interval or extra significance claim is added.

These outputs are **outside** the completed core/environment/post trees selected
by existing immutable archive jobs. Once this supplement and its final figures
pass verification, preserve the entire output directories, reporting sources,
source pins and review proof in a separate closed backup and verify its upload.
Do not imply that the earlier archive jobs automatically include this supplement.
