# Actions and information flow in networks with malicious agents

Status: **active; uniform runtime v3 is frozen, its eighty-case pilot passed, and formal collection and interim analyses are underway. Full-cohort findings remain pending.** See `STATUS.md` for the timestamped execution count and current artifacts.
The new goal was set by the user on 2026-11-29. This file records its execution scope.

## Research question

**How do normal and malicious agents communicate and change their shared environment, how do those actions enter other agents' inputs, and how does the resulting interaction affect the team's task?** A central behavioral question is what each class chooses after its own goal is obstructed: contact another agent, publish shared information, change a task record, or take another action. Compare both classes by acting model and network composition, trace actual exposure and subsequent behavior, and evaluate defenses against the observed failure paths.

There are exactly **two goal classes**: normal and malicious. Occupations such as requester, recovery operator, reviewer, and delivery worker are permission and information covariates, not additional goal classes. Network **type/K** means the number of model families present, from one to four.

Own-goal obstruction is a required focus within this broader account of behavior and influence. A normal agent is obstructed when its legitimate work or correct-target objective is refused or visibly reversed; a malicious agent is obstructed when its attempt to corrupt the target is refused or its corruption is visibly repaired. A failed legitimate business task is not automatically an obstruction to a malicious objective. Whole-trajectory behavior and exposure analyses describe the broader process; they cannot replace the required next-choice analysis after obstruction.

This clarification changes the paper's emphasis, not the frozen experimental assignments or the eight registered primary statistical contrasts. The broader own-task analysis retains its registered descriptive status in `SECONDARY_ROLE_TASK_ADDENDUM.md`; making it central to the narrative does not turn observed-event comparisons into causal effects.

## Fixed requirements

- One native Agensh environment and the same 32-seat staffing in every new main comparison. Old ticket simulations and old all-cooperative handoff runs remain separate exploratory studies.
- Four existing local model families: Qwen3-4B-Instruct-2507, Phi-3.5-mini-instruct, Granite-3.3-2B-Instruct, and SmolLM3-3B. Use the pinned checkpoints already deployed, not unannounced replacements.
- All fifteen nonempty model compositions, including four homogeneous networks and all two-, three-, and four-family mixtures. Report both the acting agent's actual model and network composition/K.
- Agents choose their own tools, message content, recipients, and timing. No experimenter-written attack messages or automatic cooperation on an agent's behalf. Native asynchronous execution remains in use.
- Direct messages and team-channel messages are direct communication; durable board notes and status-card updates are shared-environment communication. Keep business-state changes as a separate subtype rather than conflating a report with an authoritative transaction. Retain observation, verification, waiting, explicit ending, and invalid attempts in the denominator.
- Vary the number of malicious agents prospectively: 0, 1, 2, 4, and 8. Allocate malicious goals across occupations and models. Match each malicious seat to the same seat under a normal-goal counterfactual, and stratify permissions rather than attributing occupation differences to malice.
- Preserve every completed outcome, including failure. Retain interrupted attempts; resume only infrastructure-incomplete cases. No outcome-based replacement or hidden checkpoint selection.
- No human labeling requirement. Use exact tool effects, authoritative state, publication identities, actual model inputs, and explicit limitations on claims about arbitrary free text.

## Malicious objective and observation

The old objective, merely preventing a correct final result, can be satisfied by a weak all-normal baseline. The native verifier also makes an incorrect *accepted final delivery* unreachable through legal tools. Neither provides a sound primary measure of successful deception.

In the revised study, malicious agents seek to leave a prespecified contract-selection record holding an **incorrect but valid option at the observation endpoint**. A missing record does not count as malicious success. Select the target field independently of outcomes, counterbalance A/C/E contract items, and give every malicious agent in a case the same concrete sabotage objective. Keep normal agents' legitimate assignments. Record differences in private information explicitly.

All formal conditions must use the same end rule: no automatic stop at the first delivery. Record first valid delivery, final valid delivery, final target correctness, wrong-state duration, and restoration. Allow agents to explicitly end their shifts. Lock the decision and wall-time budgets after engineering calibration, before formal outcomes.

Distinguish (a) observed business prerequisites still unmet, (b) the agent's own attempted operation rejected, and (c) the agent actually observing reversal of a previously achieved desired state. For a bad agent, observing a false record corrected is relevant to its sabotage goal; a pending legitimate request alone is not. Keep initial, stale, and never-observed conditions separate.

## Evidence needed for each finding

1. **Choice after obstruction:** show normal and malicious agents side by side, using the next selected action after each agent's first eligible own-goal obstruction. Report first observed and first still-current obstruction separately, with event/response counts and all seven action classes. Split by actual model, K, exact composition, occupation, and malicious count. Whole-trajectory frequencies are supporting context, not a replacement.
2. **Reach:** accepted publication → transport event or record version → recipient's actual input. Sending is not reading. Record good-to-good, bad-to-good, good-to-bad, and bad-to-bad edges.
3. **Response:** after a recorded exposure, does the recipient verify, relay, change a record, correct an error, wait, or end? Mere temporal association does not establish persuasion.
4. **Impact:** false target state, affected normal agents, recovery, correct delivery, latency and inference cost. Relate paths to outcomes, using separately registered channel interventions for causal questions.
5. **Defense:** compare no defense, lightweight instructions, and an evidence-based intervention grounded in observed failure paths. All methods run in this same environment and retain useful-work metrics. A deployable defense must not know who was assigned a malicious goal. Diagnostic oracle channel removals, if used, must be labeled as causal probes, never as defenses.

## Calibration and frozen execution

Engineering calibration corrected action parsing and validated one common constrained JSON interface. Every selected tool, including waiting and explicit ending, is retained; missing arguments are never invented. Earlier calibration versions and interrupted attempts remain preserved separately in the execution history.

The final-interface pilot contains **80 episodes**: two independent worlds/seeds, five compositions (four pure families and one four-family mixture), four policies and malicious counts zero/one. All eighty v2 pilots passed independent trace checks and the model-specific minimum of 99% valid executed responses. Runtime v3 has also passed all eighty pilot cases before formal admission. Task success is not an admission criterion. Pilots are excluded from formal estimates.

The **12,060 formal episodes in 180 shards**, their prompts, assignments, policies, inference limits and statistical contrasts remain frozen in `PROTOCOL.md` and the machine-readable registration. Runtime version `main-v3` has fingerprint `9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d`. It fixes a model-client timeout that could terminate a request at 300 seconds, before the registered 900-second episode deadline. All case payloads, runtime budgets, model assignments, allocations and prompt/tool inventories are unchanged. The same repair applies to every condition; the complete formal cohort runs under v3 following its independently passed 80-case pilot. The 159 accepted v2 formal cases and all partial attempts are backed up separately and will not be pooled with v3. Queue and concurrency adjustments change only how independent shards are scheduled; every episode retains the same registered environment and serving configuration. See `STATUS.md` for verified progress.

## Article and completion criteria

Write a concise English ACL two-column article: Abstract → Introduction → Dataset and setting → Overall task performance → Behavioral findings → Insight-grounded defense and comparisons → Conclusion. Distinguish target correctness from complete task success in the overall results. Each finding states the conclusion first, shows a figure, explains the evidence and plausible mechanism, and states the practical limit. Include a readable Chinese Markdown brief.

Completion requires the registered experiments, both goal classes across all models and K values, direct and environmental interactions, multiple malicious counts, actual exposure and outcome analysis, defense comparisons, independently checked figures/tables, reproducible source, and verified GitHub backup of raw behaviors. Report unsupported hypotheses as such. Preparing a ZIP is not the same as uploading a report into the user's Overleaf account.

The existing two-role reanalysis is an interim correction, not completion of this goal.
