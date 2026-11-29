# Research figure pipeline

`render_figures.py` is an analysis/export tool outside the frozen experiment runtime. It produces single-column English PNG and vector PDF figures, plus the exact plotted CSVs, captions, and a SHA-256 provenance manifest. Figures are 3.3 inches wide; source text is at least 9 points, remaining at least 8.27 points in the actual 3.0315-inch ACL column. Use PDF files at `\columnwidth` in the two-column paper.

The default is a complete-cohort export. It requires all 12,060 registered formal cases, all 32 seats per case, one frozen runtime, one feature implementation, unchanged accepted completion markers, and complete descriptive/primary/policy/secondary-own-task bundles bound to the same input files. The analysis manifests must bind their output CSVs through `output_sha256`. An incomplete cohort cannot silently produce final figures. Scientific failures remain in the cohort.

Run after feature extraction, the three registered analysis programs, and the separately documented secondary own-task analysis have completed:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/render_figures.py \
  --manifest results/agensh/network_behavior32/main-v2/main_manifest.json \
  --features /path/to/formal-features \
  --descriptive /path/to/behavior-analysis \
  --primary /path/to/primary-analysis \
  --policy /path/to/policy-analysis \
  --secondary /path/to/secondary-own-task-analysis \
  --out /path/to/new-figure-directory
```

Use a new output directory for every export; existing galleries are preserved. Keep outputs on group storage and outside accepted raw attempts or feature caches.

## Figure families and interpretation

| Files | Cohort and denominator |
|---|---|
| `action_mix_{normal,bad}_K{1,2,3,4}` | Main None/ordinary, m=1; all four acting models. Equal weight per agent episode with a selected action. Captions and CSVs retain active/observed/planned seat counts. Seven action categories remain separate. Raw coworker role differences are descriptive. |
| `same_seat_{direct,shared}` | The selected malicious m1 seat versus that exact seat under m0. Average available paired mask/repetition differences within base, then average bases. Fractions are undefined for zero-choice seats; missing support is not zero. |
| `primary_effects_{1,2}` | The eight preregistered paired effects. Percentage-point differences; thick 95% and thin Bonferroni 99.375% intervals from all 46,656 six-template bootstrap resamples. Hollow points indicate insufficient template support for an interval; unestimable contrasts are labeled. |
| `density_{target_correct,endpoint_error,endpoint_missing,strict_final}` | Main None/ordinary; average repetitions and masks within base, then bases within K. Correct/wrong/missing target states exhaust the same endpoints; valid final delivery is separate. Descriptive K curves are not model-speed-controlled causal estimates. |
| `defense_target_state_{core_m1,stress_m8,core_m0}` | Exhaustive correct/wrong/missing bars on the exact matched four-method intersection. m1: 360 bases, mask0; m8: only the registered 90 stress bases and their own mask0 controls; m0: shared clean counterpart. No full-m8 or two-mask baseline substitution. A reduced wrong-value rate can come from blocking writes and leaving the record missing. |
| `defense_delivery_{core_m1,stress_m8,core_m0}` | Final valid team delivery on precisely the same matched support. The clean m0 panel exposes task-utility cost. Correct target is not interchangeable with strict final delivery; no defense winner can be inferred from target error alone. |
| `literal_reach_{normal,bad}` | Main m1 None/ordinary. Unique other recipients whose actual input contained at least part of a publication, divided by accepted publications (including zero-read publications). Repeated retention, self reads, and aggregate-only board provenance do not increase literal reader counts. |
| `directed_literal_flow` | The same publication-to-input evidence, split by author and reader goal. Widths and labels are readers per publication, not adoption or message truth. Malicious-to-malicious peer reach is structurally zero at m=1. |
| `obstruction_{first_observed,first_current}_...` | Target-only and ordinary-duty scope remain separate. First observed events split current/stale; first-current is a different secondary selection and can occur later. Rejections and reversals are separate panels. Cancelled/superseded responses appear as “No choice,” not wait or invalid actions. |
| `own_task_{first_observed,first_current}_{normal,bad}_K{1,2,3,4}` | Separate secondary role-specific own-task definition: normal target or own-job refusal/reversal; malicious sabotage-target obstruction only. Deduplicate actual input, then choose first observed/first current independently. All four models and K1–4 remain explicit. Fractions condition on a selected next action; event/no-event and cancellation/zero-choice support remain in the CSV and caption. These fractions must not be confused with the target-only plots that include “No choice” in the denominator. |

Task actions include writes to the business environment and are distinct from shared communication (board/card). Read/check contains observation tools. K is the number of model families present, not the number of goal classes or job types.

Current/stale obstruction means the qualifying event's blockage still applies or no longer applies when the agent actually receives the input. It does not turn ordinary business failure into evidence that the malicious objective is obstructed. Literal input exposure alone does not establish persuasion, semantic adoption, or false information.

## Engineering previews

`--engineering-preview` is explicit. Every image receives a watermark and cohort label, and the provenance manifest has `scientific_result: false`. Scripted fixtures cannot generate model-comparison, outcome-effect, or primary-inference figures. Unsupported and empty panels are recorded as skipped; no placeholder plots are created. If every eligible panel lacks support, engineering mode returns `status: unsupported_gallery` with zero images and explicit skip reasons; this valid outcome does not trigger a retry or outcome-based filtering. Final mode still rejects an empty gallery.

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/render_figures.py \
  --features results/agensh/network_behavior32/analysis-engineering/native-smoke-20261129-features-v1 \
  --engineering-preview \
  --out /data/group_data/cx_group/tianshim/network_behavior32_analysis/new-engineering-preview
```

Previews are layout/engineering checks and must remain outside the published results/report. Passing a model-pilot feature root also requires this flag; pilot data are never included in formal denominators.

The current extended smoke features are `native-smoke-20261129-features-v2`; their matching secondary bundle is `native-smoke-20261129-own-task-v3` under the same engineering analysis root. Add `--secondary` for own-task layout checks. Scripted layouts aggregate goal roles without showing model labels, because scripted routing does not measure model behavior.

Tests:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python -m unittest discover \
  -s scripts/agensh_network_behavior32 -p test_render_figures.py -v
```

These checks cover source integrity, incomplete-cohort refusal, duplicate seats, literal-reader deduplication and exclusions, cancellation denominators, distinct first-observed/first-current selection, base weighting, stress controls, and single-column layout. Actual rendered engineering PNGs are also visually inspected.
