# Study progress

**Goal active. No completed formal findings yet.** Latest controller observation: 2026-11-30 04:48:51 UTC; controller, core analysis, raw archive and publisher jobs were confirmed running at 04:49 UTC. The cost-report job is pending its core-analysis dependency. This file is an operational summary, outside the frozen experiment and analyses.

The study asks **how normal and malicious agents' communication and record changes reach other agents, shape subsequent behavior, and affect team outcomes**. A required focus is what each class chooses after its own goal is obstructed: contact others, publish shared information, attempt a task-record change, or act otherwise. Both views separate acting model and network composition; overall action frequencies cannot replace the post-obstruction comparison.

## Current run

| Item | Verified status |
|---|---|
| Calibration | 80 of 80 accepted and independently certified; all four models passed the interface gate |
| Formal experiments | 1,591 of 12,060 accepted (13.2%); 84 of 180 shards initially submitted, with further submissions controlled by available capacity |
| Environment | Same native Agensh workflow and 32 agents in every case |
| Models and mixtures | Qwen, Phi, Granite and Smol; all 15 compositions, with 1–4 model families |
| Malicious agents | 0, 1, 2, 4 or 8 per case |
| Behavior analysis | 1,577 formal cases extracted in the latest partial pass; both goal classes, own-goal obstruction, next choice and actual downstream readers/actions; final full verification remains pending |
| Final report | Pending formal results; earlier four observations are not current findings |

The full 80-case pilot passed independent trace and interface checks. All four model families exceed 99% valid executed responses; this is an engineering check, not task success. Formal data currently cover seven of the fifteen registered model compositions. Completed cases include all five malicious counts, but the factorial comparison is incomplete. An accepted case means that its execution record passed the integrity checks; its task outcome may still be unsuccessful.

Ten shards failed before any episode began on `babel-v9-28`, where the administrator subsequently recorded a GPU-count fault and drained the node. All 667 affected cases had no attempt directories. Their complete startup evidence was copied and checked, then only the ten explained diagnostic holds were released under submission and shard locks. The unchanged controller now reports zero diagnosis shards. These cases are eligible for normal submission when capacity permits; releasing a hold does not itself allocate a GPU. Eight recovery tests and an independent evidence review passed. No accepted cases, model settings or scientific sources changed.

All conditions use runtime **v3**, frozen as `9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d`. It removes an unintended client timeout at about 300 seconds while preserving the registered 900-second episode budget. Case payloads, model assignments, prompts, tools and allocations are unchanged. The 159 accepted v2 formal cases and all interrupted attempts remain backed up separately; versions will not be pooled.

## What remains

1. Complete all 180 formal shards following the passed 80-case calibration. Retain unsuccessful task outcomes and recover infrastructure interruptions.
2. Produce the two-role, model and composition comparisons, the selected-action-to-reader analysis, and matched defense results including task cost.
3. Write the English ACL two-column paper and illustrated Chinese brief using those results. Verify figures, tables and raw-trajectory backups. An Overleaf upload is still pending account-side access; a local ZIP does not count as an upload.

The goal does not finish at calibration, a queued batch or a methods-only paper. The [plain-language brief](../../../docs/brief_report/README.md) states the question and current evidence limits. The [evidence map](paper/RESULTS_EVIDENCE_MAP.md) connects each planned conclusion to its exact data and denominators. The [scope](SCOPE.md) retains all requirements.

## Reproduction and history

- Capacity helper `11327122` is running on one CPU with no GPU. It can raise only authenticated existing main-array concurrency when submission limits would leave capacity idle. Its source SHA is `0f4f08852f8b5a5fbdbc5bdc861a7b773405babd4be0cfb308f3c9694a587416`. Twenty tests and live read-only scheduler checks passed. Resource limits and preemption still govern actual allocations.
- Controller `11326329`; calibration arrays `11326331`–`11326335`; core analysis `11326340`; environment analysis `11326341`; post-obstruction analysis `11326342`. The last two depend on completed core analysis.
- Execution and evidence: `results/agensh/network_behavior32/main-v3` → `/data/group_data/cx_group/tianshim/network_behavior32_main_v3`. Read the current controller/analysis records before quoting a newer count.
- The [full earlier execution history](STATUS_HISTORY_20261129_1904.md) is preserved unchanged, including source fingerprints, validation, version transitions, resource estimates and backup proofs. Its older job states and counts are historical.
- GitHub backup inventories are in `backups/2026-11-29-network-behavior/`. All four homogeneous groups now have their 64 accepted v3 pilot trajectories backed up and remotely rehashed, including service logs, execution evidence and the retained Granite interruption. The mixed group is also complete and remotely verified; all 80 accepted pilot trajectories are now backed up. Existing archives are remotely verified; a live run is not yet a complete backup of its future output.

## Background delivery

Raw archive worker `11332156` started at 2026-11-30 03:03:04 UTC; isolated GitHub publisher `11327596` is running. The pending archiver's time limit was reduced from two days to four hours to fit shorter scheduling windows; its advance-signal requeue and sealed-shard reuse remain enabled. The actual start is verified, not inferred from a forecast. All five pilot bundles and eleven formal bundles (shards 1, 2, 7, 8, 32, 33, 38, 61, 64, 174 and 175; 746 formal cases) passed uploads and exact-commit remote verification. The first fourteen remote proof files were downloaded again and checked at 04:32 UTC; the two new formal proof files were downloaded and checked at 04:38 UTC. These checks did not repeat the earlier large-payload downloads. The archiver covers five pilot and 180 formal shards, including every failed/interrupted attempt and serving log; the publisher adds immutable files through a separate clone. Live unfinished shards remain on group storage until their complete evidence can be sealed. New raw publications may advance beyond this timestamped summary.

Two completed Qwen shards had been preempted immediately after their last case and remained queued for a redundant retry. All 137 cases and 822 bound evidence files (10,927,354,503 bytes) were fully rehashed, exact launch registrations and frozen sources checked, and both tasks authenticated as still pending. Only tasks `11328056_1` and `11328056_2` were closed with controller-side pending-only cancellation at 04:34:32 UTC. The independent check confirmed terminal accounting, queue absence, preserved earlier interruption records and acceptance by the existing archive closure check. The next controller scan retained all completed cases, showed no diagnosis and counted 63 other live shards. Both complete raw bundles have now been published and verified; their 137 cases are included in the 746 above. The one-off verification, review and execution receipts are in `main-v3/operations/close-completed-pending-20261130T0430Z`, remotely verified as `large-engineering-evidence-14`. No frozen runner, prompts, scientific analysis or accepted results changed.

Final-analysis archive job `11332157` depends on successful completion of core/environment/post analyses; publisher `11332158` depends on that archive. Their batch scripts and dependencies were checked. They will preserve all three complete output/cache trees and actual remote hashes. This is prospective automation, not completed analysis. Paper interpretation, writing, compilation and visual review remain required after the data finish.

The first auxiliary raw archive worker `11327476` exited after sealing the four pilot groups because it incorrectly expected a formal-case shard field. Its source and failure log are preserved. The corrected helper was checked against all 185 frozen allocations and 12,140 exact launch payloads, and the replacement worker completed its first full scan. No model run or frozen scientific source changed.

The next archive worker did not recognize Slurm's exact `Job <task> not found` response after old controller records expired. The response parser now recognizes that exact form only after queue absence and terminal accounting checks. Wrong IDs, extra output and unrelated scheduler errors still defer archival. All 34 archive tests and the four real task-closure checks passed; the four previously waiting formal shards are now remotely verified.

A later durability check found that large packaging operations could outlast the worker's 300-second advance signal. The raw packager now interrupts hashing, tar streaming or verification, cleans up its compressor and returns the requeue status immediately. Independent tests interrupted a real zstd stream, verified exit75, checked that the compressor was reaped, and confirmed preserved input and no false seal. All 56 archive/final-publisher/ordinary-publisher tests passed. Only the three affected auxiliary workers were replaced. Actual cluster preemption of the new worker has not yet occurred; its submission and dependency configuration are verified.

## Writing preparation

The main report now requires both whole-trajectory behavior and the focused own-obstruction chain. Main Findings must show the two goal classes at a common K, actual communication reach, supported environment/recipient behavior, and malicious-count error and delivery results. Existing model/K, same-seat, clean-defense-cost and uncertainty requirements remain. All 69 current paper-builder tests passed. The revised introduction and methods explicitly describe the authored dataset, model seat distribution, observed-obstruction coverage, four record-update policies and reused controls. An independent review checked these against the frozen registration without reading formal outcomes. The five-page ACL two-column layout passed inspection of every page. The initial three-pass build needed another reference pass; the corrected builder settled on pass four while retaining all overflow, reference and scientific-data checks. The initial build and its source are preserved. This methods-only artifact contains no findings and is not the finished report.

A review found that latency and inference use were recorded but absent from final policy summaries. The separate [cost-reporting supplement](../../../scripts/agensh_network_behavior32_reporting/README.md) now retains all episodes, distinguishes program/business elapsed time from delivery-conditioned latency, and displays incomplete token accounting rather than treating unreturned usage as zero cost. Its 32 reporting tests and independent synthetic numerical/interface checks passed. Three watermarked synthetic chart layouts were inspected at actual ACL column width; no formal cost outcomes have been analyzed.

Cost-report job **11333095** is now `PENDING / Dependency` on `afterok:11326340`: two CPUs, 16 GiB, two hours and no GPU. Its sixteen source files, interpreter and inputs are pinned as `35f2717f3a8bf547df317120a0f26a0aef4d2970db912b7d4c64ac8c7c820bf8`. The [driver](../../../scripts/agensh_network_behavior32_operations/COST_REPORT_DRIVER.md) preserves partial attempts and validates complete report/figure outputs before writing DONE. Sixteen driver tests include actual early-start and repeated-signal recovery checks; production execution or preemption has not yet occurred. Its separate group-storage output must receive its own closed backup after completion; the existing three-analysis archive does not include it automatically.

The available plugin catalog returned no Overleaf or browser-control integration, and the November 30 document-session query returned no connected sessions. Actual Overleaf delivery remains pending; no upload is claimed.

## Measured planning estimate

The complete 80-case pilot consumed 3.657 GPU-hours, including started requeued allocations. Its timing-based formal projection is approximately 650 GPU-hours, with a heuristic 439–1,751 GPU-hour envelope. This is a planning model, not a confidence interval: two- and three-family mixtures, other worlds, and larger malicious counts are extrapolated. With 22 continuously available GPUs, the central estimate is 29.5 hours; an illustrative 70% availability and 10% interruption-loss scenario is 46.4 hours. Neither is a scheduler guarantee or a compute cap. The fixed full-pilot snapshot and assumptions are preserved in `analysis-engineering/runtime-forecast-v3-full80-20261129T210649Z`.
