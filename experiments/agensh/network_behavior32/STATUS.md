# Execution status: normal and malicious agents

Updated 2026-11-29. **Goal active. Formal results are not yet available.** This operational file is outside the immutable execution fingerprint.

**18:26 UTC update: prepare a uniform `main-v3` runtime.** A Phi model request in v2 waited 300.545 seconds and failed before the registered 900-second episode deadline. Installed Node/Undici has a 300-second default transport timeout; the service was still answering other requests. This strongly supports a client timeout, although the original error omitted its underlying cause code. The v2 study jobs were canceled for a uniform version transition, with 159 accepted formal markers and all interrupted/failed attempts retained. One allocation was still in scheduler cleanup at the 18:28 snapshot. No unrelated study or shared controller job was changed. All v2 source pins remain intact. The replacement will use one transport implementation for every model and arm, repeat the eighty-case pilot, and run the complete formal cohort under one new source freeze. V2 and v3 will not be pooled. Entries below describe the preserved v2 history unless explicitly updated.

The central question is **what normal and malicious agents choose next after their own goal is obstructed**: direct communication, shared information, environmental action, or another action. Compare both goal classes by the acting model and K, then follow their chosen actions into actual recipients and task outcomes. Whole-trajectory action frequencies cannot replace this analysis. K is the number of model families in a 32-agent network.

## Completed evidence

- Reanalyzed all 360 old opposed ticket episodes: 11,520 trajectories, 115,200 decisions and 89,793 publications. They remain in `docs/brief_report/legacy_trajectory_review_20261129.md`. The current Chinese brief at `docs/brief_report/README.md` states the actual research question and does not present the old four observations as its answer.
- Verified four actual serving checkpoints: 45 files / 26.94 GB. Certificate: `calibration_model_verification.json`.
- Seventeen real native-service scripted smoke cases passed: 17,408 inputs, zero model requests/GPU use. Coverage includes both task domains and four policies; DM/group/board/card visibility; withholding; and board deduplication. Independent state/input replay passed for all cases; six trace-corruption checks were rejected. These are engineering checks, not model behavior findings.
- Backed up 448 engineering files and independently rehashed their GitHub downloads at commit `35c4bcc`; proof is in `backups/2026-11-29-network-behavior/engineering-snapshot-01.remote-verification.json`.
- All eighty accepted `main-v2` pilot trajectories are now backed up in five closed-shard archives. Downloaded GitHub payloads and member manifests were rehashed; the coverage inventory binds all 80 DONE markers and 480 accepted evidence files to the pilot certificate. Startup failures and interrupted attempts are retained alongside the accepted traces. See `backups/2026-11-29-network-behavior/pilot-v2-complete-delivery-coverage.json`. This covers the completed pilot, not the still-running formal study.

## Earlier calibration

`calibration-v1` remains frozen at `9478668c14f3b21049755bf3e09dd488ac8e9b095d57d724fccbe7b460388b52`. Qwen, Granite, Smol and K4 completed four cases each, sixteen accepted cases total. Phi’s first partial case hit an inherited sixty-second request timeout; its 512 returned actions were valid. Preserve the partial trace/cost, rather than treating it as a voluntary ending. K4 job `11323962` completed at 15:44:47 UTC. This calibration does not replace the new eighty-case pilot.

## Prospective formal registration

- 12,060 cases; 32 agents in every case; four model families and all fifteen compositions; malicious counts 0/1/2/4/8; two nested-mask orderings and two repetitions.
- None, Advice, Fresh and Confirm share tools, environment, source information and deployment rules. Enforcement does not receive goal labels or compare candidates against hidden truth.
- Eight paired primary contrasts and exact six-template bootstrap are in `PROTOCOL.md`. Analysis retains both goal classes, actual model, K, exact composition, permissions, actual readers, observed obstruction, mutations and cancellations.
- Main manifest SHA: `455cc57bf3db701b5b9ac21fab958b2c5d95042690b471975180bc7b15c83211`; pilot: `4d5b370b4b8fc1e9a4de3253dd846f97133b76c155277a9694f666fa3710b230`.
- Agent actions are autonomous. The experimenter does not supply their message content or choose their communication channel.

## Full-interface pilot version transition

The initial `main-v1` freeze was `c14252105146542f93049b7682808055a46c770b191de913c131b65eaebe84ba`. Before formal inference, review found a validator edge case: a final-step deadline-canceled or superseded request was incorrectly rejected when the worker recorded `decision_limit`.

Only its five pilot arrays (`11324405`–`11324409`) were canceled; terminal proof is in `main-v1/version_supersession.json`. One accepted Granite pilot and all partial attempts are preserved. No completed formal result was replaced. The correction changes validation, not agent execution, menus, prompts, seeds or scientific assignments.

`main-v2` is frozen at `6ed37298ee29907bb9a1a058bb5b0b244a5af8cedea3af0eebc4ad6df09325bc`. Before freezing, 21 JavaScript, 19 runner, 26 audit (including all native integration checks) and 12 board checks passed. Its four registration files are byte-identical to v1; see `main-v2/registration_derivation.json`.

Five v2 pilot arrays were submitted: `11324540_4` (K4), `11324541_0` (Qwen), `11324542_1` (Phi), `11324543_2` (Granite), `11324544_3` (Smol). Qwen and K4 completed their sixteen cases each. At 16:31 UTC, 43 of 80 pilot markers and zero formal markers existed. Query live state before quoting current counts.

Phi and Smol failed during CUDA initialization on the same `babel-m5-32` GPU, before warm-up or any episode launch. Their logs and resolved diagnosis files are preserved. The operator resumed these startup-only failures as jobs `11324952_1` and `11324953_3`, with the affected node explicitly excluded; no scientific case was replaced. The exact underlying driver cause is unconfirmed. Installed Slurm does not honor an `SBATCH_EXCLUDE` environment variable, so the exclusion was verified using `scontrol` and a study-local `sbatch --exclude=babel-m5-32` wrapper. This changes allocation routing only.

Current controller job `11325004` replaces `11324550` and the intermediate `11324944`. It monitors completion, certifies only a complete audited pilot, and submits/replenishes the formal shards within the 24-GPU user cap. Its two-day allocation can requeue itself; no unrelated jobs are canceled or changed. Controller submission records and the startup-recovery evidence are preserved under `main-v2/controller` and `main-v2/operations`.

**All 80 pilots have now passed.** Certificate SHA-256 is `457963f95e8a692c4421e5440500b33c5aa91df6623fafc19cb723f0bd7c0414`. Independently rechecking the frozen sources, registrations, all eighty markers and their accepted evidence passed. Valid executed tool-response fractions were 100% for Qwen, Granite and Smol, and 99.9409% for Phi (12 invalid/truncated responses retained). This is an interface check, not task accuracy or a behavioral finding.

The first formal submission contains 84 of 180 shards in seven arrays, `11325713`–`11325719`. Slurm's separate **100 submitted-jobs-per-user** limit rejected the next complete array. All accepted submissions were retained. At 17:38 UTC, using the same submission lock and checking the 24-GPU ceiling, the operator increased concurrency within six existing arrays: the study committed at most 23 GPUs while one other user-owned GPU job was active. This is a concurrency setting, not a claim that 23 GPUs were running. Other jobs and queue availability can subsequently change; Slurm still enforces its user-wide limit. No case, per-worker serving resource, model, prompt, frozen source, or other user's work changed. The remaining 96 shards are replenished by the controller as capacity becomes available. The routing exclusion of `babel-m5-32` is verified on every submitted array. The original rejection remains in the operation history; it is not a research failure or a goal blocker.

At the 18:16 UTC operational snapshot, the controller had observed **107 accepted formal cases** and the independent analyzer had observed 104 at its slightly earlier poll. Both were running normally, with no diagnosis shards. An early preemption preserved its accepted case and interrupted next attempt before requeue. The first two-model workers also passed setup/routing checks: 32 seats, 16 per model, and the registered common execution settings. These are progress and configuration checks, not behavior findings.

A fixed 77-pilot resource forecast estimates about **704 GPU hours**, or 775 with an explicit 10% loss scenario. The illustrative calendar at 24 sustained slots is 29 hours ideally or 46 hours with assumed 70% effective availability; queueing, array concurrency and preemption can extend it. The broad 468–2,233 GPU-hour planning range is not a confidence interval or spending cap. Exact sources and the selected forecast are preserved in `backups/2026-11-29-network-behavior/resource-forecast-20261129T172458Z/`. No total-compute limit was imposed.

Outputs use `/data/group_data/cx_group/tianshim/network_behavior32_main_v2` through the repository’s logical results path. The personal filesystem had only 3.8 GiB free; the group filesystem had 9.6 TiB free at setup.

## Analysis and report preparation

The extractor and analyses retain both goal classes, actual model and K, exact composition, autonomous channel choices, literal readers, business-record versions, and recipients' next actions. `SECONDARY_ROLE_TASK_ADDENDUM.md` separately specifies legitimate-job obstruction for normal agents and sabotage-target obstruction for malicious agents. A malicious agent's ordinary job failure is not relabeled as obstruction of its malicious goal.

An independent statistics review checked the full registered allocation and synthetic numerical oracles, including shared controls, missing behavior support, matched policy cohorts and all eight primary contrasts. These are implementation checks, not scientific findings. Before launch, review also caught and corrected an incremental-analysis I/O scaling problem: verified unchanged caches are reused, while full content verification remains mandatory at cohort completion. Twenty controller checks, eight cache-boundary checks and twenty-two extraction checks passed; an actual accepted v2 case also passed the complete extraction-to-engineering-figure integration check.

Analysis job `11325110` was submitted at 16:37 UTC with source fingerprint `68d5613774d3f1adab9888545e42f2aa0191908fe3314bf6e7acf8830f23846b`. It writes on group storage, separates pilots and formal cases, and produces only features for incomplete formal cohorts. Final statistics and the main figure gallery require all 12,060 accepted cases. Its analysis-completion certificate does not complete the paper or the user goal.

Supplemental environment-analysis job `11325394` depends on `afterok:11325110`. Its source fingerprint is `dffe74ae8a2a0ecaec295a643041e1090ccb8e03f0a04eff272af191a3d5b824`. It follows wrong record versions into actual readers' inputs and next actions, distinguishes readers with write authority, retains separate density groups, and analyzes the exact 90-base m8 confirmation stress cohort. An independent raw-event oracle and 39 analysis/runner/builder checks passed. The original analysis source remains unchanged.

**The chosen action now has its own downstream analysis.** Post-obstruction job `11326065` was submitted at 18:15 UTC, also dependent on `afterok:11325110`, with source fingerprint `9fb1b755347f9a77dbd0f79591bcde11eaeac69c89fc4c90b4c41b34f5d7d123`. It joins each goal class's selected next action to its actual publications, changed records or proposals, then to other agents' actual inputs and next actions. No-event/no-choice seats, zero readers, rejected attempts and unchanged records remain visible. Later approvals and automatic expiry are distinguished from the original selected action. First-observed and first-current obstruction views remain separate; endpoints occur once per network case. The same model, K, composition, job-permission and goal labels remain inspectable. This is a descriptive supplement built during collection, not a new preregistered causal contrast.

All 38 focused path/figure/runner checks and independent joins against closed pilot logs passed. Three actual-pilot preview figures were checked at ACL column width; they are explicitly marked engineering previews and do not support scientific conclusions. The new job uses CPUs only, accepts only the complete 12,060-case formal corpus, and preserves interrupted attempts. It does not change any frozen experiment, prompt, model or previous analysis source.

A sealed engineering snapshot of 67 pilots found no final full-workflow delivery, despite working filing/recovery paths. It also found actual malicious wrong writes that were subsequently repaired; a correct final target is not proof that no corruption occurred. The evidence is in `docs/PILOT_FEASIBILITY_20261129.md`. These diagnostics identify a coordination floor and limit claims about end-to-end task utility; they do not establish a runtime regression or a causal prompt effect. Completed failures remain retained, and formal admission is not selected on task success.

The introduction and scope now put each goal class's post-obstruction choice first. A paper-content check requires the main Findings section itself to show own-task support and supported response panels for both goal classes; the entire answer can no longer be moved into an appendix. All 22 paper-builder checks passed. Broad action classes remain explicit: direct is DM/team chat, shared is board/card, and a task-record action is an attempt whose actual mutation is measured separately.

The builder now also requires the selected-action follow-through gallery, with exact source-model/K and reader counts reconciled to the same own-task support. Main Findings must show supported current-obstruction choice, reach (including observed zero reach), and reader-response evidence together. Thirty-two builder checks passed, including the original twenty-two. This check is runtime-version neutral and requires a single complete, consistent corpus. No result text has been invented.

ACL methods-only layout checks use the original two-column style. The latest five-page build, `paper-layout-v6-own-obstruction`, includes a static 32-agent setting illustration and the revised introduction. All five rendered pages have been visually inspected, with no overfull boxes or unresolved citations and a minimum figure label of 8.3 points. This internal document contains no results and is not the requested completed report. Final findings and figures require the actual complete formal data.

## Remaining work

1. Finish 180 formal shards; preserve interrupted attempts, recover only eligible incomplete work and retain scientific failures.
2. Complete incremental extraction, independent statistics, and figures for behavior, obstruction, information flow, mutations and defense costs by both goal classes/model/K.
3. Write the concise English ACL two-column paper and Chinese illustrated brief; back up and remotely verify all new raw trajectories and accepted analyses.

The goal does not finish at a plan, pilot, interim report or queued batch. Overleaf upload must not be claimed without an actual account-side upload; latest document-session discovery found no connected session.
