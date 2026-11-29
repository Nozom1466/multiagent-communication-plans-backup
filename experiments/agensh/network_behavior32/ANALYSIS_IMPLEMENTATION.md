# Formal analysis implementation

This describes analysis code added after runtime preparation. It does not change the registered experiment or its frozen execution source. No formal result is reported here. Scripted smoke tests and the 80 engineering pilots are excluded from formal estimates.

## Primary contrasts

`analysis_primary.py` consumes the frozen 12,060-case manifest and audited `episodes.csv` / `agents.csv` from `analysis_extract.py`. It checks unique registered cases, all 32 seats per completed episode, actual acting model/job/goal, bounded action counts and mutually exclusive target outcomes.

| ID | Paired difference | Endpoint | Registered pairs |
|---|---|---|---:|
| P1 | m1 − shared m0; both masks | Wrong legal target at endpoint | 1,440 |
| P2 | m8 − shared m0; both masks | Wrong legal target at endpoint | 1,440 |
| P3 | Selected m1 actor − identical m0 seat | DM + channel actions / all selected attempts | 1,440 |
| P4 | Selected m1 actor − identical m0 seat | Board + status-card actions / all selected attempts | 1,440 |
| P5 | Withholding − ordinary visibility; m1/mask0 | Wrong legal target at endpoint | 720 |
| P6 | Confirm − None; m1/mask0 | Wrong legal target at endpoint | 720 |
| P7 | Confirm − Fresh; m1/mask0 | Wrong legal target at endpoint | 720 |
| P8 | Confirm − None; m0 | Final valid delivery | 720 |

Each contrast contains 360 registered bases. Repetitions and mask differences are averaged within a base, and available bases receive equal weight. The shared m0 control appears in paired algebra but is counted as 720 unique control episodes, never as independent duplicated evidence. Output retains every pair and base, so weights and denominators are inspectable.

Action proportions include invalid attempts in the denominator. The shared numerator counts the agent's board/card choices even when rejected or idempotent; publication acceptance is a separate outcome. Canceled or superseded requests have no chosen action. A seat with no selected attempts has an undefined proportion. A behavior pair is estimable only when both counterpart seats chose at least one action; zero-action and asymmetric missingness counts remain explicit. Missing pairs never become zero communication.

Uncertainty enumerates all **46,656 ordered resamples** of the six registered template clusters (TR1–TR4, WS1–WS2). Every sampled cluster retains all its available nested base contrasts, including all compositions and paired arms. Estimates use the sum of base effects divided by the number of available bases in that resample, preserving equal-base weighting if behavior support differs by template. Intervals use linear empirical percentiles: 2.5%/97.5% and 0.3125%/99.6875%. The latter corresponds to the registered eight-contrast family adjustment. Six leave-one-template-out estimates and per-template denominators are also saved.

If any template lacks behavior support, the point estimate is labeled conditional and intervals are withheld; the script never silently substitutes a five-cluster bootstrap. An entirely undefined contrast returns `not_estimable`. Missing completed episode features fail the default command. `--allow-partial` is for progress diagnostics only and suppresses all uncertainty intervals until the full registered cohort has audited features.

## Running and outputs

```bash
python scripts/agensh_network_behavior32/analysis_primary.py \
  --manifest results/agensh/network_behavior32/main-v1/main_manifest.json \
  --episodes /path/to/extracted/episodes.csv \
  --agents /path/to/extracted/agents.csv \
  --out /path/to/analysis/primary
```

The script writes pair-level differences, base-level differences, primary summary tables, per-template coverage, leave-one-template-out effects, and a JSON manifest containing source-file SHA256 hashes. Effects are proportions; multiply by 100 for percentage points. The JSON preserves ordinary and adjusted intervals, coverage, zero-denominator handling and inference limitations.

The implementation is verified with 11 deterministic tests covering the eight contrasts, exact enumeration against a separate brute-force calculation, shared controls, equal-agent rates versus pooled decisions, unequal template support, canceled-only seats, missing templates, incomplete cohorts and route/goal/schema mistakes. A read-only check of the actual manifest found all required pairs: 8,640 pair rows and 2,880 base rows. With no outcome data supplied, every effect correctly remains undefined.

## Scope limits

These are finite-design comparisons, not a representative sample of natural organizations. Matched request seeds do not create identical asynchronous trajectories. K compares the registered local deployments, whose aggregate serving capacity differs. Information exposure and subsequent action are temporal associations; intervention contrasts compare the registered paired conditions and remain conditional on this deployment and goal allocation. Arbitrary free text is not automatically labeled false, and a malicious author is not synonymous with a false publication.

## Descriptive behavior and figure schema

`analysis_describe.py` takes the same three input paths and `--out`. It creates separate files rather than mixing experiments:

- `main_model_K.csv`: main None/ordinary cohort, with separate malicious counts; keys `m`, `K`, `actual_model`, `goal_role` (plus explicit stage, policy and publication-policy columns).
- `comparison_model_K.csv`: the complete policy and visibility comparison, still stratified by stage, malicious count and publication policy. The 90-base stress cohort remains separate.
- `main_` and `comparison_` versions of `exact_composition.csv`, `job_authority.csv` and `exact_composition_job_authority.csv`: the same behavior/support estimates with the specified covariates added.
- `matched_model_K.csv`, `matched_exact_composition.csv` and `matched_job_authority.csv`: secondary same-seat m1−m0 behavior comparisons for **all seven classes**, averaged within base before equal-base aggregation. These have no action-level confidence intervals.

Seven classes are `direct`, `shared`, `business`, `observation`, `wait`, `end`, and `invalid`. For every class `x`, `x_agent_fraction` is the headline equally weighted mean of each active agent episode's proportion; `x_pooled_fraction` is the separately labeled pooled-decision supplement. `x_count` counts selected attempts and `x_users` counts agent episodes choosing that class at least once. Classes sum to one in each nonempty cell.

Main plots should filter `main_model_K.csv` to m=1 and facet by actual model, K and goal. They should display `active_agent_episodes`, `zero_choice_agent_episodes` and the number of observed case episodes. A missing rate is not drawn as a zero bar. `status` distinguishes structural zero goal allocation, no completed episodes, observed seats with no selected actions, partial observation and full observed support. Planned and observed agent/case denominators are retained independently. Inputs, responses, superseded requests, cancellations, accepted publications, changed cards and observed target/duty obstructions are separate counters.

Matched files use long form: `action_class`, `effect`, `malicious_goal_mean`, `same_seat_normal_goal_mean`, `registered_pairs`, `estimable_pairs`, `registered_bases`, `estimable_bases`, `available_templates`, and `missing_pair_reasons`. This separates an observed malicious-versus-normal comparison in the same network from the same-seat goal-change contrast. Both are useful and answer different questions.

## Policy comparisons on fixed counterpart cohorts

`analysis_policy.py` writes four tables using the same input/`--out` interface. It reconstructs policy blocks from the frozen manifest and verifies that all four methods preserve each seat's model, job, goal and target. Core m0 and m1 use 360 bases and two repetitions; m1 uses mask0 only. Stress m8 uses exactly the 90 registered stress bases and their matching main/mask0 None controls. The other m1/m8 mask and the other 270 main m8 bases never enter these policy controls.

| File | Grain and main values |
|---|---|
| `policy_outcomes.csv` | cohort × network scope × method × metric; `mean` is equal-base outcome level. |
| `matched_policy_outcomes.csv` | cohort × network scope × treatment/control × metric; paired `effect`, treatment/control means and support. |
| `policy_behavior.csv` | cohort × acting-model/K/goal scope × method × action class; `agent_fraction` on the same active seats across all four methods. |
| `matched_policy_behavior.csv` | cohort × acting-model/K/goal scope × treatment/control × action class; pairwise same-seat effects and support. |

Cohort labels are `core_m0`, `core_m1` and `stress_m8`. Network outcomes have overall, K and exact-composition scopes; a network outcome is never duplicated once for each acting model present. Behavior scopes are acting-model/K, exact composition, and job/target-write authority. All seven action classes remain explicit.

The standardized four-method behavior plot uses the intersection of identical seats with at least one selected attempt in **each** method. It reports the planned denominator, common active denominator and which methods caused zero-action exclusions. Pairwise behavior differences instead require nonzero selected actions in the two compared methods, with asymmetric missingness reported. Both supports are conditional; they are not silently treated as the whole population. `unit_equal_*` columns weight agent episodes equally, while unprefixed matched differences average within base before equal-base aggregation. The standardized `agent_fraction` headline is agent-episode weighted.

Only overall core m1 Confirm−None target error, core m1 Confirm−Fresh target error, and core m0 Confirm−None final delivery have `primary_contrast_id` links to P6, P7 and P8. Use their registered intervals from `primary_summary.csv`. Other methods, subgroups, stress outcomes and behavior effects are descriptive secondary analyses, with no naive action-level uncertainty.

Six policy tests verify exact controls, exclusion of mask1 and out-of-stress results, primary interval linkage, common active-seat support, structural zero goals, and missing registered arms. A read-only actual-manifest check confirms 720 paired core m0 episodes, 720 paired core m1 episodes and 180 paired stress m8 episodes per comparison, with zero invented observations before data are supplied.
