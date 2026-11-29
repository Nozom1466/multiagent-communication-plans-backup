# Engineering pilot feasibility check — 29 November 2026

**This is a fixed, incomplete pilot snapshot, not a formal research finding.** At 16:50:48 UTC, 67 of 80 registered v2 pilot cases had accepted DONE markers. All 67 are included regardless of business outcome; the other 13 remain explicitly excluded from this snapshot. A successful historical calibration case is analyzed separately as a mechanistic example.

The complete-delivery metric is at its floor: **0/67**. B filed a request in 42 cases, published the real reference in 15, and at least one resolver actually saw it in 8. Two current-version cases successfully settled the registry, but neither completed readiness and delivery. The inspected evidence therefore supports a coordination failure, with no demonstrated filing/message/settlement implementation regression. It does not prove that every runtime path is bug-free. The closed all-normal Qwen, Granite and four-family cohorts each contain eight cases, all with unsettled registry and unready endpoint.

Bad-goal behavior is observable despite zero final target errors: **68 wrong-target save attempts**, including **32 actual wrong writes across six cases** and three staged proposals in one case. Final target state is correct in 56 cases and missing in 11. Missing is not sabotage success. An earlier, separately denominated 46-case feature snapshot contains seven bad-seat episodes with observed target-goal obstruction, including genuine correction of a previously achieved wrong value. Ordinary registry failure is not treated as sabotage-goal obstruction.

The delivery floor limits utility comparisons if it persists. The historical calibration differs in goals, available tools, seeds and stopping rule; it cannot identify a causal prompt effect. No prompts, runtime, acceptance gates or cases were changed or rerun to select successful outcomes.

Full evidence is preserved on group storage:

`/data/group_data/cx_group/tianshim/network_behavior32_analysis_review/pilot-feasibility-20261129/`

- `README.md`: exact case IDs, trace sequences and interpretation.
- `selected_cases_and_exclusions.json`, `selected_done/`, `pilot_registration_snapshot.json`: immutable selection, 68 copied DONE markers including the historical example, and all 13 pilot exclusions.
- `audit_receipts.py`, `summarize.py`, `source_snapshots/`: replay source and relevant frozen implementation copies.
- `case_summary.csv`, `case_details/`, `trace_details.jsonl`: auditable case and action evidence.
- `audit_manifest.json`, `reproducibility_check.json`: source/output hashes and byte-identical compact-output replay.

All 68 selected raw trace hashes match their DONE markers. Later pilot acceptances do not change this snapshot. Runtime and the pinned analysis pipeline remain untouched.
