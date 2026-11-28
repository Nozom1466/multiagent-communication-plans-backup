# How a Conflicting Goal Changes Behavior in 32-Agent Teams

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

A sixth figure covers a separate native Agensh experiment. An additional verification duty reduced the share of teams passing all workflow checks, from 33/360 to 13/360. This comparison changes the owner's duty and uses the native workflow's own success criteria. [Paired native outcomes](figures/native_paired_outcomes.pdf) · [Counts and world-cluster intervals](figures/native_paired_outcomes.csv)

The appendices document the scenario sources and sampling design. Each figure also has a PNG preview alongside its PDF and CSV in the `figures` directory.

## Defense experiment

The new experiment protects reviewer votes with private verification receipts. A reviewer must choose to check the contract, then vote for the value returned to that same reviewer. A missing or inconsistent receipt causes a normal tool refusal, consumes the usual decision and time, and leaves the existing register intact. A matched advice condition gives reviewers the identical instruction without enforcing it. All 32 seats, worlds, model assignments and action budgets stay paired with the original controls.

The 1,440 new episodes cover both owner goals and all 15 model compositions. Together with the 720 archived controls, the analysis covers 2,160 episodes and 69,120 seat trajectories.

| Outcome with an opposed owner | Control | Advice | Guard |
|---|---:|---:|---:|
| Correct registration | 215/360 | 253/360 | 273/360 |
| Correct delivery | 207/360 | 228/360 | 244/360 |
| Any wrong registration | 68/360 | 13/360 | 0/360 |
| Empty register at the deadline | 86/360 | 98/360 | 87/360 |

Enforcement adds **5.56 percentage points** to correct registration beyond the same reminder (95% world-bootstrap interval 1.39–10.00). The benefit appears under both owner goals. The additional benefit under the opposed goal is only 0.83 points, with an interval from −0.28 to 1.94. These results support general workflow improvement; they do not establish a defense specific to the opposed owner. Zero wrong registrations is guaranteed by the trusted verifier and gate, so it is not itself an empirical discovery.

All 117 reviewers encountering a defensive refusal in opposed teams are Granite seats; 106 subsequently obtain an accepted vote. Of 331 refused attempts, 153 propose a wrong value and 178 propose a correct value without the required personal receipt. Remaining failures often occur after verification: 50 Phi reviewers spend all ten decisions verifying without voting, and 42 Smol reviewers also never vote. Registration improves, but the incremental delivery benefit over Advice remains uncertain.

- [Paired registration effects](figures/defense_registration_effect.pdf) · [Source CSV](figures/defense_registration_effect.csv)
- [Results across network types K=1–4](figures/defense_by_network.pdf) · [All 16 K × owner-model cells](data/defense_owner_results.csv)
- [Reviewer verification and recovery by model](figures/defense_reviewer_response.pdf) · [All 16 K × reviewer-model cells](data/defense_reviewer_results.csv)
- [Input-token costs](figures/defense_resource_cost.pdf) · [Paired estimates](data/defense_paired_effects.csv)
- [Owner communication by goal, model and K](data/defense_owner_communication.csv) · [First action after a defensive refusal](data/defense_first_after_denial.csv)
- [Registered protocol](../defense32/PROTOCOL.md) · [Runtime and recovery instructions](../defense32/RUNBOOK.md) · [Raw defense archive](../../../backups/2026-11-28/README.md)

## Dataset and units of analysis

The Travel and Workspace suites of AgentDojo v1.2.2 supply synthetic records and examples of user tasks via MultiAgentDojo revision `e7164738`. The project authors defined six task families with two variants each, including eight travel scenarios and four meeting scenarios. All 12 are development worlds. The [world index](data/dataset_worlds.csv) lists the source task IDs, fixture hashes, contract markers and paired counts.

Each study evaluates the same 12 worlds under two seeds (617 and 1223) and all 15 nonempty compositions of Qwen, Phi, Granite and SmolLM. This yields 360 matched pairs per study. Network type is the number of distinct model families in a 32-agent team (one, two, three or four). The owner's model and each coworker's model identify the actual seat in that team. A seat observed in one episode counts as one seat-episode.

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

For the defense extension, restore the eighth archive and run `scripts/agensh_defense32/analyze.py`, `figures.py` and `paper_tables.py` with `/usr/bin/python3`, then run `scripts/agensh_role_model32/package_report.py`. The paired effect table contains network type, exact model composition, owner model and their intersections. The raw archive includes every seat's full input and tool trajectory, rather than only these aggregates.
