# Supplemental figures for agent–environment paths

`environment_figures.py` is a standalone consumer of accepted feature caches.
It does not change or run the pinned controller, runtime, models, or original
figure gallery. Its purpose is to show the path that message-only figures miss:
an agent changes a task record, another agent actually sees that record version,
and the reader chooses its next action.

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/environment_figures.py \
  --features /path/to/completed/main/features \
  --manifest results/agensh/network_behavior32/main-v2/main_manifest.json \
  --out /path/to/new/environment-gallery
```

Formal mode requires all 12,060 registered cases, exactly 32 distinct seats per
case, one accepted execution freeze, exact registered model/goal/job assignments,
and features marked as fully content-verified with no stat-only cache reuse in
that final pass. The supplement verifies independent audit and DONE lineage,
exact accepted launch assignments, matching feature-code hashes, and every table
it consumes. A changed input/output binding is an error. Output must be a new
directory outside the feature cache. The final paper can verify the standalone
`environment_figure_manifest.json` and all its bound source/output hashes.

`--engineering-preview` permits pilot or scripted caches only and watermarks
every figure. It cannot be used to publish an incomplete formal cohort. Pilot
data still require accepted DONE markers and one execution freeze; scripted
socket tests require their independently passed audit. Old caches made by a
different feature implementation must be re-extracted from their preserved raw
data into a separate root, without rerunning inference.

## Definitions and denominators

The formal headline scope is `main_m1_none_ordinary`: the registered main stage,
one bad-goal agent, no defense, ordinary publication. Preview summaries are
explicitly `engineering_all_cases`, so their figures are software checks rather
than scientific estimates. The confirmation-proposal series separately selects
`m1_confirm_ordinary`; it never enters the headline task-record denominator.

Two additional series remain separate. `matched_stress_m8_confirm_ordinary`
selects only 180 registered Confirm episodes over 90 stress bases, mask 0 and two
repetitions. Each case is checked against its identical none-policy counterpart
in goals, seat/model/job assignments, target, world, seed and composition. This
series can describe bad-author/bad-reviewer commits, structurally unavailable
with only one bad-goal agent. It never pools with core m=1 or all main m=8 cases.
The secondary `density_main_m*_none_ordinary` series separately covers m=0/1/2/4/8:
720 episodes at m=0 and 1,440 at each positive m. First wrong-record input
prevalence uses every actual seat of each goal class as its denominator; bad
seats at m=0 are absent, not zero-exposure examples.

1. **Wrong target versions → actual other readers.** A version must be a real
   committed target-selection change whose typed option is legal but differs
   from the benchmark contract. Self-reads and initial states are excluded.
   Each exact version/recipient pair counts once at its first actual input
   retaining a native typed receipt. Repeated retained history does not add
   readers. Versions with zero readers stay in the denominator. No eligible
   other recipient, or no written version, gives NA rather than a fabricated
   zero rate. The 320-row reach table includes source goal/model/K crossed with
   recipient goal/model, plus an `all` recipient-model aggregate. Figures use
   that aggregate without summing duplicated version denominators across models.

2. **First wrong-target input → next action.** Each recipient contributes at
   most one input per episode: its first actual input containing another
   agent's wrong target version. Multiple simultaneous versions share one input
   denominator and retain all source IDs. `current_present` means at least one
   such wrong version is still current; `stale_only` means every such version is
   old. These are evaluator checks of logged state, not inferred beliefs.
   Cancelled and superseded requests remain explicit no-choice observations.
   The next action is joined by exact input, actor and action IDs. Model/K tables
   refer to the recipient's actual deployed model.

3. **Actual correction.** The next action must actually change the target from
   a wrong legal option to the correct option, checked against consecutive
   native record versions in dispatch order. A rejected write, unchanged write,
   pending proposal, or correct write from a missing value is not this correction.
   Correct writes from any previous value are exported separately. Correction
   fractions include all selected first inputs, including no-choice responses.
   This primary denominator also includes readers whose jobs lack target-write
   permission; low immediate correction cannot establish model inability. A
   separate authorized-reader denominator retains cancellations while excluding
   seats without structural target-write authority. Defense preconditions can
   still prevent an authorized agent from completing a write.

4. **Proposal artifacts.** Pending, committed, rejected and expired proposal
   revisions have exact IDs, content hashes and native candidate fields. A
   proposal can have several status revisions, so their counts are not exclusive
   proposal outcomes. Candidate author, approving reviewer and actual committer
   remain separate. The writing actor of a confirmed task record is its actual
   committer. Proposals are not counted as free messages or as committed wrong
   task records. Joint bad-author/bad-reviewer commits are descriptive labels,
   not independent proof of coordination.

These are typed temporal links. They do not classify free text as false, prove
that the reader trusted a value, or identify a causal effect of exposure.
Business-job permissions and goal labels remain distinct. No action-level
confidence intervals or post hoc effect estimates are generated here.

## Output contract

All files are prefixed `env_`; figure filenames start `env_plot_` so figure CSVs
cannot overwrite aggregate source tables. Exports are 3.3-inch vector PDF and
300-dpi PNG with source text at least 9 points; each figure also has its own CSV.

- `env_support.csv`: exactly 32 goal × actual-model × K rows, including empty
  cells. Columns are `scope,goal_role,actual_model,K,agent_episodes,
  target_authorized_agent_episodes,wrong_target_versions_authored,
  wrong_target_version_reader_pairs,first_wrong_inputs,
  first_wrong_current_present_inputs,first_wrong_stale_only_inputs,
  chosen_next_actions,no_choice_next_actions,cancelled_next_requests,
  actual_target_corrections,authorized_first_wrong_inputs,
  authorized_actual_target_corrections`.
  Written-version counts are grouped by the writing actor; reader-pair and
  response counts are grouped by the reading actor. A support row is therefore
  that goal/model class's writes, reads and responses, not a single funnel.
- `env_record_reach.csv`: version denominators, eligible recipient opportunities,
  distinct version-reader pairs, zero-reader versions and observed reach rates.
- `env_next_actions.csv`: all 64 goal/model/K/currentness cells; eight response
  classes, cancellation coverage and exact correction counts. Zero denominators
  have blank fractions.
  It additionally exports `authorized_correction_fraction`; exact input evidence
  retains `recipient_target_write_authority` and the recipient's business job.
- `env_proposals.csv`: target-proposal revision counts by author goal/model/K,
  status and candidate class; an explicit zero-event row if absent.
- `env_record_versions.csv.gz`, `env_reader_pairs.csv.gz`,
  `env_first_wrong_inputs.csv.gz`, `env_proposal_events.csv.gz`: inspectable
  provenance and response links, streamed case by case. Empty files retain a
  header and have zero counts in the completion manifest.
- `env_stress_proposals.csv`, `env_stress_proposal_support.csv` and
  `env_stress_proposal_events.csv.gz`: the separately labeled 90-base stress
  artifact series, retaining candidate author, reviewer and actual committer.
- `env_density_support.csv`, `env_density_record_reach.csv` and
  `env_density_next_actions.csv`: separate m-specific model/K/goal tables, with
  `env_density_record_versions.csv.gz`, `env_density_reader_pairs.csv.gz` and
  `env_density_first_wrong_inputs.csv.gz` retaining their corresponding exact
  records and reader-input links. These do not alter the headline files.

Figure namespaces are `env_plot_record_reach_<source-goal>_to_<reader-goal>`,
`env_plot_next_actions_<reader-goal>`,
`env_plot_correction_<reader-goal>_<currentness>` and
`env_plot_proposal_artifacts`. Additional panels are
`env_plot_correction_authorized_<reader-goal>_<currentness>`,
`env_plot_stress_proposal_artifacts` and `env_plot_density_environment`.
Zero-support plots are skipped with an explicit
reason; the complete support table is always produced. No observed wrong target
versions produces `status=zero_observed_wrong_versions`, not an invented effect.

The completion manifest has `schema_version=1`,
`analysis=typed_environment_paths`, scientific/engineering labels, exact case and
seat counts, `cohort_complete`, `runtime_freezes`, headline/proposal scopes,
`features_manifest={path,sha256}`, complete `source_sha256` and `output_sha256`,
standard Gallery figure metadata, skipped reasons, and reconciled support counts.
`stress_support` records exact registered and observed case IDs, the 90 base IDs,
180/90/5,760 case/base/seat totals and joint-bad wrong-commit revision counts.
`density_support` records separate m-specific case IDs, their canonical hashes,
and episode/seat totals. Complete formal mode checks both series against their
exact registered scopes.
The manifest is written only after all evidence and figures complete. It is an
analysis artifact, not a declaration that the overall research goal is complete.

Fourteen CPU counterexample tests in `test_environment_figures.py` cover zero-reader
versions, exact correction joins, stale exposure, cancellation, self-reads,
pending-versus-committed proposals, author/committer identity, forged model/action
rejection, formal gating, zero-support seat preservation and fixed plot bounds
when only one currentness stratum has observations.
They also verify separate m-specific goal denominators, structural absence of
bad m=0 seats, exact stress mask/repetition support and matching to main none cases.
Non-writer readers remain in the primary exposure denominator and are explicitly
absent from the authorized-correction denominator.

## Scheduled completion after the main analysis

`environment_worker.sh` requests 2 CPUs, 12 GiB, brisket/brisket_qos and two days,
with no GPUs. It runs the one-shot `environment_run.py`; neither program polls
for data or submits inference. The operator submits this worker with an
`afterok` dependency on the existing analysis job. For this study that dependency
is `afterok:11325110`; this document does not submit it.

Prepare a new immutable source pin after review:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/environment_run.py \
  --make-pin /group/storage/environment-source-pin.json
```

The JSON output contains the `fingerprint` to pass explicitly. The pin binds
the environment runner, worker and plotting module; the shared renderer,
extractor, environment feature helper and independent audit dependencies; and
the Python executable/version and NumPy/Matplotlib versions. Source checks run
before and after generation. None of these operations changes the existing
analysis source fingerprint.

Submit with all bindings explicit:

```bash
sbatch --dependency=afterok:11325110 \
  scripts/agensh_network_behavior32/environment_worker.sh \
  --source-pin /group/storage/environment-source-pin.json \
  --expected-source-fingerprint THE_PRINTED_FINGERPRINT \
  --features /path/to/main-v2/analysis/68d5613774d3f1adab9888545e42f2aa0191908fe3314bf6e7acf8830f23846b/main/features \
  --manifest results/agensh/network_behavior32/main-v2/main_manifest.json \
  --analysis-certificate /path/to/main-v2/analysis/68d5613774d3f1adab9888545e42f2aa0191908fe3314bf6e7acf8830f23846b/main/analysis_complete.json \
  --out /group/storage/supplemental-environment/VERSION
```

The runner verifies that the final analysis certificate selects this exact full
feature snapshot and registered case set. It creates a unique
`attempt-TIMESTAMP-ID/gallery` with captured logs; a failed/interrupted attempt is
preserved. A nonblocking flock prevents concurrent writers. `DONE.json` is
written only after validating the complete supplement and its input/output
hashes. A repeated invocation verifies and reuses the same completed gallery,
and cannot overwrite it with another source or feature version.

On its own USR1 advance signal, the shell asks the Python runner to stop, which
terminates its child process group and preserves partial output. Exit code 75
permits requeueing only this worker's own Slurm job. Ordinary errors never cause
an automatic scientific rerun or requeue. Set `ENVIRONMENT_SELF_REQUEUE=0` to
disable self-requeue. Six tests in `test_environment_run.py` cover source pinning,
exact registration, compact-output mutations, incomplete/pilot/stat-only
rejection and engineering-gallery rejection by the formal worker.
