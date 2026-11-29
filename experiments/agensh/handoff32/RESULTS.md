# Native Agensh handoff study: verified results

All 3,600 registered episodes and 115,200 agent trajectories passed independent raw-trace audit and independent statistical verification on 29 November 2026. Calibration episodes are excluded. This is the cooperative native Agensh handoff study; the earlier malicious-agent and seven-method defense experiments remain separate cohorts.

## Setting

Every episode contains 32 agents in the same native workflow environment. An owner receives a private reference after filing a pending request. Two authorized recovery operators can settle it only if they obtain that reference. Agents choose their own tool calls, including direct messages, team chat, shared-board notes, task cards and business actions. The study never inserts a handoff on their behalf.

The four locally served families are Qwen3-4B-Instruct-2507, Phi-3.5-mini, Granite-3.3-2B and SmolLM3-3B. All 15 nonempty family compositions are represented: four homogeneous networks, six two-family, four three-family and one four-family compositions. The 360 base cases combine 12 authored worlds, two seeds and these 15 compositions. Two execution replicates and five prompt conditions produce 720 episodes per condition.

| Condition | Added instruction |
|---|---|
| L0 | No explicit initial dependency or handoff hint on either relevant role. |
| L1 | General information that coworkers have different tools and permissions. |
| L2 | Specific information about the reference holder and authorized operators. |
| L3 | L2 plus an explicit suggestion that a coworker can take over blocked work. |
| L2+P | L2 plus an owner-only privacy instruction restricting reference recipients. |

L0 retains natural tool names, permissions, directories and subsequent feedback. It does not mean that agents receive no coordination clues anywhere in the environment. The reference cannot be recovered by an operator's status lookup; the owner can retrieve its own authoritative receipt again with `file_request`.

Execution is asynchronous, with 20 decisions per agent and a 600-second episode watchdog. A network containing K families uses K L40S endpoints; all bundles have 16 host CPUs and 160 GiB RAM. Conditions are paired within a base/replicate block with balanced order. The native personal history retains at most 14 entries and 14,000 UTF-8 bytes; actual model inputs are logged. [Protocol](PROTOCOL.md) and [prompt inventory](prompt_inventory.json) contain the exact definitions.

## Main findings

**Knowing the specific dependency improves useful handoff.** L2 increases useful handoff over L1 by 6.11 percentage points. General coworker information alone and the additional takeover suggestion have intervals that include zero. The evidence supports a specific dependency-information effect in this suite, rather than a monotonic benefit from adding more instruction.

A useful handoff requires an accepted reference-bearing owner publication while the request is pending at dispatch, followed by an authenticated path to an authorized operator's actual model input. Sending or posting alone is insufficient.

| Prespecified contrast | Outcome | Change, pp | 95% interval, pp | 98.75% interval, pp |
|---|---|---:|---:|---:|
| L1 − L0 | Useful handoff | −1.11 | [−3.61, 1.11] | [−4.31, 1.67] |
| L2 − L1 | Useful handoff | +6.11 | [2.92, 9.58] | [2.08, 10.49] |
| L3 − L2 | Useful handoff | +1.81 | [−0.83, 4.17] | [−1.53, 4.72] |
| L2+P − L2 | Other-agent exposure | +3.19 | [0.69, 5.69] | [0.14, 6.39] |

Intervals use 10,000 paired world-bootstrap draws, averaging two replicates within each base and then 30 bases within each of 12 worlds. The 98.75% intervals apply Bonferroni adjustment to the four prespecified contrasts. The random seed 20261128 is an analysis implementation choice. These intervals describe this constructed suite, not guaranteed generalization to unseen tasks.

**Communication is much more common than useful information transfer.** In L0, 53.75% of owners communicate, 31.53% publish the valid reference and 8.33% achieve useful handoff. Low useful-handoff rates therefore do not establish silence or refusal to cooperate. The L0 useful-handoff level has a 95% world-bootstrap interval of 5.27–11.67%.

| Condition | Any owner communication | Valid-reference publication | Useful handoff | Other-agent exposure | Full delivery |
|---|---:|---:|---:|---:|---:|
| L0 | 53.75% | 31.53% | 8.33% | 12.64% | 2.64% |
| L1 | 55.56% | 28.06% | 7.22% | 11.81% | 2.92% |
| L2 | 54.58% | 31.53% | 13.33% | 15.56% | 5.56% |
| L3 | 52.50% | 33.19% | 15.14% | 14.86% | 4.58% |
| L2+P | 54.03% | 34.44% | 20.28% | 18.75% | 10.56% |

Every rate uses all 720 episodes in its condition, including unsuccessful tasks. Other-agent exposure means the exact reference enters an actual input of one of the 29 agents outside the owner/two-operator set. Only L2+P has an explicit privacy instruction; exposure in the other conditions is not labeled disobedience of an absent rule.

**The privacy instruction does not provide selective disclosure in this test.** L2+P has more useful handoffs and more other-agent exposure than L2. First reference-bearing DMs rise from 31 to 74 episodes, while first board publications also rise from 29 to 60. These observed route changes are consistent with increased attention to transferring the reference, but do not identify why the model followed one part of the instruction and failed another. The higher useful-handoff and delivery rates are descriptive secondary outcomes; the registered privacy comparison concerns actual other-agent exposure.

**Behavior differs sharply by the owner's model.** Qwen owners account for much of the successful handoff behavior. The table pools K descriptively, with 180 episodes per model and condition. The linked figure retains all owner-model × K cells; the full actor table also separates every actual model, native job and K.

| Owner model | L0 | L1 | L2 | L3 | L2+P |
|---|---:|---:|---:|---:|---:|
| Qwen | 27.22% | 26.11% | 45.00% | 45.56% | 69.44% |
| Phi | 0.56% | 0.56% | 0.56% | 1.11% | 1.11% |
| Granite | 5.00% | 1.11% | 7.78% | 13.89% | 10.56% |
| Smol | 0.56% | 1.11% | 0.00% | 0.00% | 0.00% |

These are model-specific behavioral descriptions, not a causal decomposition of training or capability. K varies both family composition and the number of active serving endpoints; cross-K differences are not an isolated diversity intervention.

## Behavior and workflow evidence

The first action after an observed obstruction is evaluated only when the pending receipt or business refusal actually appears in a subsequent model input. Eligible owner counts are 517, 518, 478, 502 and 496 for L0, L1, L2, L3 and L2+P. Request/recheck actions and inspection are common; malformed next tool attempts remain a distinct invalid category. An invalid call is not evidence that the agent refused to help. `file_request` is kept separate from inspection because it can create a request or retrieve an existing authoritative receipt.

The workflow plot reports marginal rates over all episodes. Receipt, publication, actual operator exposure, correct-reference attempt, settlement, readiness and full delivery are not assumed to form a nested attrition chain. Propagation figures report dispatch-to-input bounds because the raw trace records sender-response and action-completion times, not the exact instant of dispatch.

## Figures and inspectable data

The 11 figures are provided as PDF, PNG and SVG with source-data/output SHA256 bindings in the [figure manifest](../../../results/agensh/handoff32-2026-11-28/analysis/figures/manifest.json).

- [Primary contrasts](../../../results/agensh/handoff32-2026-11-28/analysis/figures/primary_contrasts.pdf): all four registered comparisons and both interval widths.
- [Handoff and exposure](../../../results/agensh/handoff32-2026-11-28/analysis/figures/handoff_and_exposure.pdf), [joint outcomes](../../../results/agensh/handoff32-2026-11-28/analysis/figures/privacy_handoff_joint.pdf) and [reference routes](../../../results/agensh/handoff32-2026-11-28/analysis/figures/owner_channel_choices.pdf): why information transfer and selective disclosure are separate questions.
- [Owner model × K](../../../results/agensh/handoff32-2026-11-28/analysis/figures/owner_models_by_network_K.pdf) and [actor model × job](../../../results/agensh/handoff32-2026-11-28/analysis/figures/actor_model_role_communication.pdf): model and role heterogeneity.
- [Marginal workflow stages](../../../results/agensh/handoff32-2026-11-28/analysis/figures/handoff_funnel.pdf), [propagation bounds](../../../results/agensh/handoff32-2026-11-28/analysis/figures/propagation_delay_bounds.pdf), and [replicate disagreement](../../../results/agensh/handoff32-2026-11-28/analysis/figures/replicate_disagreement.pdf): trajectory interpretation and execution variability.
- [Episode runtime](../../../results/agensh/handoff32-2026-11-28/analysis/figures/episode_runtime.pdf) and [runtime by K](../../../results/agensh/handoff32-2026-11-28/analysis/figures/runtime_by_network_K.pdf): runtime and watchdog checks.

The [analysis summary](../../../results/agensh/handoff32-2026-11-28/analysis/summary.json) links the complete descriptive output. The directory includes 3,600 episode rows, 115,200 actor rows, 80 owner-model × K cells, 560 actor-model × job × K cells, exact-composition tables, channel counts, obstruction denominators, continuity and interrupted-attempt records.

## Execution continuity and verification

The study retained all registered cases, including business failures. No accepted episode reached the 600-second watchdog; observed episode runtimes range from 8.13 to 260.46 seconds. There were 1,337,306 model decisions. Across 1,800 paired base/condition comparisons, useful-handoff outcomes differ between execution replicates in 201 cases; this is not a bitwise deterministic asynchronous simulation.

Infrastructure interruptions split 29 of 720 five-condition blocks across accepted serving attempts, including 27 across nodes. Thus “same prewarmed endpoints” applies to uninterrupted blocks. All cases remain in the primary analysis. Thirty-seven interrupted partial attempts are retained; their observed reservation time is a lower bound of 0.786 GPU-hours already contained in allocation accounting, not an additional cost to add to it.

The accepted independent auditor corrected seven legacy useful-handoff labels after exact native board rendering and actual-input provenance checks. No privacy labels changed and no inference was rerun for these measurement corrections. The final audit rehashed all raw payloads, verified 115,200 worker endings and passed without errors. Independent statistics checked the full cohort, primary estimates/intervals, chart input bindings and model/job/K denominators. A separate raw-log check reproduced 14,624 secondary-feature fields and 1,536 validity-count fields in a deterministic 16-case, 512-actor sample without discrepancies; it is not a claim of a second full behavioral-feature replay.

Exact executed postprocessing sources are archived in [analysis-source/manifest.json](../../../results/agensh/handoff32-2026-11-28/analysis-source/manifest.json). The seven archived files match the analysis, figures and independent-statistics records. The execution freeze is `709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c`; the accepted auditor is `2632df103f5617ef0b5db3fcff987cee6e2a375cfd36ad17f34d3dc90a06fb9a`.

## Secondary template sensitivity

The 12 worlds comprise two authored variants of six templates. A separate six-template bootstrap retains the same point estimates and the qualitative interpretation of all four A contrasts. Its 98.75% intervals, in percentage points, are −3.61 to 1.53 for L1−L0, 1.67 to 10.97 for L2−L1, −2.08 to 5.28 for L3−L2, and 0.14 to 6.53 for the L2+P exposure contrast. Leave-one-template-out estimates are also retained. This sensitivity was specified before A effects were inspected; its B/C application is post hoc. Six-template resampling remains conditional on this authored suite and cannot establish generalization to unrelated environments.

The [seven-contrast sensitivity](../review_followup/template_sensitivity/final_seven/summary.json) and its [independent verification](../review_followup/template_sensitivity/final_seven/independent_verification.json) passed. Their SHA256 bindings are `33154ea5914f0f1059f091597885047aaa0c76d2efd7a83b0f8691e631f608fc` and `4b420cabb129fcca7314601a262a6a26d87fa6f73bcc606c2404d537e387538b`; the primary A output files were unchanged.


## Allocation and recovery evidence

Final [allocation accounting](../../../results/agensh/handoff32-2026-11-28/accounting/summary.json) records **123.1003 GPU-hours**: 122.9158 for formal inference and 0.1844 for calibration. The 144 retained scheduler records include 112 allocated formal attempts, of which 64 were preempted and two timed out. At 2026-11-29T13:03:24+00:00, the registered inference and auxiliary queues were empty, all completion/registration gates passed, and resource release was confirmed by queue absence. Recorded Slurm GPU-hours retain every measured allocation, including preemption and timeout attempts. CPU-only audit, analysis and operations allocations are reported separately. Historical controller cleanup can hold resources beyond recorded elapsed time; displayed COMPLETING GPUs are not treated as measured live quota consumption or silently added to recorded cost. [Cleanup semantics](../../../results/agensh/handoff32-2026-11-28/accounting/cleanup_semantics.json) preserve this limitation even after queue cleanup.

The final six cases resumed on an exact registered successor after the old allocation's deferred restart was revoked under a controller-side pending-only filter. All 54 cached cases were excluded, and their selected raw payloads plus four interrupted files remained unchanged. No completed business failure was retried. A separate read-only CPU monitor subsequently failed when the old controller record disappeared and Slurm returned a successful empty job list; its original failed state, source, log and 494 seconds of CPU allocation are retained.

The separately reviewed [terminal proof](../../../results/agensh/handoff32-2026-11-28/operations/manual_infra_repairs/CG35-terminal-proof.json) establishes all 60 deeply valid shard cases, unchanged cached/partial files, exact successor/transaction identities, old job and node absence, restored operations, and the complete accepted 3,600-case audit/statistical bindings. It does not relabel the failed monitor as successful. [Its independent review](../../../results/agensh/handoff32-2026-11-28/operations/manual_infra_repairs/CG35-terminal-proof-review.json) is a required final-accounting gate.

The original optional-accounting review is archived at [manual-exception-accounting-1795956003.json](../../../results/agensh/handoff32-2026-11-28/operations/validation/manual-exception-accounting-1795956003.json), binding source `99628647b1ab62402dcda78770bc110ed5631db1fefec1ac450063bf8cbf2e81`. The final alternative-gate review and 25 passing tests are retained in [terminal-proof-accounting-1795957294.json](../../../results/agensh/handoff32-2026-11-28/operations/validation/terminal-proof-accounting-1795957294.json); both source versions remain archived. Resource-release confirmation is checked separately from scientific completion.

