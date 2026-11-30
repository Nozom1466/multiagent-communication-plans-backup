# Matched-density behavior after own-goal obstruction

This separate descriptive producer does not change the frozen study. It takes a
closed `whole_snapshot.py` output and retains exactly its complete m=0/1/2/4/8,
mask-0, None/ordinary blocks. No new cases are selected, no raw traces are read,
and no model is called. The accepted index and exact launch/cache/32-seat bindings
come from that whole snapshot. Only its already-hash-bound five cache tables
(agents, actions, obstructions, record_versions, record_observations) are copied.
Changed or missing inputs fail the attempt. Outputs must be new sibling trees.

```sh
python post_role_density_snapshot.py --whole-snapshot CLOSED_WHOLE --out NEW_POST
python post_role_density_snapshot.py --replay NEW_POST --out NEW_REPLAY
python -m unittest discover -s scripts/agensh_network_behavior32_presentation -p 'test_post_role_density_snapshot.py'
```

Python APIs: `capture(whole, out)` returns `manifest.json` content;
`replay(snapshot, out)` returns `passed`, `source_manifest_sha256` (the post
manifest), `whole_manifest_sha256`, `cohort`, and regenerated output hashes.
Offline replay uses only copied inputs and source-bound code. Source manifests
identify a partial descriptive result even if their input index eventually covers
all 12,060 registered cases. They cannot substitute for final scientific gates.

The frozen own-task definition is reused: normal agents' target or ordinary-duty
obstruction; malicious agents' sabotage-target obstruction only. First observed
and first current are separate views. Each case retains 32 seats in each view,
including no event, cancellation, superseded response, and no chosen action.
The chosen action must match actor/input/tool/class/dispatch; actual record
mutation additionally requires matching typed record revisions and author.
Business no-op/refusal/staging is not an actual record mutation. Shared publication
choices do not prove exposure or truthful content.

`tables/post_role_density.csv` contains 40 rows (2 selections × 2 identity views ×
2 goals × 5 densities); model/K, K, and composition tables contain 640, 160, and
600 rows. The stable view uses actual identity intersections: normal across all
five densities, malicious across four nonzero densities. It never assumes a
fixed intersection size. Six action classes preserve direct/shared, actual task
change, business without task change, read/wait/end, and invalid responses.

Rates first average chosen seats within each episode, then available repetitions
within each base, then give supported bases equal weight. Raw pooled choice
fractions are separately named. Eligible/event/selected/no-choice counts remain
explicit; no support is NA, not zero. Model/K rates use their own supported-base
denominator, not the broader matching parent. The event-conditioned sample may
change with density even for the same eligible actors. Whole-to-post differences
are descriptive and do not establish a causal effect of encountering obstruction.

The future deck must bind this post manifest to exactly the same whole manifest
as its whole-trajectory role-density figure. Sources/tests/docs are separately
pinned; previous runtime, analysis, scheduled refresh, and published decks remain
unchanged. New outputs require their own closed backup.
