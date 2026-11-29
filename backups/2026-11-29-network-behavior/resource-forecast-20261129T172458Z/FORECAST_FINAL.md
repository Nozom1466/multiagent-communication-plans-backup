# Formal-run resource forecast — fixed pilot cutoff

**Planning only; no compute budget or new job submission.**

This forecast uses the 77/80 independently accepted v2 pilots present at **2026-11-29T17:24:58.539228+00:00**. It does not update the cohort after that cutoff. The three then-missing cases are named in `pilot_snapshot.json`. All completed outcomes were retained, regardless of task success. Only small accepted outcome/launch/audit files were hashed and inspected; raw trajectories were not rescanned or re-audited.

## Practical estimate

For all **12,060 formal episodes**, the central workload is **704 GPU hours**, including measured episode setup and audit/preparation plus estimated serving starts. An explicit 10% allowance gives **775 GPU hours**. The broad planning scenario is **468–2,233 GPU hours**; this is a heuristic range, not a confidence interval or spending cap. K=2/K=3 mixtures, additional worlds, m=2/4/8, and publication withholding were not timed in this pilot.

The recorded `preempt_qos` ceiling is **24 GPUs and 24 jobs per user**, including unrelated jobs. User authorization has no total-compute cap, but does not override this scheduler concurrency limit. The operative calendar is therefore:

| Sustained slots | Central, ideal occupancy | Illustrative 70% effective capacity + 10% loss |
|---:|---:|---:|
| 24 | 29.3 h | 46.1 h |
| 23 | 30.6 h | 48.1 h |
| 16 | 44.0 h | 69.2 h |

The 23-slot row leaves one GPU for another user-owned task; 16 is a reduced-availability scenario. The 70% factor is an assumption, not measured availability. Queue starvation and repeated preemption can extend these times. 32/64/128-slot calendars are not operative under the recorded QoS and are omitted here. The initial unqualified hypothetical calendars in `forecast.json` are superseded by `forecast_v2.json`.

## Measured inputs

| Composition | Accepted pilots | Mean episode wall time | Mean active window | Mean per-case external preparation/audit |
|---|---:|---:|---:|---:|
| granite | 16 | 120.0 s | 117.1 s | 5.1 s |
| phi | 13 | 229.3 s | 226.9 s | 2.8 s |
| qwen | 16 | 72.6 s | 69.7 s | 4.2 s |
| qwen + phi + granite + smol | 16 | 70.3 s | 67.4 s | 4.2 s |
| smol | 16 | 43.2 s | 40.8 s | 2.3 s |

No accepted case in this snapshot reached its watchdog. Serving execution-start → ready was about **28–41 seconds**, separate from each episode. That interval excludes scheduling and pre-execution validation; it is not total allocation-start overhead. Failed starts without a ready marker and ready starts without accepted cases remain listed without invented durations.

The central GPU-hour decomposition is approximately **648 active + 20 internal episode setup + 31 external preparation/metrics/audit + 4 serving starts**. These are resident GPU occupancy estimates, not GPU utilization or FLOP measurements. The estimate uses one L40S per present model family, exactly as registered.

## Extrapolation and requeue effect

Pure-family and four-family forecasts use their own per-policy empirical means. For unmeasured two-/three-family mixtures, each family’s pure mean is scaled by its actual registered seat share; the scaling exponent is fitted to the observed K=1/K=4 endpoints separately for each policy. The lower scenario assumes ideal seat-linear scaling and observed short runs; the upper uses observed long pure-family runs without a mixing speed benefit. A further 30% loss scenario is explicit. None of these assumptions establishes a scientific effect. The pilots cover two of twelve registered worlds and only m=0/1.

| K | Formal episodes | Central case-workflow GPU h, before serving restarts |
|---:|---:|---:|
| 1 | 3216 | 111.5 |
| 2 | 4824 | 275.5 |
| 3 | 3216 | 241.5 |
| 4 | 804 | 71.4 |

The exact registered shard lists predict **all 12 homogeneous-Phi shards exceed their first four-hour allocation**: central work 4.37–5.12 h per shard. This is a forecast from measured policy times, not observed formal execution. The existing 120-second advance signal and completed-case preservation are therefore operationally necessary. Startup estimates include the minimum extra allocations; time lost in an interrupted current episode is covered only by the explicit loss scenarios.

If every formal agent-active window lasts the full 900 seconds, the workload is **6,432 GPU hours** before setup, auditing and restarts (about 268 ideal wall-clock hours at the full 24-slot ceiling). That is an active-window envelope, not an upper bound on lifetime compute: repeated interruptions remain additional work.

## Storage and provenance

Accepted evidence projects to **0.787 TB**, with observed-input scenario bounds **0.616–0.992 TB**. A 30% allowance on the high case gives **1.289 TB** for accepted and partial raw data. Model weights, analysis derivatives and archive copies are additional; a full duplicate raw backup approximately doubles the raw footprint.

`pilot_snapshot.json` contains the exact cutoff, all included pilot IDs, missing IDs, accepted-at timestamps, selected attempts, evidence sizes, original raw hashes, and independently checked small-file hashes. `forecast_v2.json` contains all 15 composition forecasts, exact 180 shard estimates, scenario assumptions and the existing QoS snapshot hash. `forecast_v2.py` reproduces the calculation using only that fixed snapshot and frozen registration. No pinned execution/analysis file, controller, or job was changed.
