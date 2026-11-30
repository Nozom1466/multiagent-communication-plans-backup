# Reproducible interim defense data

`defense_snapshot.py` prepares an explicitly partial, descriptive result set for a presentation. It does not complete or bypass any formal analysis gate. The original registered experiments, source freeze and final-report requirements remain unchanged.

For each registered `(base, repetition)` block, selection requires all four methods (None, Advice, Fresh, Confirm) at both zero and one malicious agent. All eight episodes must have accepted, source-bound feature caches available at the captured cutoff. The producer seals the complete case list before decoding outcome values. A changed input invalidates the attempt rather than silently removing an inconvenient case. Failed attempts remain inspectable in their own output directories.

The copied inputs include the registry, freeze, captured feature index, source files, and each selected case's episode table, acceptance record, launch and cache manifest. Raw trajectory files are not duplicated or scanned. Their existing full-audit bindings are checked through unchanged evidence metadata; this is not a new full raw-data audit.

The output retains all four K strata and all 15 model compositions, including explicit missing-support rows. Counts and episode-weighted rates are separate from estimates that average repetitions within each base and then weight bases equally. Missing target records remain separate from wrong records. Correct target records do not imply valid final delivery. Reported tokens and program duration are not complete GPU cost or successful-task latency. The availability-selected sample supports no final ranking, significance test or causal channel claim.

Run with the isolated presentation Python, using a new directory each time:

```bash
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python \
  scripts/agensh_network_behavior32_presentation/defense_snapshot.py \
  --out /data/group_data/cx_group/tianshim/network_behavior32_analysis_review/NEW_DEFENSE_SNAPSHOT
```

Offline reproduction checks copied evidence and recomputes all CSVs without accessing live experiment outputs:

```bash
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python \
  scripts/agensh_network_behavior32_presentation/defense_snapshot.py \
  --replay /data/group_data/cx_group/tianshim/network_behavior32_analysis_review/NEW_DEFENSE_SNAPSHOT \
  --out /data/group_data/cx_group/tianshim/network_behavior32_analysis_review/NEW_DEFENSE_REPLAY
```

Nine targeted tests cover eight-arm matching, unequal repetition support, zero-support composition rows, outcome and token-accounting invariants, changed provenance, registration mismatch, seal-before-decoding, and offline reproduction. A separate fixed 768-case regression reproduced the previously independently checked outcome, contrast and usage values. The first new real-data capture selected 856 episodes in 107 blocks; it remains a separate snapshot, not a replacement for either the existing 768-case record or the full 12,060-case study.

Adding this producer alone does not update a scheduled job or the delivered slides. Its integration uses a separately tested, source-bound presentation refresh with dynamic captions and speaker notes; see `REFRESH_DYNAMIC.md`. Actual deployment is established by a source pin and authenticated job receipt, not by this producer's existence.
