# Existing-array capacity helper

This is an external operational supplement. It changes only the concurrency ceiling of already submitted, exactly registered **main-v3** arrays. The frozen case assignments, all 180 shards, all 12,060 episodes, prompts, model serving, hardware per worker and four-hour worker limits remain unchanged. It does not change pilot arrays or submit/cancel/requeue model jobs.

## Concrete gap in the frozen controller

`main_submit.build_plan` budgets new arrays after subtracting current array throttles and other running user GPUs. It excludes every shard already present in the queue. The external watcher calls that planner and retries failed submissions after a scheduler change or 15 minutes; it has no existing-throttle adjustment branch.

The closed v2 proof `main-v2/operations/array-concurrency-rebalance-20261129T1738Z.json` records 84 study tasks in seven arrays, each at throttle one: 12 study GPU slots plus one other user GPU. The next complete 12-task array exceeded the 100-task submission limit. That left 11 GPU slots permitted by the concurrency budget but inaccessible to the new-array-only planner. Raising six existing throttles brought study commitment to 23 slots without adding submitted tasks. Those were eligible slots, not proof that Slurm could immediately provide all requested L40S devices.

The same gap occurs near the end: if every remaining shard is already queued, there are no new arrays to submit even when existing throttles leave capacity unused. The new helper fills these two cases.

## Narrow decision rule

Every cycle uses the **same `main-v3/submissions/lock`** as the frozen submitter. It never invokes that submitter while holding the lock. The helper:

1. Waits for the complete independent 80-pilot certificate. It verifies the full runtime freeze and pilot evidence once per process, then checks bound file metadata including ctime before subsequent decisions.
2. Authenticates each live main array against its successful submission ledger, exact array ID, composition, shard subset, K, user/account/QoS, exact freeze comment, worker path, host resources, partition and four-hour limit. A matching name alone is insufficient.
3. Reserves `max(actual running members, min(throttle, live members)) × K` GPU slots for each existing array. The corresponding task count is reserved against the 24 running-job limit.
4. Subtracts all other user-owned running GPU allocations from the conservative 24-GPU planning ceiling, using authenticated **total-job AllocTRES**, including submissions whose per-node GRES field is empty. Total-job counts are never multiplied by nodes. A transient missing allocation falls back conservatively to total requested GPUs, never zero. It counts **all user tasks in preempt_qos**, including pending unrelated work, against that QoS's 100 submitted-job limit. CPU jobs in preempt_qos count against its 24 running-job cap; brisket CPU jobs do not consume those QoS job limits.
5. Defers whenever a new complete registered array fits both submission room and concurrency. It also retains capacity when a new array fits submission room but needs more free GPUs. It raises an existing throttle only when all remaining eligible work is already queued, or every new complete array exceeds the observed 100-task limit.
6. Adds one eligible concurrent task at a time, with deterministic resource-based fairness. It refreshes the scheduler and diagnosis flags before every change, refuses a stale target throttle/membership, journals intent, executes the single update, and records the observed result. A changed source, identity or resource request stops the helper.

The only model-array command it can issue is:

```text
scontrol update JobId=<authenticated array> ArrayTaskThrottle=<larger value>
```

Slurm's `--oneliner` output can still contain multiline `SubmitLine` text. The parser recognizes only anchored `JobId=` record headers and rejects duplicate/conflicting records or metadata keys. For unrelated allocations, identity and TRES come only from fields before `SubmitLine`; command text cannot overwrite them. Ordinary main-array fields after `SubmitLine`, including `WorkDir`, remain available for exact worker authorization.

It never lowers a throttle, including when running count already exceeds a previously lowered ceiling. The cross-QoS 24-GPU bound is a fresh-snapshot planning bound: unrelated pending work can start afterwards and cannot safely be canceled. Slurm remains authoritative for its actual per-QoS limits. A post-update capacity race is recorded and stops further increases in that cycle, without canceling or rolling back workers. Pending jobs and insufficient four-GPU nodes are ordinary scheduling constraints; this helper does not bypass them. Increasing existing concurrency can postpone admission of a new composition until submitted work drains, but it cannot remove or reorder the registered cases within a shard. Deferring preserves eligible capacity; it cannot force the frozen submitter to choose a smaller fitting array before an earlier larger array that is rejected by the submit limit. There is no scientific-outcome-based scheduling.

## Invocation and records

Dry-run is the default. The expected runtime hash is mandatory; execution additionally requires the exact helper source SHA. Journals are restricted to `main-v3/operations/capacity/`, outside the sbatch-only submission ledgers and raw evidence.

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32_operations/capacity_helper.py \
  --expected-freeze 9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d \
  --records results/agensh/network_behavior32/main-v3/operations/capacity/dry-run
```

For a later authorized launch, `capacity_worker.sh` requests one CPU, 8 GiB and two days on brisket, with no GPU. Pass `--watch --execute --expected-source-sha256 <verified SHA>` explicitly. The wrapper's default behavior does not issue a requeue command. Optional `CAPACITY_SELF_REQUEUE=1` only requeues that CPU helper after its own USR1 shutdown; model arrays are never requeued by it. The helper finishes an in-progress update journal before its planned shutdown and exits when all 180 registered shards have controller-validated completion markers.

For compatibility with the existing accounting inventory, a dedicated helper submission must explicitly use `--job-name=nb32-main-v3-controller`, and its immutable sbatch ledger belongs at `main-v3/controller/submission-capacity-<timestamp>.json`. Mark the ledger purpose as capacity management and preserve the exact command, job ID, expected source/freeze hashes and wrapper hash. The accounting class is `study_controller`; its CPU cost remains separate from pilot/formal GPU costs. **Never write scontrol journals into `submissions/*.json`.**

No job was submitted or modified during implementation. Tests use the closed v2 underfill snapshot and simulated scheduler transitions. They cover new-array priority, QoS-specific task limits, CPU-only job limits, the running-above-throttle case, same-freeze ownership, stale target metadata, lock contention, failed updates, post-update races and forbidden journal destinations.
