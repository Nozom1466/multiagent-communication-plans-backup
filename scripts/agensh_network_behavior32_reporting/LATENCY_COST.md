# Descriptive latency and reported inference tokens

This standalone supplement closes the latency/inference-cost reporting item in SCOPE.
It changes no registration, model request, runtime, primary contrast, frozen analysis,
or existing archive job. It runs only after the complete core analysis has a valid
completion certificate. Its outputs require separate later backup/publication.

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_reporting/latency_cost.py \
  --features <complete-core-features> --manifest <main_manifest.json> \
  --analysis-certificate <core-analysis_complete.json> --out <new-output-directory>
```

Final mode requires all 12,060 registered episodes and all 385,920 actual seats,
one execution freeze, a final full-content-verified core certificate, exact accepted
markers and certificate-bound cache metadata. Only used compact tables, per-case
episode and state-interval files, markers, and source files are read/hashed. Unused
exposure caches and raw trajectories are covered by the core certificate and are
not rescanned. No partial-formal, pilot, or scripted report is accepted. Plot-only
invented layout fixtures must be clearly labeled `synthetic_layout`; they do not
pass `verify_report` and are not scientific evidence.

## Time and censoring

`endpoint_ms` and `first_delivery_ms` are program-start-relative, before native
Mattermost/board setup. The initial cached target interval (`selection_version=0`,
no start dispatch) has identical start bounds. That value is exactly the audited
business start: `episode_deadline_ms - 900000`. The module verifies the initial
record, unique interval versions, and the final interval/episode endpoint.

Both program elapsed and business elapsed are exported. All episodes remain in
their elapsed-time denominator, including failure and early voluntary ending.
The real elapsed tail is never clipped to 900 seconds. Short elapsed time can
mean agents stopped early; it is not evidence of successful efficiency. Serving
startup, queueing and allocation occupancy occur outside this business clock.

First accepted valid delivery is an event, not the episode stopping rule or the
final delivery status. Its latency is missing if no delivery occurs. Such an
episode is right-censored at its observed business endpoint, with the terminal
reason retained. Early ending can be informative censoring; no survival estimate
or independent-censoring assumption is made. Delivered-only means give explicit
episode and base support. A paired first-delivery difference uses only matched
pairs where both delivered, and is labeled as conditional; missing pairs are not
silently treated as zero or as 900-second deliveries.

## Token and request denominators

Reported prompt/completion tokens sum the usage actually returned by the serving
API, including invalid and superseded responses. Cancelled requests can perform
unreported work, and some responses can lack usage. `usage_partial=1` marks either
case. The reported totals are then lower bounds, not actual total inference cost.
Every episode remains in reported-token means. A numeric zero with incomplete
usage is not a claim that no inference took place. Do not rank true method cost
when accounting coverage differs.

The summary displays complete/incomplete episode counts and complete-usage episode
fraction, as well as requests, returned responses and cancellations. The returned
response fraction is not a usage-completeness fraction. This compact schema does
not identify the exact number of responses missing token usage. Zero requests
produce missing request-level ratios. Network costs are stratified by K/exact
composition, never copied to each component model brand. GPU-hours by arm are not
invented from shared allocations; measured startup/requeue/global GPU accounting
remains separate.

## Cohorts, outputs and verifier

`cost_episodes.csv` contains every registered case, clocks, event/censor fields,
request counts, reported tokens and partial-usage flags. `cost_descriptive.csv`
keeps stage, m, policy, publication policy, K and exact composition separate.

`cost_summary.csv` keys are `(cohort,method,scope,K,composition)`. Scope is `overall`
(K/composition empty), `K` (1–4), or `exact_composition` (all fifteen). Core m0/m1
use 360 bases × two repeats = 720 episodes **per method**. Stress m8 uses exactly
the registered 90 bases × two repeats = 180 episodes per method and its own
matched None/mask0 controls. Diagnostic withholding is excluded from these policy
cohorts. None controls reused for these comparisons are not independent new cases.

Summary columns explicitly distinguish registered/observed/used episodes and bases,
complete/partial usage, request/response/cancellation support, reported-token sums
and means, business/program elapsed means, final strict delivery count/rate, ever
delivered count/rate, and conditional first-delivery time/support. Means average
repetitions within a base before equally weighting bases. Counts retain original
episode denominators. All-completed failure cases remain included.

`cost_pairs.csv` preserves exact case IDs for Advice−None, Fresh−None, Confirm−None,
and Confirm−Fresh, by registered base/repetition and metric. `cost_policy_contrasts.csv`
averages available paired differences within base then equally across bases, with
registered/estimable pair/base counts and partial-usage support. These are descriptive
differences, with no new confidence intervals, hypothesis family, or causal mediation
claim. First-delivery comparisons are explicitly selected on both counterparts
having delivered.

`cost_manifest.json` is written last. It binds the features/registry/core certificate,
all used source files and initial interval files, every output hash and row count,
exact 12,060/385,920 support, one runtime freeze and metric definitions. It uses
`analysis="descriptive_latency_inference_cost"`, schema version 1. The source-bound
`verify_report(root, expected_features={"path":...,"sha256":...})` verifies the complete
corpus and independently regenerates all small output tables from the used cached
inputs; it does not re-extract raw events. It returns the bound manifest plus summary
and paired rows. The builder should call this once per final build. Methods-only
paper layout remains independent of this not-yet-produced final evidence.
