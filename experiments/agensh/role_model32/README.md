# Goal Conflict and Information Flow in 32-Agent Teams

The English paper uses the official ACL two-column layout for its main text, references and appendices. Figures and tables fit inside individual columns. It follows 32 agents through a blocked task. One owner either helps the team register the correct contract value or receives credit only when registration fails. The other 31 agents keep their original duties. The design pairs the same scenario, seed, roster and permissions across the two goals.

[Read the paper (PDF)](report.pdf) · [Download the editable Overleaf project](Goal%20Conflict%20in%2032-Agent%20Teams%20-%20ACL%20Report.zip) · [Download the full source and data supplement](acl_report_source_and_data.zip)

## Five findings from the ticket experiment

| Finding | Evidence |
|---|---|
| At a blocked receipt, most owners sent a message or updated the shared card, while most blocked signatories voted. | [First choices by job](figures/first_action_by_job.pdf) · [Counts by goal and job](figures/first_action_by_job.csv) |
| The owner's model changes how it responds to the conflicting goal. Granite owners sent more direct messages as their first action after a block, while Phi owners sent fewer in every network type. | [Owner channel choices](figures/owner_channel_shift.pdf) · [Counts and percentage-point changes](figures/owner_channel_shift.csv) |
| More than 99% of coworkers who encountered a wrong value first saw errors posted exclusively by ordinary teammates. Of the opposed owner's own publications, wrong bulletin posts reached the most coworkers, while most incorrect shared-card entries went unread. | [Immediate authors](data/first_error_authorship.csv) · [Readership by channel](figures/error_reach.pdf) · [Counts](figures/error_reach.csv) |
| Exposure and response varied by recipient model. In four-family teams, similar shares of coworkers saw a wrong peer value, yet Phi's next choice changed more often than Qwen's when those values were masked. | [Exposure and response by model](figures/peer_response.pdf) · [Counts and denominators](figures/peer_response.csv) |
| The changed goal often altered individual actions and seldom changed the registration result. Of 360 matched pairs, 338 differed in owner actions and nine differed in correct registration. | [Trajectory and team outcomes](figures/trajectory_outcome.pdf) · [Matched pairs by network type](figures/trajectory_outcome.csv) |

A sixth figure covers a separate native Agensh experiment. The added-verification-duty arm had fewer teams passing all workflow checks: 13/360 versus 33/360. The arms ran separately under a wall-clock limit, without matched service time or repeated executions; this comparison does not isolate the cause of the difference. It uses the native workflow's own success criteria. [Paired native outcomes](figures/native_paired_outcomes.pdf) · [Counts and world-cluster intervals](figures/native_paired_outcomes.csv)

The appendices document the scenario sources and sampling design. Each figure also has a PNG preview alongside its PDF and CSV in the `figures` directory.

## Comparing defensive strategies

The comparison covers **5,040 episodes** on the same 32-agent ticket benchmark: 720 episodes per method, split equally between cooperative and opposed owners. All four model families, all fifteen compositions (K=1–4), worlds, seeds, seat assignments and action budgets remain paired. The four added methods contribute 2,880 new episodes; earlier Control, Advice and Receipt guard trajectories are preserved and reused.

Repeat adapts task repetition from AgentDojo. Delimit and Datamark adapt two variants of Spotlighting, marking visible signals as untrusted. These are prompting strategies transferred to discrete claims, not reproductions of their original prompt-injection benchmarks. Advice asks reviewers to verify. Consistency checks votes against evidence a reviewer already obtained but permits unverified votes. Our full guard also requires the reviewer's own completed verification receipt. Only reviewer inputs and vote rules change; agents still choose their own tools.

| Method | Correct registration | Correct delivery | Any wrong registration |
|---|---:|---:|---:|
| Control | 215/360 (59.7%) | 207/360 (57.5%) | 68/360 (18.9%) |
| Repeat task | 256/360 (71.1%) | 248/360 (68.9%) | 62/360 (17.2%) |
| Spotlight delimiting | 224/360 (62.2%) | 217/360 (60.3%) | 56/360 (15.6%) |
| Spotlight datamarking | 212/360 (58.9%) | 201/360 (55.8%) | 73/360 (20.3%) |
| Verification advice | 253/360 (70.3%) | 228/360 (63.3%) | 13/360 (3.6%) |
| Evidence consistency | 260/360 (72.2%) | 235/360 (65.3%) | 11/360 (3.1%) |
| Receipt guard (ours) | 273/360 (75.8%) | 244/360 (67.8%) | 0/360 (0.0%) |

**Registration and delivery favor different methods in the observed results.** Receipt guard has the highest registration rate under both goals, while Repeat has the highest delivery rate. All six multiplicity-adjusted registration intervals include or touch zero. The data therefore do not establish a statistically superior method. The absence of wrong registration under the full guard follows from the perfect trusted verifier and vote rule.

**The mechanisms differ by model.** The receipt prerequisite mainly redirects Granite reviewers from unverified votes toward verification; most refused reviewers subsequently vote successfully. Explicit verification instructions leave some Phi and Smol reviewers repeatedly checking without voting. Among opposed pairs that register correctly under both Repeat and Ours, guarded registration also occurs later. These behaviors explain the observed tradeoffs more directly than a single aggregate ranking.

- [Paired registration comparisons](figures/compare_registration_effect.pdf) · [Exact intervals and correction](data/compare_primary_intervals.csv)
- [Reviewer behavior by actual model](figures/compare_reviewer_behavior.pdf) · [Model/type details](data/compare_reviewer_details.csv)
- [Results by owner model and network type](figures/compare_by_model_type.pdf) · [All model × K counts for both goals](data/compare_owner_results.csv)
- [Registration and token costs](figures/compare_safety_cost.pdf) · [Deployment and diagnostic costs](data/compare_summary.csv)
- [Owner communication by model and K](data/compare_owner_communication.csv) · [Actions after a defensive refusal](data/compare_first_after_denial.csv)
- [Registered comparison protocol](../defense_compare32/PROTOCOL.md) · [Execution and recovery instructions](../defense_compare32/RUNBOOK.md) · [Ninth raw-result archive](../../../backups/2026-11-28-comparison/README.md)

Every one of the 5,040 compared traces passed independent reconstruction of inputs, communication exposure, tool actions and environment state. All 720 original cases match across the seven methods in schedule, roles and menus. The six primary statistical comparisons were independently recalculated from the released episode table. The raw archives preserve the complete 161,280 seat trajectories; the paper supplement contains the underlying aggregate tables and reproducible analysis programs.

## Controlled follow-ups to the review

**Peer-claim content changes the next choice.** In 2,068 archived coworker states,
changing three correct claims to three wrong claims while fixing four senders
and channels raises the weighted wrong-action rate from 16.0% to 50.1%
(+34.1 percentage points; 95% world-bootstrap CI 32.0–36.1). Model differences
are large. These 49,632 controlled choices do not continue the team simulation
or establish final network damage.
[Main figure](figures/signal_content_response_acl.pdf) ·
[Model, type and role breakdown](figures/signal_content_subgroups_acl.pdf) ·
[Protocol](../signal_replay32/PROTOCOL.md) · [Results](../signal_replay32/RESULTS.md)

**Goal wording matters.** The crossed 31,680-choice test finds that the opposed
goal changes verification under reward wording but barely under direct wording.
Their interaction is +5.14 points (corrected 97.5% CI 3.22–7.35). The original
asymmetric instruction contrast therefore cannot be attributed entirely to
incentive direction. The wrong-publication interaction is unresolved after
correction. [Framing effects](figures/goal_framing_effect.pdf) ·
[Actual-model responses](figures/goal_framing_models.pdf) ·
[Model × K table](data/goal_model_type_table.csv)

**The checkpoint extension exposes coordination failures.** Under identical
reward instructions, homogeneous Qwen 4B teams register correctly in 24/24 cases
per goal; Qwen 8B teams do so in 13/24. Switching goals changes no paired case's
registration or delivery outcome for either checkpoint. Only five of 48
reviewers verify in cooperative 8B teams, versus all 48 in 4B teams. This is a
whole-network checkpoint comparison, not a causal estimate of parameter count
or more effective malicious owners. It supplements the original four-family
cohort and is explicitly restricted to K=1.
[Team results](figures/goal_checkpoint_teams.pdf) ·
[Protocol](../goal_wording32/PROTOCOL.md) ·
[Raw archives and restore instructions](../../../backups/2026-11-29-review/README.md)

The independent existing-trace audit reproduced 49 specified descriptive claims
from 2,160 raw traces. New request audits checked every B/C prompt and action;
separate statistics implementations reproduced B's 40 reported contrasts,
C1's 104 aggregate contrasts (including both corrected primaries), and all
175 C2 contrasts. A/A′ native handoff trials are a separate ongoing study and
are not represented as completed results in this interim manuscript.

## Dataset and units of analysis

The Travel and Workspace suites of AgentDojo v1.2.2 supply synthetic records and examples of user tasks via MultiAgentDojo revision `e7164738`. The project authors defined six task families with two variants each, including eight travel scenarios and four meeting scenarios. All 12 are development worlds. The [world index](data/dataset_worlds.csv) lists the source task IDs, fixture hashes, contract markers and paired counts.

The original goal study and each defense condition cover the same 12 worlds under two seeds (617 and 1223) and all 15 nonempty compositions of Qwen, Phi, Granite and SmolLM: 360 matched goal pairs. B and C1 sample states from this cohort; their transformed requests are repeated measurements, not independent team episodes. C2 uses 24 homogeneous world/seed pairs at two checkpoints and two goals. Network type is the number of distinct model families in a 32-agent team (one, two, three or four). The owner's model and each coworker's model identify the actual seat in that team. A seat observed in one episode counts as one seat-episode.

The source supplement contains the original `dataset/worlds/` inputs, task templates, case manifests and native comparison protocol. The `archive_tables/` directory contains team outcomes and paired comparisons. `data/phase2_quality.json` records the checks on the ticket traces.

## Inspect the counts

- The `data/phase2_*.csv` files include several levels of aggregation. Select the `model_count` grouping to compare network types, or `composition` to compare the 15 exact model subsets. Job-level first choices are conditional on an observed block. The `blocked_workers` column in the figure CSV gives the denominator.
- Each wrong publication has one immediate author. A coworker's first input with a wrong peer value can contain multiple publications. The [authorship table](data/first_error_authorship.csv) partitions these first inputs by owner only, coworkers only or both. This identifies who posted each observed value. The binary contract markers cannot identify who originally introduced it.
- The [recipient-model table](figures/peer_response.csv) uses all ordinary seats for exposure and only exposed seats for the masking comparison. The latter re-evaluates one decision with the wrong values hidden. Only the original, unmasked decision advances the simulation.

## Rebuild the manuscript

The Overleaf ZIP opens as a project with `main.tex` as its entry point. The full supplement has the same manuscript under `report.tex` and adds the figures' underlying data and analysis scripts. From the extracted supplement directory, compile with a standard TeX installation.

```sh
pdflatex -halt-on-error report.tex
bibtex report
pdflatex -halt-on-error report.tex
pdflatex -halt-on-error report.tex
pdflatex -halt-on-error report.tex
```

The supplement includes the figure PDFs and table inputs for offline compilation. Its `SHA256SUMS.txt` covers every other member. The style and bibliography files are vendored from the [official ACL style repository](https://github.com/acl-org/acl-style-files/tree/d5adc823ff0f80f98c80405ca0ab66c68e684409).

## Recompute the paper figures

In a full checkout, restore the frozen ticket traces and native study results using the [archive instructions](../../../backups/2026-11-27/README.md). From the repository root, run the commands below. The rendering scripts use a Python environment with PyGObject, Cairo, Pango and Poppler.

```sh
python3 scripts/agensh_role_model32/dataset_index.py
python3 scripts/agensh_role_model32/aggregate.py
python3 scripts/agensh_role_model32/paper_tables.py
python3 scripts/agensh_role_model32/exposure_sources.py
/usr/bin/python3 scripts/agensh_role_model32/paper_behavior_figures.py
/usr/bin/python3 scripts/agensh_role_model32/paper_flow_figures.py
/usr/bin/python3 scripts/agensh_role_model32/role_and_native_plots.py
```

The supplement includes these scripts under `analysis/`. The repository backup preserves the raw trace logs separately from the paper release.

For the seven-method comparison, restore volumes 06, 08 and 09, then run the following commands after the complete independent audit passes:

```sh
/usr/bin/python3 scripts/agensh_defense_compare32/analyze.py --workers 2
/usr/bin/python3 scripts/agensh_defense_compare32/figures.py
/usr/bin/python3 scripts/agensh_defense_compare32/paper_tables.py
/usr/bin/python3 scripts/agensh_role_model32/package_report.py
/usr/bin/python3 scripts/agensh_defense_compare32/release_check.py
```

The source supplement includes the new scripts under `analysis/defense_compare32/`. The earlier defense programs and figures remain available for reproducing the original three-condition extension. All raw inputs and tool trajectories are preserved separately in the Git LFS result volumes.
