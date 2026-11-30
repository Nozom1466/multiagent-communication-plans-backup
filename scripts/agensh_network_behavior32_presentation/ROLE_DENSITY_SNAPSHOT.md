# Matched density behavior, for an interim presentation

`role_density_snapshot.py --whole-snapshot CLOSED_WHOLE --out NEW_DIRECTORY`
reads a **sealed whole snapshot**, never live study files or raw trajectories.
`--replay SNAPSHOT --out NEW_DIRECTORY` verifies its copied accepted-cache metadata
and recomputes every numeric table offline. Both commands refuse an existing or
intersecting destination; failed partial directories remain without a final manifest.

The exact available five-arm blocks are selected from the whole snapshot's
outcome-blind captured index: same base, replicate, mask0, None policy, ordinary
visibility, m=0/1/2/4/8. No result-dependent case selection is added. All32 seats
are retained and matched to the registered identity, actual model, job and goal.
The same-role analysis computes actual identity intersections within each block:
normal in all five arms; malicious in m1/2/4/8. A missing malicious role in m0 is
NA, not zero. Nested assignments and intersection sizes are reported, not assumed.

Six exclusive categories: direct message/group choices; board/card choices;
actual typed task-record mutation actions; remaining business actions without a
record mutation; read/wait/end; invalid. Task mutations do not imply repair,
malice or a change of the targeted field. Shared choices may be rejected/no-op.
Cancellation and superseded requests without an action are separate support counts.

For each episode and role/subgroup, average each active seat's action fractions;
then average available repetitions inside each base; then equally weight bases
with active support. This is not a pooled-decision fraction. `all_role` and
`stable_role` are separate views. Zero-choice and absent-role cells remain NA.
The explicit `bases_with_active_role` is the estimate's denominator.
`matched_scope_bases` in model/K cells is the K-wide parent support and can include
compositions that have no seat of that model; `episodes_with_model` and role/active
support are separate. No model ranking, causal response or inferential interval is
produced. Action-share changes need not imply absolute action-count changes.

Outputs: `tables/role_density.csv` (20 cells), `K_density.csv` (80),
`model_K_density.csv` (320), `composition_density.csv` (300 for the15 registered
compositions), episode/base means and actual stable-role intersections; `summary.json`;
full selected32-seat rows; copied gz seat tables plus cache manifests, accepted DONE,
launch, registry/freeze/index/source pins; final `manifest.json`.

The manifest's `source_manifest_sha256` is the exact input **whole** manifest hash.
`cohort` has dynamic `five_arm_blocks`, `bases`, `episodes`, `all_agent_seats`.
`preliminary=true`, `completed_registered_study=false`, `scientific_result=false`
remain explicit even if the captured input later contains every registered case.
No final-study gate is bypassed. Source hashes cover this module/tests/doc plus
its whole/defense helper dependency; copied upstream core pin binds the immutable
extractor dependencies. Replay verifies accepted-cache code, per-case seat gzip
hashes, exact launch/DONE links and outcome-blind block completeness without
reading any live path recorded in metadata.

Public API: `capture(whole, out) -> manifest`; `replay(snapshot,out) -> proof`.
The proof's `source_manifest_sha256` names the role manifest; its
`whole_manifest_sha256` names the upstream whole manifest. The parent refresh must
bind this to the same freshly captured whole snapshot used elsewhere in the deck.
