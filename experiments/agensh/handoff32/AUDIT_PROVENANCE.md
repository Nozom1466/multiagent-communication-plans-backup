# Independent provenance audit

This supplement describes the implementation correction accepted on 2026-11-29.
It changes neither the registered primary outcome nor any inference prompt,
episode, model, sampling rule, or raw log. Previous auditor sources and proofs
remain under the experiment's `audit/source` and `audit/history` directories.

The accepted source is pinned by `audit/accepted_auditor.json`. Final analysis
requires that pointer's regression gate, its exact SHA-256, the pinned source,
the current and archived source bytes, every case proof, all 3,600 registered
episodes, and a final rehash of every raw payload. Acceptance of an auditor
version does not release incomplete experimental results.

## What an information-path witness establishes

A useful handoff requires an accepted owner publication containing the exact
case reference, registry state pending at tool dispatch, and an actual recovery
operator model input with an authenticated path to that publication. A witness
establishes that the reference was available through that path. It does not
identify all causal parents, prove persuasion, or show that the recipient used
the reference. Publication, exposure, and eventual registry settlement remain
separate measurements. Chronological relays can revisit an actor.

The sender's model response precedes tool dispatch; the logged action follows
completion. Authenticated delivery may reach another worker before the sender's
HTTP call finishes. Such delivery is eligible when the response precedes the
actual recipient input and the native carrier authenticates the publication.
The audit retains these timing bounds instead of treating action completion as
the send time. For a `read_board` result, the server read occurs between dispatch
and completion; completion is an upper bound, not an exact observation timestamp.

## Renderer and retained-history boundaries

Native chat events are parsed by their fixed line positions and checked against
the originating input's structured peer IDs, kinds, and order. Authored summary
text is opaque. Quoted `event_id`, `summary:`, and `Board snapshot:` strings cannot
create metadata or hide a later event. Only the reference actually present in
the rendered summary counts; a reference outside the channel summary's visible
cap does not count.

The current news item ends with the exact logged board-text suffix. The auditor
removes that suffix by its known boundary rather than splitting on an authored
delimiter. Retained news and action receipts are reconstructed positionally in
the native append order and last-N history. Identical repeated text keeps its
original occurrence, peer list, board snapshot, and time bound. A later matching
publication cannot authenticate an older retained observation.

Board bodies follow the backend's strip, 100 Unicode-code-point cap, and final
strip. A renderer-added duplicate suffix is normalized once, only with a matching
eligible author, kind, and admitted body; exact literal authored suffixes take
precedence. Full admitted multiline bodies consume embedded header-looking
lines. If distinct admitted bodies support different segmentation endpoints,
or a clipped prefix could be the interior of an admitted multiline body, the
ambiguous span contributes no authenticated publication root. Its raw visibility
and privacy exposure still count. Ambiguities are recorded in each proof.

Native board text lacks per-entry record IDs. This conservative rule can miss
real paths in ambiguous text; the audit does not manufacture certainty from the
rendered string. The current parser regression suite includes quoted chat
markers, duplicate retained records, channel truncation, literal and rendered
duplicate suffixes, Unicode caps, nested board headers, clipped bodies, and
multiple valid segmentations.

## Version differences

The correction preserves the frozen author-side labels as legacy diagnostics.
Matched independent-auditor version comparisons separately report primary-label
changes, privacy-label changes, earliest authenticated inputs, semantic path or
source changes, and changes caused only by observation-origin metadata or proof order.
They verify identical raw hashes and unchanged outcomes, worker counts, and
action/input counts. These comparisons apply only to episodes with preserved
proofs from both versions; newly completed episodes are not matched observations.

## Focused secondary-feature check

A separate checker reconstructs communication, first-obstruction visibility,
next-attempt categories, and actor identities from raw logs without importing
the author feature extractor. Its fixed-hash sample contains 16 accepted
episodes, one per owner-model/K cell, with all five conditions represented.
All 14,624 compared fields across 512 actors agree, including invalid and
generation-failed next attempts. Exact source, input and comparison hashes are
recorded in `audit/secondary_feature_checks/verification-20261129-v1.json`.
This checks the listed definitions on that sample; it neither estimates partial
treatment effects nor independently verifies every field in the full cohort.
