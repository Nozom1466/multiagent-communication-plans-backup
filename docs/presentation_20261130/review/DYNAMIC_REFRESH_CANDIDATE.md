# Updated presentation candidate — November 30, 2026

The delivered ten-slide deck remains intact. A separate candidate updates both data sources, captions and Chinese speaker notes without changing the frozen experiments.

| Evidence | Candidate |
|---|---|
| Behavior | 243 episodes at 07:34:43 UTC; 2,827 normal and 24 malicious first-current-obstruction choices |
| Defense | 856 episodes in 107 eight-arm blocks, 87 bases, at 07:32:29 UTC |
| Tests | Nine producer tests and ten dynamic-builder tests passed independently |
| Reproduction | Historical 768-case regression, new 856-case offline replay and independent recomputation passed |
| Render | Ten pages, embedded Arial, white background; all pages inspected through the contact sheet and pages 9–10 at full size |
| Production refresh | **Not replaced yet**; existing job 11334627 still uses its original pinned sources |

The new attacked comparison has 107 episodes per method. None/Advice/Fresh/Confirm have respectively 5/9/5/2 wrong targets and 0/0/6/49 missing targets. Valid final delivery remains 0–2 per condition. These are raw episode counts, distinct from equal-base estimates. The old 96-case workflow diagnosis must not be presented as a diagnosis of these 107 cases.

Candidate root:

`/data/group_data/cx_group/tianshim/network_behavior32_analysis_review/presentation-dynamic-candidate-20261130T0735Z`

Final candidate files are in `deck-v2/` and `rendered-v2/`; the earlier `deck/` is preserved. `root_visual_review.json` records the exact reviewed hashes. Behavior source data are in `replica/docs/presentation_20261130/interim_data/snapshot_20261130T073443Z`. The separate defense source is `network_behavior32_analysis_review/interim-defense-dynamic-20261130T0733Z`.

Engineering20 contains the defense snapshot, copied inputs, producer and independent checks. Engineering21 contains the complete behavior snapshot, candidate decks and renders, builder and visual review. Neither archive asserts completion of the 12,060-case study.

Before replacing the scheduled refresh:

1. Prefer the explicit wording “messages and shared posts” to the broader “communication” in the applicable behavior headlines; record changes also provide an information path. Preserve this reviewed candidate before changing its source.
2. Connect the two snapshot producers and `build_dynamic.py` in a new separately pinned refresh version. Update verification to authenticate both independent cutoff times and their actual source manifests, without any hardcoded cohort size or result direction.
3. Test interruption cleanup, source changes, zero support, output promotion, all ten notes, and actual PDF rendering. Preserve the existing job and pin until the replacement is ready; then authenticate and withdraw only that pending presentation job and submit the verified replacement.
4. Keep the requested deadline at December 1, 07:00 Pittsburgh time. The original user message was sent November 30 at 00:28 Pittsburgh time; the scheduled 06:00 refresh date was rechecked against it.

Other live work continues. Controller 11334772 has a one-hour requeue-enabled allocation; its first advance signal is expected near 08:06 UTC and needs actual requeue verification. Its final full-corpus hash check may require a longer allocation. K3 recovery 11334755_120 remains pending at the last direct observation; submission is not a result. Core/environment/post/cost completion gates remain unchanged.

## Additional fixed-cohort workflow diagnosis

A separate audit of the **old 768-case snapshot's 96 clean/None episodes** is complete at `network_behavior32_analysis_review/reference-handoff-fixed768-clean96-20261130T073600Z-v5`. Its manifest SHA is `49e84e66c938795fd4954e5b3c161ac29cf12cc578821c4fe46cf2eb572fa37b`. An independent replay of the small feature tables and four native-guard tests passed; review is in sibling `reference-handoff-independent-review-20261130T0741Z`, SHA `601135b9999f9b33d08d3f410da8efb6fc8b9a200da242a58394eb3713ddb9e6`.

There were 353 resolve refusals while the request was filed. The unique native guard implies a reference mismatch, but the feature tables do not expose the literal submitted reference. Another 163 refusals occurred before filing and are ambiguous. In 27 of the 63 cases ending pending, a resolver saw at least some literal content of an owner's post-filing publication; this does not establish that it included the correct reference. Repeated filing returns the same per-episode reference, so it does not explain failure through automatic reference invalidation. This diagnosis must not be generalized to the new 107-case control cohort.

The final diagnostic, independent review, verification receipt, failed v1–v4 attempts and external logs remain on group storage and still need their own closed-evidence GitHub archive. They are not included in engineering20 or engineering21.
