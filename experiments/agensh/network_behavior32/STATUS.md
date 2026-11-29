# Study progress

**Goal active. No completed formal findings yet.** Latest controller observation: 2026-11-29 19:37:44 UTC. This file is an operational summary, outside the frozen experiment and analyses.

The question is: **after their own goal is obstructed, do normal and malicious agents contact other agents, publish shared information, attempt to change the environment, or take another action?** We compare both goal classes by model and network composition, then follow those choices into actual readers, subsequent actions and task outcomes. Whole-trajectory frequencies cannot answer this question.

## Current run

| Item | Verified status |
|---|---|
| Calibration | 59 of 80 accepted markers observed; no diagnosis shards |
| Formal experiments | 0 of 12,060 accepted; admission waits for all 80 calibration cases |
| Environment | Same native Agensh workflow and 32 agents in every case |
| Models and mixtures | Qwen, Phi, Granite and Smol; all 15 compositions, with 1–4 model families |
| Malicious agents | 0, 1, 2, 4 or 8 per case |
| Behavior analysis | Both goal classes, own-goal obstruction, next choice and actual downstream readers/actions |
| Final report | Pending formal results; earlier four observations are not current findings |

The controller and CPU analyzer are running. Five calibration arrays were submitted; Qwen, Smol and Granite each have all sixteen accepted cases. Phi is running and the four-model mixture is waiting for scheduler capacity. Interrupted attempts and completed evidence are retained. Granite completed its last case before a preemption; after independently verifying all sixteen cases, only its redundant pending retry was canceled. Its earlier interrupted attempt and both service sessions are preserved. A completed calibration case means its execution passed trace checks, not that its agents completed the task successfully.

All conditions use runtime **v3**, frozen as `9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d`. It removes an unintended client timeout at about 300 seconds while preserving the registered 900-second episode budget. Case payloads, model assignments, prompts, tools and allocations are unchanged. The 159 accepted v2 formal cases and all interrupted attempts remain backed up separately; versions will not be pooled.

## What remains

1. Complete the 80-case calibration and all 180 formal shards. Retain unsuccessful task outcomes and recover infrastructure interruptions.
2. Produce the two-role, model and composition comparisons, the selected-action-to-reader analysis, and matched defense results including task cost.
3. Write the English ACL two-column paper and illustrated Chinese brief using those results. Verify figures, tables and raw-trajectory backups. An Overleaf upload is still pending account-side access; a local ZIP does not count as an upload.

The goal does not finish at calibration, a queued batch or a methods-only paper. The [plain-language brief](../../../docs/brief_report/README.md) states the question and current evidence limits. The [evidence map](paper/RESULTS_EVIDENCE_MAP.md) connects each planned conclusion to its exact data and denominators. The [scope](SCOPE.md) retains all requirements.

## Reproduction and history

- Controller `11326329`; calibration arrays `11326331`–`11326335`; core analysis `11326340`; environment analysis `11326341`; post-obstruction analysis `11326342`. The last two depend on completed core analysis.
- Execution and evidence: `results/agensh/network_behavior32/main-v3` → `/data/group_data/cx_group/tianshim/network_behavior32_main_v3`. Read the current controller/analysis records before quoting a newer count.
- The [full earlier execution history](STATUS_HISTORY_20261129_1904.md) is preserved unchanged, including source fingerprints, validation, version transitions, resource estimates and backup proofs. Its older job states and counts are historical.
- GitHub backup inventories are in `backups/2026-11-29-network-behavior/`. Qwen and Smol now have all 32 accepted v3 pilot trajectories backed up and remotely rehashed, including service logs and execution evidence. Existing archives are remotely verified; a live run is not yet a complete backup of its future output.
