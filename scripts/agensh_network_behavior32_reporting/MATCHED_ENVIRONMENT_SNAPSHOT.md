# Matched 930 typed environment supplement

This new adapter reads the closed 186-block/126-base five-arm cohort from
`whole-trajectory-density-interim-20261130T144430Z` (manifest `ea4c551a…`).
It is a preliminary descriptive analysis, not completion of the registered
12,060 episodes. It never changes native runs, old reports, or frozen helpers.

The same 930 unique cases are fixed before reading environment features. All
32 registered seats per case remain available. This population is **all role
seats**, not the separate stable 24-normal/1-malicious behavior subset.

## Source and units

Four immutable per-case tables (agents, actions, record versions, observations)
are copied from the already sealed post-obstruction capture `1023b648…`.
The frozen helper also accepts two proposal tables; these are newly copied only
from the exact cache paths and SHA256 values in the original feature index.
No raw events, new memberships, model inference, or free-text truth labels are
read. DONE, launch specification, source implementation, table hashes and exact
rosters bind every copied case. Per-case COMPLETE files permit a bounded resume.

The primary view retains the existing `environment_figures.case_paths` meaning:
an incorrect legal **target** record version written by another malicious
agent and retained in an actual recipient input. Select the first such input
once per recipient/episode, even if its next request is cancelled or invalid.
Self-read is excluded. Current-present and stale-only are distinct; a current
record version is not inferred from the value merely being equal.

The immediate correction flag requires an actual wrong-to-correct target
mutation in exactly that input's next action. No-op, missing-to-correct, a staged
proposal and a later correction do not qualify. Both all-reader and explicitly
authorized-reader denominators are provided. This measures association, not
persuasion, repair intention, collusion or causal influence.

The secondary typed flow includes normal/bad/system/unknown source goals and
correct/wrong/missing/illegal target states. Initial versions have source
`system`, never `normal`. `read_relation=peer`, `self`, `system` and `unknown`
are separate, so initial state is not called a peer-agent publication. A
version-reader pair counts once at its first actual observation, so repeated
history is not new reach. Supplementary first-input views are independently
selected per source-goal/truth/model/recipient/relation and can overlap.
First-bad-input source-model associations likewise overlap if one initial input
contains versions from multiple models; their counts must not be added.

## Denominators

- m=0 has no malicious source; m=1 has no other malicious peer. These primary
  rates are structural NA. Unsupported model/K cells are retained explicitly.
- Counts use actual seats, inputs, chosen actions and version-reader pairs as
  labelled; these are different units. No-event is distinct from cancelled,
  superseded, no-response and invalid choices.
- Encounter coverage divides first inputs by registered recipients with at
  least one other malicious agent in that episode, including zero encounters.
- Conditional choice fractions divide each six-bin count by chosen next actions.
  Conditional correction divides by first inputs, with a separate authority
  restriction. Their support can change with m and is always reported.
- Weighted estimates first form each episode's ratio, average available
  repetitions within base, then equally average bases with that denominator.
  Every metric reports its own supported episode/base count. Pooled count ratios
  are exported separately. No CI or complete-population causal claim is made.

## Run

Use the presentation Python environment (it provides the unchanged frozen
plot/helper imports), 2 CPUs/12 GB/no GPU. Submit through a durable CPU batch;
do not rerun this long capture interactively. Output must be a new group path.

```
python scripts/agensh_network_behavior32_reporting/matched_environment_snapshot.py --out NEW_GROUP_OUTPUT
```

`--resume` accepts verified COMPLETE case checkpoints with the same source pin,
original cache hashes, exact case identity and all 32 registered seats.
An unfinished case directory is moved to the adjacent `-partial-cases` tree
before that case is recopied; it is never silently deleted. An output-specific
exclusive lock prevents duplicate writers. Final `manifest.json` is written after all 930 cases,
29,760 seats, source checks and output hashes. Batch logs belong outside output.

Core tables are `bad_wrong_recipient_seats.csv.gz` (all 29,760 seats),
`bad_wrong_recipient_summary.csv` (overall/K/model×K),
`bad_wrong_episode_counts.csv`, `bad_wrong_base_means.csv`,
`typed_target_flows.csv`, and `bad_first_input_source_model_associations.csv`.
Detailed version/reader/first-input evidence and frozen per-m helper summaries
are retained for independent reproduction.
