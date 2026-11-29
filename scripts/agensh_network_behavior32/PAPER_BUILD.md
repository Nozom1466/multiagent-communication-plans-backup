# ACL two-column build and inspection

`build_paper.py` compiles existing authored components. It never writes findings or uploads a document. The wrapper uses the repository's `role_model32/acl.sty` and `acl_natbib.bst`, local pdfLaTeX/BibTeX, and Ghostscript for actual page rendering and text extraction. No one-column mode, double-column float, or scaled table is accepted.

The actual ACL column is **3.0315 inches**. Figure sources remain 3.3 inches wide, with a minimum **9-point source font**, giving at least **8.27 points** at `\columnwidth`. Final figure proof must record this minimum. Body text follows the 11-point ACL class; tables use `\small` without shrinking. The bibliography keeps the ACL style but uses ragged-right alignment to avoid stretched spaces around pinned revision notes.

## Internal methods layout

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/build_paper.py \
  --mode methods-layout \
  --out results/agensh/network_behavior32/analysis-engineering/new-paper-layout
```

This mode reads only `introduction.tex`, `dataset_setting.tex`, `appendix_methods.tex`, and `references.bib` from `experiments/agensh/network_behavior32/paper`. Every page is watermarked **METHODS ONLY — NO RESULTS**. The title and opening notice say this is an internal layout check. It contains no fabricated abstract, findings, or conclusion, and it must not be published as the project report.

The build emits a self-contained TeX source directory, `paper.pdf`, rendered `page-previews/page-*.png`, extracted text, full build logs, and `build_manifest.json` with input/output hashes, tool versions, and measured column geometry. Zero overfull boxes and resolved cross-references are required. Inspect **every** rendered page; a successful compile does not demonstrate a readable layout. Record visual acceptance separately with the exact PDF/page hashes.

The inspected engineering artifact is `results/agensh/network_behavior32/analysis-engineering/paper-layout-v2`: four pages, all two-column, with the dataset table inside one column and readable references. Its separate `visual_review.json` records the page review. This is a methods layout artifact, not the finished report.

## Final scientific build

Final mode is intentionally unavailable until the real experiment and writing are complete. It requires:

- Complete formal figure proof: all 12,060 cases, one runtime freeze, scientific status, and unchanged source/output hashes.
- Complete behavior, primary, policy, and secondary-own-task analysis manifests.
- A separate complete typed-environment gallery via `--environment-figures`: all 12,060 cases and 385,920 seats, the identical accepted feature corpus and frozen runtime as the original gallery, and full content verification rather than provisional stat reuse.
- Existing, substantive, authored `abstract.tex`, `findings.tex`, `defense.tex`, and `conclusion.tex`. They are not generated or prefilled.
- Both goal classes across all four model/K panels referenced in the paper or `appendix_results.tex`.
- Authored findings or results appendix must include actual own-task obstruction support for both goal classes across K and model-specific action panels wherever selected responses exist. An explicit zero-event/no-choice table replaces an unsupported panel; absence of evidence cannot silently remove a goal class.
- Authored findings or results appendix must also include environment-path support, wrong-record reach panels for each author goal with observed wrong versions, and next-action panels for each recipient goal with observed wrong-state inputs. Genuine zero support is shown as zero, without invented figures.
- The matched m1 defense table, containing correct target, wrong legal target, missing target, and valid final delivery. It is generated from the verified figure CSVs, with identical mask0 support. The m8 table uses only the registered 90-base stress subset.

Use the source-bound macros in authored result sections:

```latex
\paperfigure{verified_figure_id}{Authored caption.}{fig:label}
\defensetable{core_m1}{Matched m1 results; all entries are percentages.}{tab:defense}
\owntasksupport{first_current}{Observed own-task obstruction and response support.}{tab:own-task}
\environmenttable{paths}{Typed record and actual-input support.}{tab:environment}
```

`core_m0` and `stress_m8` are the other permitted generated defense-table cohorts. For own-task support, explicitly choose `first_current` (the obstacle still applies) or `first_observed` (which can include stale feedback). At least one selected definition must have its actual nonempty `own_task_<selection>_<goal>_K<K>` panels referenced for both goal classes and every supported K. The verified table retains all seats, including no observed event and no selected next action. Both definitions remain available; a zero-support row is not evidence that an agent never experienced difficulty.

The separate `environment_figure_manifest.json` must bind `env_support.csv`, `env_record_reach.csv`, `env_next_actions.csv`, `env_proposals.csv`, and the exact-link evidence files `env_record_versions.csv.gz`, `env_reader_pairs.csv.gz`, `env_first_wrong_inputs.csv.gz`, and `env_proposal_events.csv.gz`. All source and output hashes are checked. It must declare the same `features_manifest` path/hash and single runtime freeze as the original figure proof. The `env_` figure namespace is merged into one verified pool, with duplicate names refused. `zero_observed_wrong_versions` is an admissible data-supported result, not a reason to invent a flow plot or exclude the condition.

The compact environment table groups Wrong counts by the actual record writer/committing actor and Read/Input/Choice counts by recipient. Read counts distinct record–reader pairs read by that goal class. Their units differ; these columns are not treated as one causal funnel. Source-author reach is separately shown in the environment reach figures. Actual input exposure and next actions remain temporal associations. Free-text message falsehood is not supplied by these typed-record labels.

Keep a few explanatory plots in the main findings; use an authored `appendix_results.tex` for remaining model/K panels. The build verifies references to figure IDs and forbids raw `\includegraphics` in the components, so an earlier exploratory plot cannot be silently substituted. Commented-out macros do not satisfy evidence requirements. Additional scientific claims and interpretation still require researcher review; structural gates do not validate prose semantics.

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/build_paper.py \
  --mode final \
  --figures /path/to/complete-scientific-figure-gallery \
  --environment-figures /path/to/complete-typed-environment-gallery \
  --title 'The authored paper title' \
  --author 'The actual author information' \
  --out /path/to/new-final-build
```

These command-line examples do not create result sections or authorize publication. Final output remains `compiled_pending_visual_review` until its actual pages are inspected. There is no Overleaf or publishing command in this workflow.

## Tests

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python -m unittest discover \
  -s scripts/agensh_network_behavior32 -p test_build_paper.py -v
```

Tests cover missing authored sections, partial/engineering/stat-only proof refusal, identical-corpus binding, environment evidence hashes, goal/model/K and own-task coverage, genuine zero support, duplicate gallery names, forbidden one-column or font overrides, metadata escaping, and overfull/citation detection. Actual layout acceptance comes from the rendered PDF pages. Methods-only mode does not require either gallery or any result section.
