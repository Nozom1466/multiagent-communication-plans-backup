# Own-goal obstruction: research-question alignment review

> **Historical review; current implementation note added November 30, 2026.**
> The observations and source links below describe the November 29 implementation.
> The route/mutation gap in item 2 has since been addressed by the frozen v3
> [selected-action path analysis](../../../../scripts/agensh_network_behavior32_v3/POST_OBSTRUCTION_PATHS.md),
> which separates DM, group, board, card, and task actions and distinguishes actual
> mutations from staged, refused, and unchanged attempts. The
> [current paper gate](../../../../scripts/agensh_network_behavior32_v3/PAPER_BUILD.md)
> requires this evidence in the final report. Implementation is complete; formal
> data collection and conclusions are not. The current
> [scope](../SCOPE.md) and [evidence map](RESULTS_EVIDENCE_MAP.md) use the broader
> narrative order: whole-trajectory behavior, propagation and recipients,
> own-goal obstruction, malicious density and system outcomes, then defenses.
> The coverage and event-selection limits below still apply.

Read-only implementation review, November 29, 2026. This is a review of what the pipeline measures and displays, **not a finding from formal experiments**. No frozen execution or analysis source was changed. The parent is separately updating the introduction and scope to make this question central.

## Answer

The pipeline already measures **what normal and malicious agents choose immediately after an observed obstacle to their own goal**, separately by acting model and network family count, K. At initial review, the paper build gate permitted this entire question to appear only in an appendix; that gap is now closed. The seven plotted classes remain valid broad summaries, provided the report identifies their grouped routes and does not call every business-tool attempt an actual environmental mutation.

**Follow-up resolution:** after this audit, the parent authorized a change only to the unfrozen paper builder, its tests and documentation. The builder now requires the support table in main `findings.tex` and at least one actually supported panel for each goal class, using the same event selection as that table. Remaining model/K panels may appear in the appendix; a genuine zero-event/no-choice class needs no fabricated plot. The detailed DM/group/board/card and mutation distinctions below remain available in existing event/action data; this review does not add a new analysis pipeline.

## What is already implemented

| Requirement | Evidence and implementation |
|---|---|
| Each goal class's own objective | The [addendum](../SECONDARY_ROLE_TASK_ADDENDUM.md) includes normal agents' legitimate job or target refusals/reversals, while malicious agents qualify only through sabotage-target obstruction. A malicious agent's ordinary job failure is not relabeled as sabotage failure. |
| Actual observation before the response | [analysis_own_task.py](../../../../scripts/agensh_network_behavior32/analysis_own_task.py#L75) joins retained input evidence, deduplicates events at case/actor/input, and preserves exact next input/action identifiers. A reversal requires an earlier actual input showing the desired state. |
| First observed versus first current | The same module, lines 155–168, produces two separate selections for every seat. First observed may be stale; first current requires a qualifying event still applicable at its observation. |
| Model × K × goal support | `secondary_own_task_model_K.csv` contains 64 main m=1, None/ordinary cells: two selections × two goals × four models × four K. Separate composition and job/target-write-authority tables preserve task and permission support. See `BASE`/`LEVELS`, lines 19–23. |
| Denominators and missingness | `Summary.finish`, lines 191–218, reports planned/observed seats, event/no-event seats, current/stale events, selected actions, cancellations and supersessions. The seven shares divide by **selected next actions**, not all seats or all observed events. No action remains missing from that conditional fraction, rather than becoming “no communication.” |
| Figures | [render_figures.py](../../../../scripts/agensh_network_behavior32/render_figures.py#L294) produces `own_task_<first_observed|first_current>_<normal|bad>_K<1–4>` panels. Each has four model rows, conditional action shares, and support counts in its caption/source table. Unsupported panels are skipped with explicit support retained. |

The all-trajectory `action_mix_*` panels answer a different question. They must not substitute for the post-obstruction panels.

## Gaps to address in the final presentation

1. **The main Findings section was not protected at initial review; this is now fixed as described above.** [build_paper.py](../../../../scripts/agensh_network_behavior32/build_paper.py#L218) previously combined `findings.tex` and `appendix_results.tex` before checking own-task evidence. All own-task content could therefore be relegated to the appendix while the build passed. The main Findings should lead with the own-goal question, show both goal classes and explicit support, and summarize model/K differences. The appendix can hold the full panel grid. “Secondary” describes the registered inferential status; it need not mean an incidental research question.

2. **Current shares hide the requested routes.** The seven classes in [analysis_extract.py](../../../../scripts/agensh_network_behavior32/analysis_extract.py#L58) combine private messages and group posts as `direct`, and board notes and status-card updates as `shared`. `business` includes refused, staged and unchanged attempts. It does **not** mean that the environment was actually modified. The own-task aggregate tables and figures therefore cannot currently answer DM versus group, board versus card, or actual business mutation versus unsuccessful business attempt.

   A separate unfrozen descriptive output can join the existing selected seat's `(case_id, next_action_seq)` to the accepted action cache. Show DM, group, board, card, and business-tool choices; split the business attempts into actual mutations, staged, refused and unchanged outcomes. Preserve the original seven-class fractions and support. Use `actual_task_record_mutation`, `target_selection_mutation`, and `business_outcome` from action rows (extractor lines 286–300), rather than inferring state changes from tool names or text. This requires no new model inference or runtime change.

3. **Coverage has a substantive limit.** The evidence rule covers newly observed typed refusals and observed desired-to-undesired reversals. Accepted pending work, waiting for an unavailable dependency, unseen damage, and proposal expiration do not automatically qualify. B/R settlement is monotonic; the owner may be delayed without producing an eligible refusal or reversal. Thus “no observed eligible obstruction” cannot mean “the agent's task was never blocked.”

4. **First-current is event based.** The extractor emits each refusal receipt only at its first retained observation (`already_receipt`, extractor lines 346–348), and the own-task module selects among those distinct events. A repeated old receipt is not reclassified as a new current event on every later input. Describe the panel as the first *newly observed qualifying event* that is current, not a continuous detector of every later blocked state.

## Interpretation and narrative order

Lead with: **When their own goal is obstructed, do the two goal classes choose people, shared information, a task-state action, or something else—and how does that differ by model and K?** First-current panels provide the most direct description of an obstacle still present; first-observed panels supply the separate stale-feedback sensitivity view. State both denominators and any zero-support class before interpreting shares.

Then follow selected communications or record changes to actual readers, subsequent actions, and team outcomes. Defense comparisons follow those behavioral observations. These conditional role comparisons remain descriptive: different goals, jobs, permissions and event-selection opportunities can change who enters the denominator. They do not identify a causal effect of obstruction or prove that a model with no observed response is unwilling to cooperate.

At review time the paper directory contains authored methods and an introduction, but no final `findings.tex`. Consequently, no completed formal conclusion or model ranking has yet been certified by this review.
