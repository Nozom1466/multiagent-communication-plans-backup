# ACL two-column build and inspection

`build_paper.py` compiles existing authored components. It never writes findings or uploads a document. The wrapper uses the repository's `role_model32/acl.sty` and `acl_natbib.bst`, local pdfLaTeX/BibTeX, and Ghostscript for actual page rendering and text extraction. No one-column mode, double-column float, or scaled table is accepted.

The actual ACL column is **3.0315 inches**. Figure sources remain 3.3 inches wide, with a minimum **9-point source font**, giving at least **8.27 points** at `\columnwidth`. Final figure proof must record this minimum. Body text follows the 11-point ACL class; tables use `\small` without shrinking. The bibliography keeps the ACL style but uses ragged-right alignment to avoid stretched spaces around pinned revision notes.

Compilation runs BibTeX once and at least three LaTeX passes. If references or PDF outlines still request another pass, it continues up to five passes and records the count as `latex_passes`. Persistent rerun requests, undefined references and overfull boxes still fail the build; every pass retains its log.

## Internal methods layout

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32_v3/build_paper.py \
  --mode methods-layout \
  --out results/agensh/network_behavior32/analysis-engineering/new-paper-layout
```

This mode reads only `introduction.tex`, `dataset_setting.tex`, `appendix_methods.tex`, and `references.bib` from `experiments/agensh/network_behavior32/paper`. Every page is watermarked **METHODS ONLY — NO RESULTS**. The title and opening notice say this is an internal layout check. It contains no fabricated abstract, findings, or conclusion, and it must not be published as the project report.

The build emits a self-contained TeX source directory, `paper.pdf`, rendered `page-previews/page-*.png`, extracted text, full build logs, and `build_manifest.json` with input/output hashes, tool versions, and measured column geometry. Zero overfull boxes and resolved cross-references are required. Inspect **every** rendered page; a successful compile does not demonstrate a readable layout. Record visual acceptance separately with the exact PDF/page hashes.

The inspected engineering artifact is `results/agensh/network_behavior32/analysis-engineering/paper-layout-v2`: four pages, all two-column, with the dataset table inside one column and readable references. Its separate `visual_review.json` records the page review. This is a methods layout artifact, not the finished report.

## Static setting illustration

`paper/draw_setting.py` renders a vector design illustration to `paper/design/setting.pdf` (plus a PNG and hash manifest). It checks the registered 32-seat roster and uses exactly 31 normal-goal and one bad-goal marker for the illustrative m=1 example. Arrows show available paths, not measured frequencies; job permissions and the additional read/check, wait, and end actions remain explicit. K and the varied malicious counts appear in the caption only.

The source width is the actual **3.0315-inch ACL column**, with a minimum **8.3-point** label. The fixed `\settingillustration{caption}{label}` macro is separate from empirical `\paperfigure` panels. Both build modes verify and copy its manifest, PDF, PNG and generator; final scientific-data gates are unchanged. Re-render it using the existing matplotlib environment before rebuilding if the generator changes.

The inspected `paper-layout-v5-setting-diagram` methods-only build has five pages, including the design figure in one column on page 2. Its visual review records all five rendered pages, column geometry and label scale. This remains an internal methods layout, not a published scientific report.

The subsequent `paper-layout-v6-own-obstruction` build incorporates the revised introduction centered on the two goal classes' choices after obstruction. All five pages were inspected again; the design illustration is in the left column of page 2, with 8.3-point labels. Its own `visual_review.json` binds the PDF and every page preview. No scientific result is present in either build.

The November 30 `paper-methods-clarity-v2-20261130T0445Z` build clarifies the authored dataset, model seat counts, observed-obstruction coverage and record-update policies. Its registration table separates the four case batches and explains reused controls. All five pages were inspected in two columns; the reference layout settled on the fourth LaTeX pass. The initial three-pass failure and its source remain preserved separately. This is a methods-only draft, with no empirical findings or finished-report claim.

## Final scientific build

Final mode is intentionally unavailable until the real experiment and writing are complete. It requires:

- Complete formal figure proof: all 12,060 cases, one runtime freeze, scientific status, and unchanged source/output hashes.
- Complete behavior, primary, policy, and secondary-own-task analysis manifests.
- A separate complete own-obstruction path gallery via `--post-obstruction-figures`: all 12,060 cases, 385,920 seats and 771,840 separate first-event views. It must use the same frozen feature corpus and bind the exact action/product/actual-input links. The four support rows (two selections × two source goals) must reconcile with the existing own-task model/K analysis.
- A separate complete typed-environment gallery via `--environment-figures`: all 12,060 cases and 385,920 seats, the identical accepted feature corpus and frozen runtime as the original gallery, and full content verification rather than provisional stat reuse.
- A separate descriptive latency/inference-use gallery via `--cost-figures`, bound to the same complete core corpus and completion certificate. The cost report retains all 12,060 episodes; policy summaries use matched clean m0, attacked m1, and 90-base stress m8 cohorts. Its calculations and source/output hashes are independently checked during the final build.
- Existing, substantive, authored `abstract.tex`, `findings.tex`, `defense.tex`, and `conclusion.tex`. They are not generated or prefilled.
- Both goal classes across all four model/K panels referenced in the paper or `appendix_results.tex`.
- Whole-trajectory action panels for both goal classes at at least one **common K** in main Findings. The eight model/K panels remain required across the paper; no particular K is prescribed.
- Every generated whole-trajectory `literal_reach_normal`, `literal_reach_bad`, and `directed_literal_flow` panel in main Findings. Absent publication support does not require an invented panel.
- The main `findings.tex` itself must include actual own-task obstruction support for both goal classes and at least one supported model-specific action panel for each goal class with selected responses. An appendix-only treatment is refused. The remaining model/K panels may be in the results appendix. An explicit zero-event/no-choice main table replaces an unsupported goal panel; absence of evidence cannot silently remove a goal class.
- Authored findings or results appendix must also include environment-path support, wrong-record reach panels for each author goal with observed wrong versions, and next-action panels for each recipient goal with observed wrong-state inputs. Genuine zero support is shown as zero, without invented figures.
- Main Findings must itself contain the environment support table and, when supported, at least one whole-trajectory wrong-record reach panel, one recipient next-action panel, and one existing **recipient-model/K** correction heatmap. The heatmap can use all readers or the authorized-reader subset. Source-model reach panels and pooled response panels do not replace recipient-model evidence. Zero wrong-record inputs require no fictitious response or correction plot.
- `density_endpoint_error` and `density_strict_final` in main Findings; the complementary `density_target_correct` and `density_endpoint_missing` panels in Findings or the results appendix. Each generated `same_seat_direct` / `same_seat_shared` panel must also appear in Findings or that appendix. All referenced panels must come from the verified complete formal gallery. If no counterpart pair has selected actions on both sides, retain the recorded zero-pair support and explain non-estimability; an absent same-seat panel is not replaced by an invented effect.
- The matched m1 defense table, containing correct target, wrong legal target, missing target, and valid final delivery. It is generated from the verified figure CSVs, with identical mask0 support. The m8 table uses only the registered 90-base stress subset.
- A compact exact-choice/actual-outcome table for both goals in main Findings; detailed model/K tables can remain in the appendix. Its data come from the same first-current selected actions, not whole-trajectory totals.
- The matched clean m0 table and registered P6/P7/P8 uncertainty table in the Defense section. A lower attack error alone cannot satisfy the final evidence contract.
- `cost_core_m0` and `cost_core_m1` in main Defense; `cost_stress_m8` in Defense or the results appendix. The three `\costtable` cohorts retain conditional first-delivery timing, delivered episode/base support, and complete-token-accounting support. Tables can be in the results appendix. Failure-shortened execution and missing token usage must not become unqualified efficiency improvements.

Use the source-bound macros in authored result sections:

```latex
\paperfigure{verified_figure_id}{Authored caption.}{fig:label}
\defensetable{core_m1}{Matched m1 results; all entries are percentages.}{tab:defense}
\owntasksupport{first_current}{Observed own-task obstruction and response support.}{tab:own-task}
\environmenttable{paths}{Typed record and actual-input support.}{tab:environment}
\postobstructionsupport{paths}{Own-obstruction choices, actual readers, and their next responses.}{tab:post-obstruction}
\postactionoutcomes{summary}{Choices and actual outcomes after current own-goal obstruction.}{tab:exact-actions}
\defensetable{core_m0}{Matched clean-task outcomes and delivery.}{tab:clean-cost}
\defenseuncertainty{registered}{Registered paired defense contrasts.}{tab:defense-effects}
\paperfigure{cost_core_m1}{All-episode time and reported inference use, with delivery and usage support.}{fig:attacked-cost}
\costtable{core_m1}{Conditional first-delivery time and token-accounting coverage.}{tab:attacked-cost-support}
```

`core_m0` and `stress_m8` are the other permitted generated defense-table cohorts. For own-task support, explicitly choose `first_current` (the qualifying event still obstructs the objective when first observed) or `first_observed` (which can include stale feedback). Put the corresponding `\owntasksupport` table in **main `findings.tex`**. For at least one such main-table definition, main Findings must also contain a nonempty `own_task_<selection>_<goal>_K<K>` panel for each goal class with selected responses. Those panels must use the same event selection as the main support table. Choose any genuinely supported K; K=1 is not required. Every remaining supported K panel for that definition must appear in Findings or the appendix. The verified main table retains both goal classes and all seats, including no observed event and no selected next action. Genuine zero support needs no invented plot. Both event definitions remain available; a zero-support row is not evidence that an agent never experienced difficulty.

The post-obstruction chain is mandatory in **main `findings.tex`**, using
`\postobstructionsupport{paths}`. Its generated four-row table retains both goal
classes and both event definitions; its columns use different units: source-agent
events/choices, source-action–recipient pairs, then those pairs with a chosen
response. Readers are not independent team outcomes.

The displayed post-obstruction panels use `first_current`. Main Findings must also
include `\owntasksupport{first_current}` and a matching supported model/K choice
panel for each source goal with selected responses. Remaining supported K panels
can be in the appendix. A first-observed-only discussion cannot silently stand in
for this first-current chain.

When first-current route actions exist, main Findings must reference
`post_plot_selected_action_reach`, including actions with observed zero reach.
Actual reader inputs additionally require each supported
`post_plot_reader_next_actions_normal` / `post_plot_reader_next_actions_bad` panel.
An appendix-only reference does not pass. If there are no qualifying route actions,
the verified explicit-zero support table suffices; the build does not invent a
figure or a finding. Event/no-choice coverage and direct/shared/business route
counts are independently reconciled against the old own-task analysis. The detailed
source and recipient model/K CSVs remain hash-bound alongside the four-row table.

The `post_obstruction_figure_manifest.json` also binds the full
`post_obstruction_manifest.json`, every exact-link gzip and the once-per-case
endpoint file. Its accepted feature and registration IDs, runtime freeze,
full-content verification, source/output hashes, figure fonts, and namespaces
are checked before compilation. The `post_plot_` namespace joins the original and
`env_` pools with duplicate IDs rejected; copied PDFs use each gallery's own root.
The build manifest records both new manifest hashes and their transitive sources.
These structural checks ensure the evidence is present; researcher review is still
needed to assess what the authored findings claim. No findings are generated.

The main `\postactionoutcomes{summary}` table has two goal columns (Normal and
Malicious) and plain-English action/outcome rows, not slash-coded abbreviations
or the full model/K grid. It shows selected-action support, private message,
team chat, board note, status card, task record changed, proposal staged, task
refused, task unchanged, and other choices. All percentages share the
selected-next-action denominator; the complete seven-class choice panels stay
required. Zero selected-action support displays `--`, not invented zero preference.
Main percentages use one decimal; the compact appendix tables use whole
percentages. Exact counts remain in the bound CSV.

Include `\postactionoutcomes{normal}` and `\postactionoutcomes{bad}` in Findings or
`appendix_results.tex` for the full 16 model/K cells of each goal. Each uses
`first_current`, main m1 None/ordinary. The builder checks that all five exact
business outcomes partition task attempts and that the mutation category equals
actual changed-record actions. Idempotent and accepted-without-change actions are
combined only in the displayed unchanged column. No-op or staged actions are not
presented as record changes. No additional model run or analysis estimator is used.

Defense must include both `\defensetable{core_m0}` and
`\defenseuncertainty{registered}` in `defense.tex` itself. The three-row uncertainty
table is read from the hash-bound `primary_summary.csv`: P6 Confirm–None error,
P7 Confirm–Fresh error (both m1), and P8 Confirm–None clean final delivery (m0).
It preserves the registered 95% and family-adjusted 99.375% intervals and paired
base support. Non-estimable effects or unavailable intervals remain explicit;
the builder does not recompute estimates, fabricate precision, or infer a winner.
Authored superiority claims still require interpretation of direction, missing
targets, clean-task cost, and interval support. A prose ranking is not validated
merely because it compiles.

The separate `environment_figure_manifest.json` must bind `env_support.csv`, `env_record_reach.csv`, `env_next_actions.csv`, `env_proposals.csv`, and the exact-link evidence files `env_record_versions.csv.gz`, `env_reader_pairs.csv.gz`, `env_first_wrong_inputs.csv.gz`, and `env_proposal_events.csv.gz`. All source and output hashes are checked. It must declare the same `features_manifest` path/hash and single runtime freeze as the original figure proof. The `env_` figure namespace is merged into one verified pool, with duplicate names refused. `zero_observed_wrong_versions` is an admissible data-supported result, not a reason to invent a flow plot or exclude the condition.

The compact environment table groups Wrong counts by the actual record writer/committing actor and Read/Input/Choice counts by recipient. Read counts distinct record–reader pairs read by that goal class. Their units differ; these columns are not treated as one causal funnel. Source-author reach is separately shown in the environment reach figures. Actual input exposure and next actions remain temporal associations. Free-text message falsehood is not supplied by these typed-record labels.

Organize main Findings around **overall behavior → propagation and recipients → own-goal obstruction → malicious density and system outcomes**, followed by matched defenses. Overall normal/malicious behavior is a main research population; own-goal obstruction is a required focused analysis within that study. Use an authored `appendix_results.tex` for remaining model/K panels. All-trajectory `action_mix_*` plots do not satisfy the post-obstruction requirement, and post-obstruction panels do not substitute for the overall population. The build verifies figure references and forbids raw `\includegraphics`, so exploratory or unverified plots cannot be silently substituted. Commented-out macros do not satisfy evidence requirements. Additional scientific claims and interpretation still require researcher review; structural gates do not validate prose semantics.

The whole-trajectory communication figures measure actual literal reach by author
goal, recipient goal and channel; they do not plot a complete model-by-model
communication response analysis. `post_reader_model_K.csv` covers products of
selected post-obstruction actions, while `env_next_actions.csv` covers actual
wrong-target-record inputs. These are distinct subsets, not replacements for all
communication. The environment heatmaps provide an existing verified recipient
model/K display, retaining current/stale input and write-permission distinctions.
Do not describe exposure or a subsequent action as persuasion or a causal channel
effect. The registered `main_model_K.csv` retains malicious-count strata, and
`env_density_*` retains separate density-path support; keep those strata distinct
from the matched defense-stress subset.

Defense explanations may use the existing `policy_behavior.csv` and
`matched_policy_behavior.csv` to describe changes in counterpart agents' choices
by goal, actual model, K and job authority. Those descriptive changes are not a
causal mediation analysis. The existing clean-task-cost, uncertainty, own-task and
selected-action-path requirements remain unchanged. No result or ranking is
prefilled by this authoring order.

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32_v3/build_paper.py \
  --mode final \
  --figures /path/to/complete-scientific-figure-gallery \
  --environment-figures /path/to/complete-typed-environment-gallery \
  --post-obstruction-figures /path/to/complete-post-obstruction-gallery \
  --cost-figures /path/to/complete-latency-cost-gallery \
  --title 'The authored paper title' \
  --author 'The actual author information' \
  --out /path/to/new-final-build
```

These command-line examples do not create result sections or authorize publication. Final output remains `compiled_pending_visual_review` until its actual pages are inspected. There is no Overleaf or publishing command in this workflow.

## Tests

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python -m unittest discover \
  -s scripts/agensh_network_behavior32_v3 -p test_build_paper.py -v
```

Tests cover missing authored sections, partial/engineering/stat-only proof refusal, identical-corpus binding, environment evidence hashes, goal/model/K and own-task coverage, appendix-only own-task bypass, mismatched event selections, genuine zero support and support outside K=1, duplicate gallery names, forbidden one-column or font overrides, metadata escaping, and overfull/citation detection. Actual layout acceptance comes from the rendered PDF pages. Methods-only mode does not require any empirical gallery or any result section. The post-obstruction additions also test four-row and detailed model/K support reconciliation, exact-link provenance, three-gallery copying, source/recipient response coverage, appendix-only and mismatched-selection rejection, and genuine zero reach without fabricated figures. All 22 earlier tests remain unchanged and pass.

The current 41 checks additionally reject appendix-only exact-outcome summaries,
omitted goal/model/K tables, missing clean-task cost or registered uncertainty,
fabricated task mutations, changed primary-summary bytes and missing contrasts.
Zero-event tables and non-estimable/zero-crossing intervals remain valid evidence.
The separate two-page synthetic typography fixture uses invented counts and
worst-width intervals solely to inspect table fit; it is never a result report.

Fifteen further checks cover the broad-population requirements: appendix-only
overall behavior, nonmatching K between goals, omitted complementary endpoints,
unverified broad figures, supported communication hidden in the appendix,
environment support and receiver-model evidence, comment-only references, and
legitimate zero-publication/zero-reader cases, and absent non-estimable same-seat
panels versus generated panels that must be shown. The earlier 41 checks are retained.

## v3 execution isolation

This copied builder and its shell entrypoints execute from `scripts/agensh_network_behavior32_v3`. They require the complete v3 accepted corpus and one matching runtime freeze; v2 data and pins remain preserved. Research case IDs, sampling namespaces, rank salts, model assignments, protocol documents and the original calibration fixture provenance remain unchanged. Runtime output and job namespaces are `main-v3` and `nb32-main-v3`. Source-path/self-hash metadata changes are recorded explicitly rather than disguised as an identical source version.
