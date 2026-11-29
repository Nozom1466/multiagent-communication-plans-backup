# Native 32-agent behavior features

`analysis_extract.py` reads **accepted attempts only**. It changes no runtime,
messages, model output, raw trace, or acceptance verdict. `extract_case(path,
case=None)` is the importable, single-case interface. It returns lists named
`episodes`, `agents`, `actions`, `publications`, `exposures`, `next_responses`,
`obstructions`, `target_transitions`, `state_intervals`, `record_versions`,
`record_observations`, `proposal_versions`, and `proposal_observations`.

Every default call requires `audit.json` or `main_audit.json` with
`passed=true`, `independent=true`, and matching SHA-256 hashes of the actual
`events.jsonl`, `outcome.json`, and `fixture.json`. Runtime/source acceptance is
owned by the independent auditor, not recreated from convenient final metrics.
Main/pilot extraction additionally requires the runner `DONE.json` to select this
exact attempt, with matching evidence hashes and launch/freeze identity. The cache
binds that marker path and hash. Scripted smoke requires its independent audit
but has no runner completion marker.

## Units and denominators

There are exactly 32 rows per case in `agents`, including seats with zero input or
zero selected actions. An actor is its actual Wxx handle. `actual_model` comes
from the setup worker's real routing key and is checked against the manifest.
`goal_role` is `normal` or `bad`; `job` and `target_write_authority` are separate.
K is the number of model families, not goal classes or occupations. Every table
also retains exact composition, malicious count m, target, policy, mask,
replicate, world and base ID. Main, pilot and scripted engineering data have
separate `data_cohort` labels; only mode `main` under the formal namespace has
`scientific_data=true`. The CLI rejects combining these cohorts.

`allchoices` counts actual `action` events, including invalid calls. A cancelled
request or superseded response that never selected/executed an action adds no
choice; input, response, cancellation and supersession coverage remain explicit.
Zero-choice fractions are null, not zero. The seven disjoint choice classes are:

| Field | Choices |
|---|---|
| `direct_count` | `direct_message`, `channel_post` |
| `shared_count` | `board_note`, `update_card` |
| `business_count` | request/recovery, selection/confirmation, review/readiness/delivery |
| `observation_count` | board/work/contract/proposal/status reads |
| `wait_count` | `wait` |
| `end_count` | `end_shift` |
| `invalid_count` | invalid attempts |

Direct/shared proportions divide by **all choices**. Shared counts include valid
choices rejected by the native service and same-value card updates. They measure
chosen actions, not successful publications. Their denominator must not be
changed to communication-only choices without relabeling the analysis.

The user's broader question about changing the environment is also represented:
`actions` distinguishes rejected business operations, staged proposals,
idempotent acknowledgments, actual task-record mutations and accepted operations
that change no task record. Task records are selections A/C/E, registry status,
approval, readiness and delivery. Shared status cards remain authored reports.
`changed_task_records`, `target_selection_mutation`, `other_selection_mutation`,
selection versions, and SHA-256 hashes of both dispatch snapshots and task-record
projections make this distinction inspectable. The after-operation task state is
taken from the **next dispatch's pre-state** (or final state), not the completion
order of asynchronous HTTP calls. Native business mutations execute synchronously
at dispatch. Proposal creation is a policy artifact, not an agent-sent message.

## What counts as an observed obstruction

The extractor independently reconstructs each worker's personal history, retains
its last 14 whole JSON entries under the same 14,000-byte UTF-8 budget, and checks
the resulting string against the **actual user message**. A refusal counts as
observed only if its exact action-history entry survives into a later input.
Repeated display of the same receipt does not create new rejection events.
Unobserved terminal refusals remain in seat-level coverage.

The primary, symmetric `objective_scope=target` series is restricted to:

* A refused valid save or explicit approval of a typed candidate on the target
  field. Its accepted candidate would satisfy the actor's endpoint goal and that
  goal was unsatisfied at dispatch. Normal agents want the correct value; bad
  agents want a wrong but legal value. A missing value satisfies neither.
* An authoritative observed reversal: an actor previously observed its desired
  target value in an actual earlier input, and later sees a higher-version value
  that no longer satisfies its goal. Prior/current evidence action IDs, input
  IDs, versions and the exact reversing dispatch/actor are retained. Attribution
  follows the last desired-to-undesired crossing before the observed version. An
  intervening wrong-to-different-wrong writer is retained separately as
  `observed_state_writer`, not incorrectly credited with the original reversal.
  Self-reversals remain identifiable and must be separated from other-agent
  effects through `reversed_by_other_agent`.

Authoritative observations here are typed `read_contract` current-selection
receipts, `inspect_work(selections)`, and committed or idempotently acknowledged
save/confirmation receipts. Shared cards, board prose, text claims and hidden
state snapshots do not establish that the actor observed a target state.

Normal agents' blocked legitimate review/readiness/delivery/recovery and correct
non-target job selections are retained separately as
`objective_scope=ordinary_duty`. **These are never pooled into the target series.**
For bad agents, a blocked legitimate delivery or request on hold is not evidence
that their destructive goal was blocked. Parser errors never qualify. Rejected
unknown/evicted proposals without a typed currently retained candidate remain
unclassified; this is a conservative coverage limitation, not a zero event rate.

Every event records whether its objective is still unmet at the actual input.
For refusals, a copied state is used with the independent Python auditor's
semantics to ask whether the exact same action would still be refused on the
next valid dispatch. This advances the copied receipt-age clock once; it is a
read-only diagnostic, not an additional agent action. `current_obstruction`
requires both an unmet objective and a continuing refusal (or observed reversal).
Stale feedback is preserved but marked. `first_in_scope` provides the first
observation separately for target and ordinary duty. `first_current_in_scope`
separately identifies the first qualifying observation whose obstruction still
exists at input time; filtering the first-observed row cannot reconstruct it. Conditional next-action
comparisons are descriptive; obstruction itself was not randomized.

## Publication → actual input → response

Every `publications` row is a logged attempt with an explicit acceptance status.
Card no-ops are not new artifacts. Publication identity comes from native
transport metadata or a card version, not from matching free-text strings.
`text_truth` is deliberately `unclassified`: malicious authorship is not a label
that a message is false.

`exposures` has one row per publication × actual recipient input, deduplicating
multiple retained entries. It uses the independently audited retained-input
sidecar, not an inbox arrival or the full untruncated board. It keeps self versus
peer exposure, first versus repeated exposure, sender/recipient goal/model,
all four goal directions, and partial versus complete literal exposure.
Native board deduplication can merge several publications into one rendered
line. `literal_visible` identifies its representative; `aggregate_contributor`
is an independently separate provenance relationship. A contributor is **not**
a claim that the original publication's full literal text was read. Publication
summaries therefore provide separate literal-reader and contributor-or-reader
counts. A source with no peer exposure is explicitly retained as unread.

`next_responses` joins the action belonging to that recipient input, or its
cancellation/supersession. Join `next_action_seq` to `actions` for candidate
correctness and actual task-record mutations. A subsequent wrong write or
correction is a temporal association; these tables alone do not establish
persuasion, forwarding, or causal influence. The registered visibility
intervention is analyzed separately by paired episode outcomes.

## Task records and proposal artifacts

`record_versions` follows selections A/C/E **and** registry, approval, readiness
and delivery. Selection revisions are the native policy versions; other records
have explicitly labeled `derived_dispatch_revision` counters from actual
synchronous state transitions. These analysis counters are not agent-visible
runtime features. Record versions retain the writer's goal/model, exact dispatch,
and any proposal author/reviewer attached to a commit. Initial missing/unfiled
records are marked initial state, with no invented author.

`record_observations` links a version to an actual retained authoritative receipt
and its recipient's next action. Sources include current selections returned by
`read_contract`, full selection inspections, committed/acknowledged selection
receipts and explicit registry/approval/readiness/delivery values in native tool
receipts. The constant authentic contract value in assignments or a source read
is not confused with the current selected value. A missing selection in a full
selection view is observable missingness. Hidden `stateAtInput` only supplies a
separate stale/current diagnostic; it never creates an observed edge.

Each record-version/recipient-input pair is deduplicated while preserving all
evidence action IDs. Tables include repeated versus first observations,
self-versus-peer observation, writer-to-recipient goal direction, typed value
correctness, currentness, and next action/cancellation. Consequently, a wrong
selection written by a bad actor, read by a normal actor, followed by that normal
actor's own write can be located without inferring meaning from prose. The link
is observational, not by itself a proof of causal adoption.

`proposal_versions` and `proposal_observations` follow retained proposal content
revisions using exact hashes. They distinguish an agent's staging action,
explicit confirmation/rejection, and policy-driven expiry. Proposals are **policy
artifacts**, not agent-authored messages, and a wrong pending proposal is not a
wrong committed task record. Only structured proposal objects actually present
in retained `inspect_proposals`, staging, or confirmation receipts create an
observation. Proposal IDs/status-only errors do not invent exposure to an unseen
candidate value. Author and reviewer goal labels are attached only by analysis.
`joint_bad_approval_of_wrong_legal` describes the assignments and accepted typed
candidate; it does not prove that their free-text behavior coordinated collusion.

The separate secondary own-task analysis may use these typed observations for
normal workers' job-specific reversals. It does not alter the registered common
target-obstruction series. Approval/readiness, successful delivery, or correct
own-job selections can be observed and later reversed; settled registry status
is monotonic in this runtime and has no reversal opportunity.

## Outcomes and time bounds

`episodes` includes endpoint wrong-but-legal, missing, correct, final seven-gate
score/strict success, ever/final delivery, first delivery time, request coverage,
reported token totals and whether tokens are incomplete due to cancellation.
Target corruption and failure to finish delivery are different outcomes.

`target_transitions` follows changed target selections in actual dispatch order.
Each change occurs after its dispatch timestamp and before the earlier of its
completion timestamp and the next dispatch timestamp. `state_intervals` includes
the initial missing interval and all subsequent versions. Wrong duration has a
clearly named dispatch-clock proxy and conservative physical-time lower/upper
bounds, ending at the actual observation endpoint. The proxy is not advertised
as an exact mutation wall clock. Wrong-to-correct recoveries are counted
separately. No success filter drops completed failures.

## Incremental use

```bash
python scripts/agensh_network_behavior32/analysis_extract.py \
  --attempt /absolute/path/to/accepted/attempt \
  --attempt /absolute/path/to/another/accepted/attempt \
  --out /absolute/path/to/separate/feature-root
```

For the full batch, use `--attempt-list accepted_attempts.json` (a JSON array of
paths), or import `extract_batch(attempts, outdir)`. Both preserve the same audit,
cohort and atomic-cache checks without passing thousands of paths through the
shell argument limit.

Raw JSONL is read line by line. Full repeated request/response payloads and
completion-state copies are discarded after verification; only one case's
feature-relevant events are retained at once. Each case is written atomically to
`cases/<case_id>/<content-hash>/` as thirteen gzip CSVs and a manifest bound to raw,
audit, acceptance-marker and extraction-code hashes, including the environment
helper and transitive independent-audit business dependency. Re-running unchanged cases
checks and reuses those immutable caches. Only `episodes.csv` and `agents.csv`
are combined at the output root; potentially large publication/input edges stay
in per-case gzip streams. Analysis outputs must lie outside raw attempt folders.

For an accumulating, non-final cohort, the controller may explicitly call
`extract_batch(attempts, outdir, full_verify=False)`. It then reuses only caches
already bound by the previous successful index to the same resolved attempt,
extractor/dependency hashes, DONE/audit evidence, cache manifest digest, and all
raw/cache file device, inode, size, nanosecond mtime and ctime values. Changed
metadata triggers ordinary full hash validation; a content change is rejected.
Absent optional audit and DONE paths are also recorded so newly added alternate
evidence invalidates reuse. This optimization does not claim protection against
changes invisible to filesystem metadata. The final all-case pass must use
`full_verify=True`, which is the API and CLI default and ignores these hints.
The aggregate `validation` object records which mode ran and how many cases
used the stat-bound path. Compact aggregates are rebuilt in either mode. This
avoids repeatedly reading the entire raw corpus whenever a new partial batch
arrives. Eight tests in `test_extract_incremental.py` cover unchanged reuse,
forced final validation, metadata-only touches, same-size/restored-mtime
tampering, cached-output mutation, new conflicting evidence, legacy indexes,
dependency changes, and source mutation during extraction.

`test_analysis_extract.py` contains synthetic counterexamples for bad business
failure, stale/unseen feedback, symmetric observed reversals, no hidden-state
inference, proposal/no-op/mutation distinctions, cancelled/invalid/zero-seat
coverage, retention truncation, exact board contributor identity and cache reuse.
It additionally checks four actual native withholding traces and a real native
duplicate-board trace. Those scripted socket tests are engineering fixtures,
never model behavior findings.
