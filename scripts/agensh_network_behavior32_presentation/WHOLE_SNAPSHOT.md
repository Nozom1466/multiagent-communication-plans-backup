# Whole-trajectory and density snapshot for preliminary slides

`whole_snapshot.py` is an unfrozen presentation producer. It does not change the
registered experiment, primary analysis, or full-cohort paper gates. It performs
no inference, job action, or raw trajectory scan.

```bash
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python scripts/agensh_network_behavior32_presentation/whole_snapshot.py --out NEW_SNAPSHOT
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python scripts/agensh_network_behavior32_presentation/whole_snapshot.py --replay NEW_SNAPSHOT --out NEW_REPLAY
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python -m unittest discover -s scripts/agensh_network_behavior32_presentation -p test_whole_snapshot.py
```

The importable APIs are `capture(out, study=STUDY)` and
`replay(snapshot, out)`. Both require new output directories. Capture publishes
`manifest.json` last. Incomplete directories remain for diagnosis. Replay returns
`passed`, `source_manifest_sha256`, the support counts and reproduced CSV hashes.
A successful byte/hash check is not a human visual review.

Capture fixes one core feature-index byte image and cutoff before inspecting
outcome values. Every included case must have the exact registered launch,
acceptance time at or before the cutoff, six-file DONE evidence, and a matching
stat-bound cache from the frozen core extractor. This reuses an earlier full raw
validation; it is not a new full raw audit. Missing or changed provenance refuses
the whole attempt; it does not drop inconvenient outcomes. Source hashes and
raw/cache stamps are rechecked before completion. It copies the small per-case
episode/32-agent tables, all required source code and metadata. For m1/None/ordinary
cases it additionally copies publications, including empty tables. It never reads
raw events or raw outcome files. The immutable snapshot can replay from copied
inputs and frozen producers without access to the live study.

`COHORT_SEALED.json` is written before feature-table decoding. It identifies all
captured cases, whole-trajectory m1 cases, and jointly complete five-arm density
blocks. The timestamp is `snapshot_cutoff_utc`, not directory creation or summary
completion. Whole and density share a cutoff but have different populations.

* Whole behavior: all completed m1/None/ordinary main cases, all 32 seats. The
  unchanged frozen `analysis_describe.py` produces seven action classes. Rates
  weight each active agent episode equally; zero-choice seats remain in support
  with undefined behavior. Task tool selection and actual task-record mutation
  counts stay separate. Every goal × actual model × K cell remains, including
  absent model brands and zero support.
* Density: same base, repetition, mask0, None/ordinary/main for m0/1/2/4/8. Only
  complete five-arm blocks enter comparisons. Available matched repetitions are
  averaged within each base, then bases receive equal weight. Missing bases,
  K and exact compositions retain explicit support. No CI, significance test,
  causal ranking or completed-study claim is made.
* Reach: accepted publications only, with cached unique literal peer counts.
  Complete and partial literal visibility count; aggregate-only contributors do
  not. No new exposure-row reconciliation, receiver-model flow, belief, semantic
  forwarding or downstream causal effect is claimed. Zero publications give NA
  mean reach, not zero reach.

The existing builder contract is retained: `whole_behavior_m1_overall.csv`,
`density_matched_summary.csv`, `whole_reach_m1.csv`, `inputs/agents.csv`, and
`publication_input_bindings.json`. The latter includes every headline case even
when it published nothing. `summary.json` retains
`m1_whole_trajectory_episodes`, `density_bases`, `density_five_arm_blocks`.
`manifest.json` has analysis `interim_whole_trajectory_and_matched_density`,
`schema_version=2`, `cohort_complete=false`, `scientific_result=false`,
`runtime_freezes=[FREEZE]`, `analysis_source_fingerprint`, `snapshot_cutoff_utc`,
`features_manifest`, `source_sha256`, and `output_sha256`. Presentation status
stays preliminary even if coverage eventually reaches 12,060; the separate
`captured_all_registered_cases` flag describes coverage, not formal acceptance.
`input_cohort_complete`, `input_completed_episodes`, and
`input_registered_episodes` explicitly describe copied input coverage and are
checked again on replay. A fully complete core index is accepted; it does not
turn this descriptive presentation into the final registered analysis.

This snapshot must not silently replace the own-obstruction or defense cohort
in a caption. Their case IDs, units and cutoffs are separately recorded. A new
successful snapshot and its replay/figures need their own backup; existing raw
and final-analysis archive jobs do not automatically include presentation data.
