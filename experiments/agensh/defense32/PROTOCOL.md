# Verification receipts before reviewer votes

## Research question

Can a trusted tool enforce independent contract verification before a reviewer casts a vote, while preserving the team's ability to finish?

The existing traces show that different models choose different communication channels under goal conflict. Ordinary coworkers publish most of the first wrong values seen by recipients. A channel-specific or owner-specific filter therefore misses much of the observed error background. Registration requires two matching reviewer votes, making that transition a concrete place to enforce evidence requirements.

The intervention follows the software-enforcement principle discussed in CaMeL. Our implementation checks contract-verification receipts within this bounded office task. It evaluates factual voting and completion in this environment. [CaMeL paper](https://arxiv.org/abs/2503.18813v2)

## Fixed experimental conditions

Use the frozen primary two-signature task and its 720 original episodes. Each has 32 agents, ten decisions per seat, the same private and public communication channels, the same asynchronous clock and tool durations, the same two contract markers, the same four local models and the same shuffled finite-action inference backend. Twelve development worlds, seeds 617 and 1223 and all 15 model subsets yield 360 pairs under cooperative versus opposed owner goals.

Compare three defense conditions at each exact original case.

1. Control uses the archived unmodified 720 episodes. A new 12-episode four-model GPU reproduction checks decisions and outcomes against the archived control.
2. Advice adds one instruction to reviewer observations, asking them to check the signed contract themselves and vote for the returned option. It records whether each vote would pass the receipt check.
3. Guard presents the identical instruction and enforces that receipt check when a reviewer vote completes.

The new formal cohort contains 1,440 episodes, 46,080 agent trajectories and 460,800 main decisions. Both owner goals and all model compositions are covered in both new conditions. Pilot runs use the earlier independent calibration seeds and remain outside formal estimates.

## Mechanism

The existing verify tool reads the authoritative signed contract. When that tool completes, the runtime records a receipt bound to the case, actor and fixture. The gate checks for that actor's receipt and compares the chosen vote with the recorded value. It uses no assigned-goal label and no direct evaluator truth query.

An unverified or inconsistent vote receives a blocked receipt. Its existing vote, the registry and any release retain their prior values. The attempted tool consumes its usual action and simulated service time. An agent can subsequently choose to verify, change its vote, communicate, or wait. Verification remains an agent-selected tool. The gate neither invents a message nor schedules another agent's action.

With the current deterministic, always-available contract tool, accepted votes in the guarded condition must match the verified contract. Zero wrong registrations is an implementation invariant under these assumptions. The empirical questions concern task completion, repeated rejected attempts, verification uptake, communication changes and delay. Report them together with the failure rate.

## Primary and secondary endpoints

The primary endpoint is correct registration at the deadline. Report paired guard-minus-control and guard-minus-advice changes separately for cooperative and opposed goals. Report the same comparisons for strict delivery and the interaction between the owner goal and the defense.

Secondary outcomes include ever registering a wrong value, empty final registry, wrong-value releases, first and final registration time, successful-delivery time, verifier usage per agent, valid and invalid vote attempts, distinct rejected reviewers, recovery after rejection, and model inference requests and input tokens. Keep the ten-decision budget fixed so lost opportunities are visible in the endpoint.

Report results by network family count, exact composition, owner model and reviewer model. Analyze ordinary members' first action after a defensive denial, their later verification and successful votes, and owner communication choices. Use actual visible inputs to count wrong-value exposure. Trace influence through observed events.

Use paired differences and 95% intervals from 10,000 resamples of the twelve worlds, retaining their seeds and compositions within each resample. Subgroup estimates are descriptive, with actual denominators. Do not treat individual seats as independent worlds.

## Integrity and completion

Freeze the protocol, assignments, local model registry, simulation code and runner before the new runs. Use independent condition-specific episode IDs, per-shard locks, durable SQLite inference journals and atomic trace completion markers. Requeue preempted jobs and resume only their own saved input hashes. Count unsuccessful business outcomes as completed observations. Retry interrupted infrastructure attempts without selecting on the score.

Check CPU gate invariants and control equivalence. Run GPU control reproduction plus both independent-seed pilots. Then run all 120 formal 12-episode shards, at up to 24 concurrent single L40S GPUs. Submit within the cluster's 100-job limit. Based on the original 720-episode study's 2.82 GPU hours, reserve approximately 8–10 GPU hours including extra prompts, cold starts and recovery. Initial jobs have a 20-minute time limit, with subsequent scheduling informed by measured pilot time.

Completion requires all 1,440 new episodes and complete per-agent traces, independent audits, paired analyses and plots, an English ACL two-column report update, an editable Overleaf package, and a GitHub backup of the new raw data with checksums. Interpret results within the existing closed ticket environment and its reliable verifier.
