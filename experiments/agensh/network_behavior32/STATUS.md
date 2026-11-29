# Study progress

**Goal active. No completed formal findings yet.** Latest verified check: 2026-11-29 20:48:21 UTC. This file is an operational summary, outside the frozen experiment and analyses.

The study asks **how normal and malicious agents' communication and record changes reach other agents, shape subsequent behavior, and affect team outcomes**. A required focus is what each class chooses after its own goal is obstructed: contact others, publish shared information, attempt a task-record change, or act otherwise. Both views separate acting model and network composition; overall action frequencies cannot replace the post-obstruction comparison.

## Current run

| Item | Verified status |
|---|---|
| Calibration | 68 of 80 accepted markers observed; no diagnosis shards |
| Formal experiments | 0 of 12,060 accepted; admission waits for all 80 calibration cases |
| Environment | Same native Agensh workflow and 32 agents in every case |
| Models and mixtures | Qwen, Phi, Granite and Smol; all 15 compositions, with 1–4 model families |
| Malicious agents | 0, 1, 2, 4 or 8 per case |
| Behavior analysis | Both goal classes, own-goal obstruction, next choice and actual downstream readers/actions |
| Final report | Pending formal results; earlier four observations are not current findings |

The controller and CPU analyzer are running. Five calibration arrays were submitted; all four homogeneous groups have sixteen accepted cases each. The four-model mixture has four accepted cases; after its 307-second allocation was preempted and requeued, task `11326331_4` has resumed on `babel-n9-24` and is running the remaining twelve cases. The four new accepted cases were independently rehashed against their six-file evidence bindings. Interrupted attempts and completed evidence are retained. Granite completed its last case before a preemption; after independently verifying all sixteen cases, only its redundant pending retry was canceled. Its earlier interrupted attempt and both service sessions are preserved. A completed calibration case means its execution passed trace checks, not that its agents completed the task successfully.

All conditions use runtime **v3**, frozen as `9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d`. It removes an unintended client timeout at about 300 seconds while preserving the registered 900-second episode budget. Case payloads, model assignments, prompts, tools and allocations are unchanged. The 159 accepted v2 formal cases and all interrupted attempts remain backed up separately; versions will not be pooled.

## What remains

1. Complete the 80-case calibration and all 180 formal shards. Retain unsuccessful task outcomes and recover infrastructure interruptions.
2. Produce the two-role, model and composition comparisons, the selected-action-to-reader analysis, and matched defense results including task cost.
3. Write the English ACL two-column paper and illustrated Chinese brief using those results. Verify figures, tables and raw-trajectory backups. An Overleaf upload is still pending account-side access; a local ZIP does not count as an upload.

The goal does not finish at calibration, a queued batch or a methods-only paper. The [plain-language brief](../../../docs/brief_report/README.md) states the question and current evidence limits. The [evidence map](paper/RESULTS_EVIDENCE_MAP.md) connects each planned conclusion to its exact data and denominators. The [scope](SCOPE.md) retains all requirements.

## Reproduction and history

- Capacity helper `11327122` is running on one CPU with no GPU, waiting for the full pilot certificate. It can then raise only authenticated existing main-array concurrency when submission limits would leave capacity idle. Its source SHA is `0f4f08852f8b5a5fbdbc5bdc861a7b773405babd4be0cfb308f3c9694a587416`. Twenty tests and live read-only scheduler checks passed. The auxiliary parser correction did not restart any model experiment or change frozen sources.
- Controller `11326329`; calibration arrays `11326331`–`11326335`; core analysis `11326340`; environment analysis `11326341`; post-obstruction analysis `11326342`. The last two depend on completed core analysis.
- Execution and evidence: `results/agensh/network_behavior32/main-v3` → `/data/group_data/cx_group/tianshim/network_behavior32_main_v3`. Read the current controller/analysis records before quoting a newer count.
- The [full earlier execution history](STATUS_HISTORY_20261129_1904.md) is preserved unchanged, including source fingerprints, validation, version transitions, resource estimates and backup proofs. Its older job states and counts are historical.
- GitHub backup inventories are in `backups/2026-11-29-network-behavior/`. All four homogeneous groups now have their 64 accepted v3 pilot trajectories backed up and remotely rehashed, including service logs, execution evidence and the retained Granite interruption. The mixed group is partially complete and its four accepted cases remain on group storage; this is not a complete 80-case pilot backup. Existing archives are remotely verified; a live run is not yet a complete backup of its future output.

## Background delivery

Raw archive worker `11327542` and isolated GitHub publisher `11327596` are running independently. All four closed homogeneous pilot bundles passed real uploads and exact-commit downloads. The archiver covers five pilot and 180 formal shards, including every failed/interrupted attempt and serving log; the publisher adds immutable files through a separate clone. It does not change experiment sources or the working repository.

Final-analysis archive job `11327664` depends on successful completion of core/environment/post analyses; publisher `11327665` depends on that archive. Their batch scripts and dependencies were checked. They will preserve all three complete output/cache trees and actual remote hashes. This is prospective automation, not completed analysis. Paper interpretation, writing, compilation and visual review remain required after the data finish.

The first auxiliary raw archive worker `11327476` exited after sealing the four pilot groups because it incorrectly expected a formal-case shard field. Its source and failure log are preserved. The corrected helper was checked against all 185 frozen allocations and 12,140 exact launch payloads, and the replacement worker completed its first full scan. No model run or frozen scientific source changed.
