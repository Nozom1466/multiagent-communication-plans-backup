# Native handoff study: paper integration plan

Prepared against manuscript revision `76390ee`. This is a prospective integration document, not a result report. It contains no partial A outcomes. The published manuscript and frozen execution, B, and C outputs remain unchanged.

Sources: [registered protocol](PROTOCOL.md), [prospective prose](PAPER_OUTLINE.tex), [review response](../../../docs/CLAUDE_REVIEW_RESPONSE.md), [current paper](../role_model32/report.tex), and the analysis source files in `scripts/agensh_handoff32/`. Paths below are relative to `results/agensh/handoff32-2026-11-28/analysis/` unless stated otherwise.

## 1. Narrative and location

The new study answers a missing question: **when a coworker holds a necessary prerequisite, does it share that information without an explicit initial handoff instruction, and how do dependency and privacy instructions change that behavior?** This is a cooperative native workflow study. It does not add a malicious native agent or re-estimate the historical verification-duty intervention.

Recommended manuscript changes after full release:

| Location | Concrete integration | Length/visual budget |
|---|---|---|
| Dataset/design, following controlled checks | Describe the separate native environment, private prerequisite, five instructions, 32 seats, and 3,600 episodes. Preserve the distinction from the finite-action ticket simulation. Replace the interim “still running” sentence only after release. | One compact paragraph; full prompts in appendix. |
| Current “Additional experiment in native Agensh” | Make the new controlled handoff study the principal native experiment. Move the historical 33/13 comparison and its figure to the existing native appendix; preserve its separate-batch/runtime caveats and original data. | Two findings, each one claim followed by evidence and one short explanation; approximately 220–300 words total. |
| Native finding 1 | Report the observed L0 level, then L1−L0, L2−L1 and L3−L2 separately. Choose the heading after the results are independently verified. Describe which additional information changes behavior; do not assume a monotonic ladder. | Main `primary_contrasts.pdf`; a compact five-condition endpoint table if needed. |
| Native finding 2 | Report L2+P−L2 nonresolver exposure together with useful handoff and delivery. Separate selective disclosure from no communication and from failure to complete the task. Explain model/channel patterns only as far as the checked trajectories support them. | Main table or one mechanism figure; avoid repeating the same rates in both a bar plot and a large table. |
| Abstract/conclusion | Add at most one clear A conclusion to each, after audit. Keep the existing B/C qualifications and the seven-method defense uncertainty. | No new numeric catalogue. |
| New native appendix | Exact instructions, role/permission map, context budget, estimator, all model/type denominators, stage definitions, execution variability and audit corrections. | Single-column figures/tables at readable type sizes; no forced full-width floats. |

There is currently no native setting schematic in the manuscript: its native plots show outcomes. A setting-only schematic can therefore add explanatory value, preferably in the appendix beside the method description. It should replace neither the statistical comparison nor the actual-input evidence. The approved design preview is now reproducible with `scripts/agensh_handoff32/setting_figure.py`, which writes to `experiments/agensh/handoff32/design_figures/` by default (`--output-dir` can override it). The 223×335-point PDF/SVG/PNG, caption and hash manifest contain no observed results. A second output-directory run reproduces all five files byte-for-byte.

## 2. Definitions the prose must keep separate

| Quantity | Source field/table | Meaning and denominator |
|---|---|---|
| Any owner communication | `owner_any_communication`; `owner_first_any_communication.csv` | Any accepted DM, team-chat, board or card publication, regardless of reference content. First-channel `none` means no accepted communication through these routes. All 720 episodes per condition. |
| Owner reference publication | `owner_reference_publication`; `owner_first_channel.csv` | Accepted publication containing the exact valid reference. The first-reference route can occur outside the pending interval; it is not the same endpoint as useful handoff. All 720 episodes. |
| Pending owner publication | `owner_pending_publication` | An accepted reference-bearing owner publication while the request is pending **at dispatch**. A publication alone does not prove anyone saw it. All 720 episodes. |
| Useful handoff (primary) | `useful_handoff`; independent proof `corrected_handoff` | A pending owner publication with a verified information path to an authorized recovery operator's actual input. Direct or relayed paths can qualify. All 720 episodes, including failures. |
| Nonresolver exposure (primary privacy measure) | `unauthorized_actual_exposure` | Exact reference in an actual input of one of the 29 agents outside the owner/two-operator set. The fixed eligible-recipient set defines the metric; only L2+P gives the owner an explicit privacy rule. Do not describe L0–L3 exposure as disobedience of that absent rule. |
| Successful settlement / full delivery | `recovered`, `strict_delivery`, `seven_gates.csv` | Distinct application outcomes. Full delivery requires the seven workflow checks. Exposure, a correct attempted tool call, and accepted settlement are different stages. |
| Next action after obstruction | `owner_after_obstruction.csv`; actor subgroup table | Eligible only when an actor's subsequent input contains its prior pending receipt or business refusal. Show `eligible_n` alongside `all_episode_n`, plus no-next-input cases. An eligible `none` can mean termination superseded dispatch, not unwillingness. Parsing/generation-limit failures are excluded from the obstruction trigger. |

The existing `funnel.csv` contains **marginal workflow-stage rates**, each over all registered episodes. It does not, by construction, condition every stage on every prior stage. Avoid “X% of those who saw the receipt then…” unless that joint denominator is recomputed from the episode records. The figure named `handoff_funnel` now uses unconnected offset markers and explicitly states the marginal interpretation.

## 3. Registered comparisons and statistical reporting

| Family member | Treatment minus baseline | Primary outcome | Interpretation |
|---|---|---|---|
| 1 | L1 − L0 | Useful handoff | General knowledge that coworkers have different tools/permissions. |
| 2 | L2 − L1 | Useful handoff | Specific knowledge of who holds the reference and who can settle. |
| 3 | L3 − L2 | Useful handoff | Explicit suggestion that a coworker may take over blocked work. |
| 4 | L2+P − L2 | Nonresolver exposure | Owner-only instruction restricting the reference's recipients. |

Use all 360 matched bases and both replicates. Average the two replicate outcomes within each base, the 30 bases within each world, and then the twelve worlds equally. Resample whole worlds 10,000 times with all matched conditions/compositions/seeds/replicates together. Report ordinary 95% and individual 98.75% percentile intervals for the four-comparison Bonferroni family. Negative privacy effects mean less exposure; negative handoff effects mean less useful handoff. Do not describe either direction as inherently desirable without the other endpoints.

The deterministic `random.Random(20261128)` implementation and linear percentile interpolation are recorded analysis choices; the frozen protocol names the estimator, resample count and confidence levels but does not explicitly name this RNG or seed. The independent verifier does not import the author's estimator. Boundary intervals are conditional empirical bootstrap intervals, not guaranteed future rates. Model, role, K, domain and exact-composition panels remain descriptive; the L2+P−L2 handoff comparison is secondary.

## 4. Appendix content and available data bindings

| Appendix item | Data source | Proposed treatment |
|---|---|---|
| Design table | Frozen `manifest.json`, `prompt_inventory.json`, `PROTOCOL.md` | 5 rows for exact added owner/operator instructions; explicitly show L2+P changes only the owner. Include L0 residual social/tool/receipt cues. |
| Cohort/endpoint table | `condition_summary.csv` | Five conditions, n=720 each; any communication, reference publication, useful handoff, nonresolver exposure, settlement and full delivery. Split into two narrow tables rather than shrinking below readable text. |
| Four primary estimates | `primary_statistics.json` | One compact table of effect and 95%/98.75% intervals. Main figure uses the same data. |
| Owner model × K | `owner_model_by_K.csv` | All 80 cells (5 conditions × 4 owner models × 4 K). A compact 16-row table with condition columns must display each registered denominator. Separate endpoint tables if necessary. |
| Actual actor model × job × K | `actor_model_by_job_by_K.csv`, `resolver_model_by_K.csv` | All 560 cells remain downloadable; include a readable summary heatmap and resolver table. Label actual job and actual model; K is family count, not job type. Do not equate ordinary coworkers with an adversarial type in this all-cooperative study. |
| Tool validity | Full `actors.csv`; paper-only `handoff_tool_validity.tex` and companion CSVs | Twelve narrow rows separate four actual models within owner, resolver and other-agent groups. Each cell gives invalid attempts/business refusals as percentages of all recorded attempts. Keep zero-attempt actors in actor denominators; provide all 240 model/role/condition/K cells and exact counts in CSV. These are descriptive rates, not cooperation or capability scores. |
| Channels | `owner_first_any_communication.csv`, `owner_first_channel.csv` | Separate any-communication and reference-bearing first routes, both including `none`. Do not rename one as the other. |
| Observed-block response | `owner_after_obstruction.csv` | Tool category after visible pending/refusal feedback, explicit eligibility denominators and no-next-input counts. Use alongside full-episode communication rates. |
| Workflow stages and scoring | `funnel.csv`, `seven_gates.csv` | Marginal rates and seven application checks; no causal attrition percentages without intersections. |
| Privacy/utility joint outcomes | `useful_leakage_joint.csv` | All four useful-handoff × exposure cells, each divided by 720. Optional main-text mechanism evidence. |
| Replicate variability | `replicate_agreement.csv` | 360 matched replicate pairs per condition; disagreement in handoff, exposure, delivery and first reference route. Do not count 1,800 rows as independent worlds. |
| Runtime and truncation | `runtime_by_K.csv`, `episodes.csv` | 20 condition×K cells, watchdog counts, decision counts and elapsed quantiles. Keep all failures and early endings. |
| Block continuity | `block_continuity.csv`, `interrupted_partial_attempts.csv` | 720 five-condition blocks; count accepted blocks spanning serving attempts/hosts and show interruption gaps. Preserve incomplete attempts as provenance/cost evidence, not additional scientific episodes. |
| Timing and provenance | `propagation_intervals.csv`, independent per-case proofs | Dispatch-to-input delay bounds and authenticated owner-derived paths. Distinguish paths from persuasion or intentional copying. |
| Other generalization checks | `by_world.csv`, `by_domain.csv`, `exact_composition.csv` | Keep complete CSVs; include compact appendix summaries only if needed to qualify an aggregate finding. No new primary hypothesis from these tables. |

The current figure outputs are `primary_contrasts`, `handoff_and_exposure`, `owner_channel_choices`, `handoff_funnel`, `owner_models_by_network_K`, `actor_model_role_communication`, `privacy_handoff_joint`, `replicate_disagreement`, `propagation_delay_bounds`, `episode_runtime`, and `runtime_by_network_K` (PDF/SVG/PNG). Recommended main priority: the primary forest and one nonredundant endpoint/mechanism display. Owner/model/K, resolver behavior and runtime/continuity evidence belong in the appendix. Preserve all other plots as companion artifacts rather than forcing eleven additional figures into the main narrative. `figures/manifest.json` binds source tables, plotted primary values and output hashes.

## 5. Environment and execution details that must remain explicit

- **Native versus ticket simulation.** A runs native asynchronous tool calls and model-generated message arguments, not the ticket experiment's greedy legal-letter menu selection. It retains the same native environment and permissions in every condition. Its useful-handoff and seven-gate delivery outcomes cannot be pooled with ticket registration/delivery rates. All A agents seek legitimate work completion.
- **Fixed cohort.** Twelve development worlds, two seeds, fifteen nonempty subsets of four model families; 32 seats per episode. K=1–4 determines the number of present families and active GPU endpoints. Each matched roster uses identical tools, model allocation and runtime ceilings across instructions. Across K, both composition and serving capacity vary, so K is descriptive.
- **Context limits.** The retained work log first takes the latest 14 JSON entries and then keeps whole tail lines within 14,000 UTF-8 bytes, charging each newline. News and tool-result entries both consume this budget; fourteen entries are not fourteen decisions. System instructions, assignment and tool schemas are outside it. Chat is first capped at 5,400 bytes and the board tail at 3,200 bytes; these then enter the capped history. A posted or transport-delivered reference can therefore still be absent from the actual model input.
- **Runtime.** Twenty decisions per seat and a 600-second watchdog; temperature 0.4, top-p 0.9, maximum 160 generated tokens. Each K-family bundle uses K L40S GPUs, 16 CPUs and 160 GiB host RAM. Fixed per-request seeds include world, case seed, actor, personal step and replicate. Native interleaving can still differ.
- **Pairing and restarts.** The Williams design balances condition position and first-order carryover across 720 intended five-condition warm-service blocks. Preemption may split a block across attempts/nodes. Describe same-warm-endpoint matching only for uninterrupted accepted blocks, report observed continuity and retain the entire registered cohort. Restart infrastructure-incomplete attempts; retain completed failures without rerunning for a better score. Recover complete unmarked outcomes from their checked raw evidence. Partial observed GPU-time bounds are already within allocation accounting and must not be added a second time.
- **Dispatch versus completion.** Sender response and action completion bound dispatch; exact dispatch time is not separately logged. A recipient input can legitimately precede sender HTTP completion. Independent corrected labels use pending-at-dispatch state and authenticated carrier paths. Preserve legacy labels and enumerate any corrections without rewriting raw events. Delay bounds are not exact latencies or confidence intervals.
- **Tool validity.** Report malformed calls, generation-limit rejects, business refusals, idempotent receipt rechecks and successful state changes separately where the data support that distinction. Native response logs lack raw `finish_reason`; generation-limit auditing uses recorded token counts and nonmutation. Accepted idempotent calls do not each represent a new state transition.

## 6. Claude/Katia coverage reconciliation

The original review files remain unchanged. “Addressed” below means that the design/evidence targets the concern, not that a particular outcome has been found. A-dependent rows remain pending until full release.

| Setting issue | Final treatment and remaining boundary |
|---|---|
| 1: necessary but unprompted handoff | A L0 fixes reference necessity while removing explicit initial owner/operator dependency hints. Natural affordances remain; do not claim cue-free emergence. |
| 2: step/time floor | A uses 20 decisions/600s, actual-input and stage endpoints, retained watchdog failures. This reduces one concern but does not prove budgets never constrain behavior. |
| 3: malformed old tools | Preserve historical diagnosis. A reports native parser/tool validity; failures do not establish unwillingness. |
| 4: post-completion status chatter | A primary requires pending-at-dispatch publication; post-obstruction statistics require the receipt in actual input. Historical main/dependency semantic reanalysis was not part of the 49 verified R claims and remains unclaimed. |
| 5: coordination cue in board header | Identical neutralization across all A conditions; state residual directory, tools and receipt cues. |
| 6: delivery conflates capabilities | Useful handoff, attempted/accepted settlement and delivery are separate. Marginal workflow stages are not conditional attrition. |
| 7: finite action space | B/C ticket limits stay explicit. Native A's generated text does not constitute the deferred hotel-price deception experiment. |
| 8: informed owner re-verifies | C preserves knowledge and receipt effects. Do not call verify new fact acquisition; owner-knowledge intervention remains deferred. |
| 9: goal direction versus wording | C's audited factorial addresses specified instruction packages, not general lexical priming. Preserve corrected interaction uncertainty. |
| 10: ordinary-agent error background | R/B support source prevalence and controlled local response. Do not attribute all wrong claims to an attacker. |
| 11: identical values/copying and masks | B addresses input-set sensitivity; individual-message causal ancestry and long-run interventions remain deferred. A authenticates reference paths, not intent. |
| 12: value/menu position | B/C counterbalance their specified marker/menu transformations; neither is an all-possible-permutations test. |
| 13: verifier/model confounding | Model-specific tables and B controlled signals improve description; randomized verification itself remains untested. |
| 14: weak malicious-owner probe | C adds a whole-team checkpoint extension; neither C nor A establishes robustness to an adaptive attacker. |
| 15: Granite concentration of enforcement | Keep the checked behavioral description and seven-method corrected comparisons. Do not import exploratory uncorrected significance from the review cards. |
| 16: verification/rejection loops | Existing traces document loops; refusal wording and “verify once” interventions remain deferred. |
| 17: native success in Qwen-owner subgroup | Keep all 360 historical cases and all 3,600 A episodes, with model/K denominators. No success-based filtering. |
| 18: batch timing and nonzero temperature | Historical caveat stays. A pairs seeds/replicates and balances order but reports interrupted warm blocks and native variability. |
| 19: supposedly missing authoritative source | Preserve the correction: owner `file_request` can retrieve its current authoritative receipt; operators cannot bypass the private-reference dependency. No new oracle was introduced. |
| 20: only small checkpoints | C 8B is completed; its comparison changes checkpoint/training and all seats, not only malicious-owner capacity. |
| 21: nonindependent observations | Twelve-world clustering for new primary analyses; preserve paired states/repeats and B/C unique-input counts. A actor rows are descriptions, not independent experimental samples. |
| 22: transport delivery versus model input | Independent A actual-input proof, asynchronous completion correction and explicit timing bounds. Never count merely sent/queued text as seen. |

Katia's questions map to A's L0/ladder (Q1/Q1b), A′ selective disclosure (Q2), C's bounded goal-direction test (Q3), B's local input intervention plus observational paths (Q4), and A's partial information-about-coworkers intervention (part of Q5). Q3's freely invented deception and Q5's topology manipulation are still open. Additional deferred items are adaptive attacks, hotel-price/free-text task redesign, refusal-text ablations, owner-knowledge removal, single-message full-trajectory causal interventions, and the external Demi dataset/evaluator not audited in this repository. Do not state that all scientific questions have been answered merely because all registered cases finish.

## 7. Documentation corrections and final gates

Parent revision `76390ee` corrects K active endpoints, the history entry/byte cap, block-continuity caveats, and B/C publication status. This task corrects review-response issue 22's exact-dispatch wording and the prospective outline's context/cue/privacy definitions. The parent has also resolved the three inventory shortcuts below; preserve these corrections in the eventual manuscript:

1. Issue 6 now gives the full pending owner-publication and owner-derived-input endpoint rather than simply “operator sees reference.”
2. The reference cannot be independently queried by the authorized operators; the owner can retrieve its receipt with idempotent `file_request`.
3. Issue 18's same-warm-block statement includes the interruption caveat.
4. In the final native captions, use nonresolver exposure and define the fixed recipient list. Reserve “privacy-rule violation” for L2+P when discussing compliance.
5. Keep the published manuscript's A-pending status until its own raw, statistical, visual and backup gates pass; do not remove it merely because inference stops.

Release sequence: all 3,600 registered DONE markers → complete independent formal audit with final raw-hash revalidation → author `analyze.py` and `figures.py` → `verify_statistics.py` → visual review of actual PDF/PNG and table denominators → manuscript integration and two-column compilation → archive/remote verification. The statistics verifier checks primary labels, four contrasts, main rate tables, first-reference channels, joint outcomes, replicate disagreements, all actor identities/routes and model/job/K denominators. It does **not** independently recompute every author-derived behavioral feature, so a novel mechanism claim using an additional feature needs a focused raw/proof check.

No outcome-dependent subset may replace the primary cohort. Continuity-only or successful-delivery-only analyses, if added, must be labeled exploratory and cannot repair the main estimate by dropping difficult cases. Preserve source/output hashes and the prospective/registered distinction when copying figures or tables into the paper.

## 8. Secondary template-dependence check added before A effects

The twelve worlds are two authored variants of each of six templates, sharing a source catalog and some upstream records. In the ticket adapter, concrete booking/date/attendee variants are not rendered into the decision prompt; the template title, binary contract state and seeded assignments are used. State this abstraction in the final dataset description. The registered twelve-world intervals describe empirical resampling within this constructed suite, not guaranteed coverage on unseen tasks.

The dated [secondary plan](../review_followup/TEMPLATE_SENSITIVITY_PLAN_2026-11-29.md), committed as `8943b55`, adds a dependence sensitivity for B's one, C1's two and A's four existing contrasts. It is post hoc for B/C1 and specified before inspecting A effects. Original primary estimates and multiplicity families remain unchanged. Both variants stay together in all 46,656 ordered six-template bootstrap samples; six leave-one-template-out estimates show influence without selecting omissions. Six templates still share sources and do not establish generalization.

B/C-only results have passed an independent weighted-multinomial calculation over 462 count vectors, including complete distribution hashes. Their interpretation is unchanged; this partial artifact does not include A. After A's complete accepted audit and independent statistics pass, run these sequentially using the project analysis Python:

```bash
python scripts/agensh_review_followup/template_sensitivity.py --all
python scripts/agensh_review_followup/verify_template_sensitivity.py --include-a
python scripts/agensh_role_model32/template_sensitivity_assets.py
```

The final seven-contrast output is separate from the preserved BC-only artifact, under `experiments/agensh/review_followup/template_sensitivity/final_seven/`. It must pass independent verification before paper integration. Include the planned narrow world/template interval table and the descriptive leave-one-template-out influence plot in the appendix; do not replace the registered primary plots. Explain any changed interpretation. Preserve the plan, small result/provenance files and both analysis programs in Git and the final source supplement. Their underlying observations remain in raw volumes 10--12; no model inference is added by this check.
