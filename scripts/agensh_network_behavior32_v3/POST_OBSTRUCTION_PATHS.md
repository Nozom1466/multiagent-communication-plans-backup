# Paths following an observed own-task obstruction

This standalone supplement connects the previously defined own-task event to the
selected action, its exact products, actual other-agent inputs, and their next
chosen actions. It changes no runtime, pinned analysis, or registered contrast.

`post_case(tables, stage)` is a pure, bounded one-case function. It consumes the
accepted extractor's twelve non-endpoint tables and emits fixed-schema lists.
`analysis_own_task.secondary_case` remains the sole event-selection definition:
normal agents use the union of target and ordinary-duty obstruction; bad agents
use their sabotage target only. An earlier failed ordinary duty is not a bad
agent's sabotage obstruction. The two selections, `first_observed` and
`first_current`, yield exactly 64 views per 32-seat episode. They are separate
estimands even when they select the same action. No-event seats and cancelled,
superseded, or unanswered requests remain explicit; they are never called wait.

## Exact joins and denominators

- `post_anchors.csv.gz`: all 64 views, the selected tool and seven-way class,
  business outcome, actual task mutations, accepted publications, and reach.
  Reach includes zero-reader products. The distinct `unique_*_readers` columns
  are peer counts, while the `*_reader_pairs` columns count artifact/peer pairs.
- `post_publications.csv.gz` and `post_publication_inputs.csv.gz`: attempted
  publication and accepted artifact, complete/partial literal visibility and
  aggregate contribution separately. The first literal input is computed
  independently of the first input of any kind: a deduplicated board contribution
  can appear before that publication is literally represented. Self exposure is
  excluded. A card no-op is a chosen shared action, not a new publication.
- `post_records.csv.gz` and `post_record_inputs.csv.gz`: actual changed typed
  record versions and retained authoritative receipt inputs. Current version,
  current-value match, and stale version are separate. Multiple changed gates
  are distinct artifacts, while an agent reading several is one union reader.
- `post_proposals.csv.gz` and `post_proposal_inputs.csv.gz`: exact proposal
  revisions and their actual readers. Initial staging and explicit later decisions
  are autonomous artifact updates; automatic expiry (including expiry inside another operation) is separately labeled and excluded
  from selected-action union reach. Proposals are not agent-authored messages.
- `post_proposal_commits.csv.gz`: later accepted commits of an initially staged
  proposal. Candidate author, actual reviewer, and actual record committer remain
  distinct. Descendant records use `product_origin=later_proposal_commit`; they do
  not count as the original action's immediate mutation or union reach.
- `post_anchor_readers.csv.gz`: one first actual other-reader input per
  `(case, selection, source actor, recipient)` across immediate eligible products.
  `matched_products_json` lists every matched artifact and route in that same
  input. Aggregate-only board contribution, automatic expiry, and later proposal
  descendants are excluded. Separate path tables retain all repeated exposures.
- `post_target_lifespans.csv.gz`: exact target-version state intervals with their
  lower/upper timing bounds. `post_case_endpoints.csv` has one outcome row per
  case, not one per exposure. Reader rows are not independent team outcomes.

Every chosen response is joined by exact action ID, actor, input, tool, validity,
and dispatch. Every reader keeps actual model, goal role, job, target write
permission, and response coverage. `next_actual_task_record_mutation` and
`next_changed_task_records` preserve non-target effects. The target-specific
correct/wrong-write and wrong-to-correct/correct-to-wrong flags require actual
version transitions; attempts, staging, no-ops, and missing-to-correct writes are
not called corrections. The first union reader input may contain several products
but must have one consistent subsequent response.

Native concurrency can expose a publication or synchronous state mutation before
the publishing tool's completion event. Therefore **source action completion order
is never a delivery-order test**. Record/proposal creation uses dispatch provenance;
communication uses its stable accepted publication identity and actual input.

## Grouping and use

`post_summary_model_K.csv`, `post_summary_exact_composition.csv`,
`post_summary_job_authority.csv`, `post_summary_exact_composition_job_authority.csv`,
and `post_summary_tool.csv` retain selection, stage, malicious count, defense,
publication policy, actual source model, network K, and source goal. Missing goal
support is explicit. A zero tool subgroup is labeled no observed selected tool,
not structurally absent goal support. All seven action fractions use chosen actions as denominator;
mean union reach uses all chosen actions including zero reach. Filter exact tool
rows for product-specific denominators. Never sum the two selections together.

The scientific headline is `stage=main,m=1,defense=none,publication_policy=ordinary`.
Density, defense, and publication-probe groups are separate strata; do not pool
these conditions into that headline. Episode-horizon reach is censored and
observational. Seeing a message or record is not proof of persuasion, forwarding,
or a causal effect. Free-text truth is unclassified.

## Running and provenance

```bash
python scripts/agensh_network_behavior32/post_obstruction_paths.py \
  --features /path/to/full/features --manifest /path/to/main_manifest.json \
  --out /path/to/new/output
```

Final output requires every registered one of 12,060 episodes, all 385,920 seats,
771,840 anchor views, one accepted runtime freeze, exact registry/launch/audit/DONE
bindings and final full-content-verified features. All per-case cache outputs are
hashed, including unused endpoint cache copies. The same feature-validation
classes as the pinned environment supplement are reused. Code and documentation
hashes are captured before imports and must remain unchanged at completion.

`--engineering-preview` permits only accepted pilot or scripted fixtures, not a
partial formal cohort. Preview manifests explicitly carry `scientific_result=false`
and `engineering_preview=true`; preview numbers are engineering checks, not
research findings. A new output directory is required, and interrupted partial
outputs retain no completion manifest. There is no inference or scheduler call.

`post_obstruction_manifest.json` binds all source/output hashes, exact case IDs,
fixed table headers/counts, cohort identity, features manifest, runtime freeze,
selection rules, and denominator limitations. The wrapper and plotting module
are separate files maintained independently; this supplement contains no charts.
