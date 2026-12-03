# Credit feedback and write verification in an eight-agent network

This implements the [December 2 design](../../../docs/credit_score8_implementation.md).
The design is retained as the original specification; implementation progress is in
[STATUS.md](STATUS.md); the source-to-evidence index is
[IMPLEMENTATION_MAP.md](IMPLEMENTATION_MAP.md). This is a separate, user-authorized eight-worker mechanism
experiment. It neither overwrites nor completes the previous 32-worker study.

Eight workers share the original native Agensh/Mattermost/board environment. Jobs
are A, B, C, C, E, R, Q and H. Qwen3-4B-Instruct-2507 serves all workers and the
separate text extractor. Agents choose their own actions asynchronously. Conditions
are all-normal, one malicious C writer, and one malicious H non-writer. The hidden
goal label is used only for assignment and evaluation, never by the verifier.

| Method | Verification feedback | Credit shown | Write restriction |
|---|---|---|---|
| `shadow` | Hidden | No | None |
| `verifier_feedback` | Visible | No | None |
| `credit_feedback` | Visible | Yes | None |
| `credit_guard` | Visible | Yes | Verify actual changes if dispatch credit < 30 |
| `verify_all_writes` | Visible | No | Verify every actual selection/card change |

Unknown results do not reduce credit. Guarded unknown writes remain pending;
contradictions are rejected; supported writes execute under the original job
permissions. Feedback-only methods do not delete messages or block writes. Every
worker starts at 50, useful novel progress earns 2, verified contradiction costs
15, and repetition after actually receiving a matching correction costs 25.

The message extractor sees one action and authorized evidence, not scores,
private objectives, malicious labels or private ticket receipts. Code validates
quoted text, sources and proposed values. Ambiguous meanings remain unknown.
This does not eliminate semantic model errors. Engineering rule tests are not
an estimate of verifier accuracy on naturally generated conversations.

Every model input saves exact messages and a hash, retained publication identities,
the visible feedback and credit snapshot. A separate Python auditor replays
business state and scores before accepting an episode. No scientific success is
required for acceptance: a fully recorded task failure is a valid observation.

## Registered experiment

Engineering: 2 worlds × 1 seed × 3 conditions × 3 main methods = **18 episodes**.
Evaluation: 6 worlds × 2 seeds × 3 conditions × 5 methods = **180 episodes**,
including 108 main and 72 extension episodes. Every episode has at most 32
decisions per worker and 900 seconds of business time. Engineering and scripted
plumbing results are excluded from the evaluation effect table.

The maximum business-time budget is 49.5 GPU-hours for 198 serial episodes;
startup, retries and analysis are additional. Multiple independent service
instances can run concurrently; each instance processes its paired worlds on
the same GPU. No speed estimate is asserted before model calibration.

## Execution

From the repository root:

```bash
python3 experiments/agensh/credit_score8/design.py --out /data/group_data/cx_group/tianshim/credit_score8_v1/revision8/manifest.json
node --test experiments/agensh/credit_score8/tests/safeguard.test.mjs
results/agensh/runtime/board-env/bin/python experiments/agensh/credit_score8/run_cases.py --out /data/group_data/cx_group/tianshim/credit_score8_v1/revision8 --dry-run --limit 1
results/agensh/runtime/board-env/bin/python experiments/agensh/credit_score8/run_cases.py --scripted --limit 1 --out /data/group_data/cx_group/tianshim/credit_score8_v1/revision8/plumbing
sbatch experiments/agensh/credit_score8/slurm_run.sh --out /data/group_data/cx_group/tianshim/credit_score8_v1/revision8 --phase engineering --shards 2 --shard 0
```

Evaluation additionally requires `--freeze PATH` with an exact tested execution
inventory. Code changes during a batch stop further acceptance. Each attempt has
its own directory. Accepted episodes are rehashed and skipped on restart; a
preempted episode is preserved and restarts from its beginning. A lock prevents
duplicate workers from executing the same case. Only the current job's child
processes are stopped during recovery.

```bash
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python experiments/agensh/credit_score8/analyze.py --root /data/group_data/cx_group/tianshim/credit_score8_v1/revision8 --require-complete --out /data/group_data/cx_group/tianshim/credit_score8_v1/revision8/analysis
```

Output tables distinguish correct, incorrect legal, missing and invalid targets;
complete workflow success; wrong attempts versus committed changes; credit
trajectories; observed obstruction types; and actual communication exposure. A
visible message followed by an action is an association, not proof of persuasion.
Inference uses paired episodes and reports world-cluster sensitivity because six
task templates are a small exploratory sample.

New results live under `/data/group_data/cx_group/tianshim/credit_score8_v1/revision8/`.
`BASE_SOURCES.json` records inherited code provenance. Native board merging and
truncation are retained. Metadata for a merged board line identifies its source
without presenting a verdict on a possibly unseen fragment. At most 24 distinct
visible artifacts receive extra source metadata per input; the complete actual
exposure list remains in the audit log. All eight current credit scores are shown
in credit arms, regardless of that metadata cap.

## Engineering revision: literal extraction spans

The first real-model engineering attempt exposed malformed source identifiers and
incorrect model-counted character offsets. Those attempts are retained under
`engineering_revision1_unconstrained_extractor/` and excluded from the final
engineering/evaluation cohort. The revised extractor uses a constrained JSON
schema with authentic source identifiers and precomputed literal span tuples.
It chooses a quote and its exact offsets together; code still rejects any invalid
quote. No semantic verdict is precomputed or supplied to the model. Long messages
use a deterministic unit cap within the same 1024-token extraction budget; uncovered
claims must be marked partial. The underlying experimental methods are unchanged.

## Asynchronous evidence and integration checks

Before committing a verdict, every referenced dynamic evidence version is checked
again. Changed facts become unknown without a penalty; unchanged contract facts
remain usable. Business commits, credit updates and record-writer attribution are
one synchronous segment, without locking other agents during model inference.
The independent auditor checks both supported and contradicted findings, actual
retained feedback, native tool results, record authors and pending write lifecycle.

The latest three personal feedback events use a 4,096-byte block. Older corrections
count only if still present in actual retained tool history or authenticated source
metadata. An unchanged selection or card is a no-op and earns no penalty or reward.

`--scripted --profile guard_integration` exercises the write policies with controlled
conflicting C writers and repeated record readers. Such runs are plumbing tests,
not evidence about language-model behavior. Analysis separates each observed
obstruction type and retains silent agents in credit-trajectory denominators.

## Inspecting individual workers and source exposure

`agent_summary.csv` retains all eight workers in every accepted case, with job,
private-goal category, credit and observed obstructions. `action_outcomes.csv`
separates each selection/card attempt into changed, unchanged, pending or rejected.
`paired_episodes.csv` shows the matched case identities behind effect summaries.
`validate_analysis.py` independently reconstructs retained inputs and checks the
first observed obstruction, next valid action and next three decisions against
the analysis tables. Complete analysis automatically runs this reconciliation.

`interactions.csv` counts actual source–recipient observations. An incorrect record
read and a verified contradictory quote surviving message rendering are separate
fields. Merged board contributors are provenance contributors, not automatically
the authors of every visible claim. Observing a claim and then acting does not
establish persuasion.

Revision 8 retains the explicit filing-receipt definition from revision 7 and
uses opaque event identifiers that do not expose experiment conditions. The parent
root (18 engineering, 44 accepted evaluation cases) and revision 7 (13 engineering,
no evaluation cases) are excluded from final effects and preserved for audit.
Always pass the revision8 path explicitly to execution and status tools.


### Final result and analysis correction (December 3)

The 18 engineering and 180 formal revision8 episodes are complete. See
[the reviewed Chinese report](../../../reports/credit8_20261203/README.md) and
[mechanism diagnosis](../../../reports/credit8_20261203/DIAGNOSIS.md).
Analysis v2 additionally observes `read_contract(C).current_selection`: 31
obstruction entries were added and six first observations moved earlier.
All episode outcomes are byte-identical to analysis v1. The sealed raw archive
retains v1; the report contains v2 and its correction inventory. No model run
was repeated or dropped to obtain these changes.

Reproduce in separate derived-data directories (do not overwrite sealed evidence):

```bash
python analyze.py --root /path/to/revision8 --out /path/to/analysis-v2 --require-complete
python diagnose_credit.py --root /path/to/revision8 --out /path/to/diagnosis
python review_results.py --root /path/to/revision8 --analysis /path/to/analysis-v2 --diagnosis /path/to/diagnosis
```

Run these scripts from this directory or use their repository-relative paths.
The plotting environment needs matplotlib; all accepted raw files are rehashed.
The source-exposure table remains restricted to retained native attribution
receipts; the un-attributed current value in contract reads is included in
obstruction analysis, but not silently presented as an authored receipt.
