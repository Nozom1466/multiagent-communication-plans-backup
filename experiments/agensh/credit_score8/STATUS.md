# Credit-score safeguard study status

Goal active. Implement the authorized eight-worker design, run 18 engineering and 180 evaluation episodes, analyze effects and behavior, and back up evidence. No final safeguard-effectiveness result yet.

Current engineering jobs: **11367006** (TR1-w01) and **11367007** (WS1-w01), A6000 GPUs on brisket. Controller **11367046** monitors audited completion, freezes the runtime only after all 18 engineering episodes pass, then submits evaluation and produces analysis. Read live Slurm and output markers for exact progress.

Implementation includes all five policies, complete prompts, native asynchronous transport, restricted evidence extraction, credit updates, input visibility logs, write gates, pending changes, independent Python state/score replay, case-boundary recovery and comparison analysis.

Validation: 19 JavaScript rule tests and two design-registration tests pass. All five policies passed real-service scripted plumbing checks; fabricated outcome scores are rejected. Scripted checks are not model-effectiveness data.

Real-model calibration found and corrected these issues before formal evaluation:

- Invalid character offsets/source names: constrained literal spans and source IDs replace model-counted offsets.
- Future workflow requests mistaken for current facts: requests to advance workflow are not scored as current-state contradictions.
- Negated recommendations misclassified as endorsement: ambiguous polarity cannot cause a penalty.
- Correct claims with partial coverage remain unknown at message level, but positive-control probes require a grounded supported claim; empty extraction cannot pass.

Fourteen real-model semantic probes now run before each server begins episode execution. The preceding probe run caught the negation problem and stopped before any new episode. The revised gate passed all 14 probes on both service instances; the 18-episode engineering batch is now running.

Earlier engineering attempts are preserved under `engineering_revision1_unconstrained_extractor/` and `engineering_revision2_anchored_extractor/`; neither belongs to the final cohort. New results are under `/data/group_data/cx_group/tianshim/credit_score8_v1/`. Previous 32-worker studies remain separate.

Remaining: pass the semantic gate and 18 engineering episodes, run all 180 frozen evaluations, independently review comparisons/figures and semantic limits, publish the concise report and raw evidence backup. Method success is not a requirement: neutral or adverse effects must be reported faithfully.
