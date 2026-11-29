# Outcome-free operational forecast inputs

`runtime_forecast.py` is an unfrozen planning tool outside the runtime and analysis source closures. It neither submits jobs nor changes a controller, allocation, parameter, source pin, or result. The historical v2 forecast in group storage `network_behavior32_planning/forecast-20261129T172458Z` remains unchanged.

The new tool deliberately separates collecting measurements from forecasting the formal cohort. Default forecasting requires all 80 registered pilots. A caller can explicitly acknowledge a fixed partial cutoff, but the calculation still refuses any missing composition × policy timing cell or missing allocation-to-ready startup composition. In particular, no K=4 measurements means no whole-cohort extrapolation. Missing cases are shown; fast completed cases are not assumed representative of incomplete slow cases.

## Capture one cutoff

From the repository, use the paper Python environment:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/runtime_forecast.py snapshot \
  --version results/agensh/network_behavior32/main-v3 \
  --out /data/group_data/cx_group/tianshim/network_behavior32_planning/NEW_UNIQUE_DIRECTORY
```

Preserve the logical `main-v3` path when selecting the version; that name identifies the submission-ledger cohort despite the group-storage symlink. Every output directory must be new. A saved `selection_cutoff.json` and complete closed scheduler query outputs can be reused with `--resume-input DIRECTORY`; this retains the original marker listing and cutoff and issues no new scheduler queries. It checks unchanged registration/helper hashes and the exact original query commands/output hashes. The snapshot records any such continuation explicitly.

The snapshot contains all 20 composition × policy support cells, exact included and missing case IDs, 32-seat registered composition, runtime freeze, and source hashes. Small accepted metadata files are verified against DONE before operational fields are read. The collector exports only timing, hardware, request accounting and serving metrics; no state, scores, publication contents or business outcomes enter the calculation. Large raw trace hashes are retained from DONE without another trace scan or audit. Closed failed tasks are retained under the same acceptance rule as all other tasks.

The timing definitions match the original pilot calculation:

- Internal setup: `episode_deadline_ms / 1000 − registered_episode_seconds`.
- Active interval through final cleanup: `outcome.elapsed − internal_setup`. This may slightly exceed the nominal 900-second active deadline and is not clipped.
- External preparation/metrics/audit: `DONE.accepted_at − launch.began − outcome.elapsed`.
- Serving startup is measured both from execution start and from the matching Slurm allocation start to its ready marker. A missing ready marker is not zero startup and is not assigned a fabricated completion time.

## Actual resource accounting

The collector reuses the tested accounting parser. It obtains job IDs exclusively from this study's immutable submission ledgers, selects the requested version, and runs `sacct -D --allocations --array`. The `-D` flag preserves previous allocations after requeues. Generic and typed GPU TRES are counted once. Allocation elapsed seconds multiplied by allocated GPUs include startup, failed attempts, requeues and currently running occupancy to the accounting-query time. These are allocation hours, not device utilization or FLOPs. Requested four-hour ceilings remain separate from measured elapsed cost.

The pilot cutoff and scheduler-query timestamps are separate and both retained. Submit-to-start intervals include possible dependencies, holds and scheduler delay; they are not claimed to isolate priority waiting. A requeue record is not proof of a particular preemption cause. Unattributed time is not automatically called waste.

The current `preempt_qos` limit must verify as 24 GPUs and 24 jobs per user. An accompanying user queue snapshot counts other user-owned running/configuring/completing jobs. Its remaining-slot figure is a point-in-time scenario, not promised availability. No total-compute cap is imposed.

Per-model token and queue observations come from exact selected Prometheus counters in accepted serving snapshots. Prompt and generation token deltas measure server work, potentially including aborted requests and cache effects; they are not substituted for client-reported token usage. Missing counters/resets remain null. Histogram buckets are excluded. Queue-time sums overlap across concurrent requests and are never added to wall time or GPU hours.

## Explicit forecast after sufficient support

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/runtime_forecast.py forecast \
  --snapshot /PATH/TO/pilot_snapshot.json \
  --out /PATH/TO/NEW_FORECAST.json
```

This verifies the bound registration and exact allocation-plan coverage of all 12,060 cases. It reuses the historical per-policy homogeneous/K=4 timing means. For unmeasured K=2/3, active time is the maximum across resident families of the homogeneous mean multiplied by the registered seat share raised to the K=1/K=4 fitted exponent, clipped to [0,1]. Observed minimum/maximum scenarios use ideal linear scaling/no mixing benefit. These are heuristic scenarios, not confidence intervals. The pilot still does not measure all worlds, bad-agent densities, or publication interventions.

Two engineering corrections to the older calculation are explicit: each startup consumes part of its four-hour allocation (`usable = 14400 − 120 − startup`), and the shard critical-path lower bound includes all estimated starts. This remains a minimum-allocation approximation: indivisible interrupted episodes, retry loss, scheduling and packing can add time. The nominal 900-second active-window envelope excludes setup, cleanup, auditing and repeated attempts. It is not a lifetime compute ceiling.

Actual already-consumed allocation hours and projected future formal hours are separate objects; they are never added without identifying which stages remain. Calendar scenarios use only slots within the actual 24-GPU ceiling, including a scenario adjusted for other observed jobs, and clearly assumed 70% effective capacity/10% loss. They do not promise completion within a calendar deadline.

## Validation

The focused CPU tests cover canceled-request accounting, exclusion of scientific fields, deadline cleanup above 900 seconds, exact counters and reset handling, shared generic/typed GPU resources, explicit partial-support refusal, missing startup refusal, complete allocation coverage, startup consumption and the calendar critical path. No model inference is needed.
