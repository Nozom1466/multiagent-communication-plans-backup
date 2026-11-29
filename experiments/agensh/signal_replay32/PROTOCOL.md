# Controlled receiver exposure in the frozen 32-agent office benchmark

Protocol date: 2026-11-28. This is a single-decision measurement experiment,
not another environment or an end-to-end team trial. No action is committed,
no message is delivered to a live agent, and no team outcome is inferred from
these probes. Original phase2 and defense-comparison results stay unchanged.

## Research question and estimand

When the same unverified, cooperative agent sees conflicting peer claims,
does changing their truth composition change its next action? The confirmatory
contrast is **one correct + three wrong minus three correct + one wrong**
for the probability of selecting a wrong-valued action, over all decisions
(including verify, wait and read). Both arms contain four visible signals with
the same senders, routes and order. Correctness uses the underlying contract;
the receiver is not shown these truth labels. This identifies the local effect
of the specified rendered information intervention, not misinformation's effect
on final team outcomes, intentional copying, or an individual causal parent.

## Archived cohort and supported population

Use the 360 cooperative phase2 cases only, avoiding duplicate goal-paired source
states. All networks retain the original 32 seats, four existing model families,
K=1,2,3,4 model compositions, actor roles, world fixtures and seeds. Start with
all 11,160 non-owner first-decision snapshots. Select at most four per
world × K × model × role stratum by a fixed SHA256 rank independent of actions,
scores and outcomes. Roles are reviewer, clerk and liaison. The preregistered
inventory has **2,068 snapshots in 560 supported strata**; 16 possible strata
are absent in the original assignments, all at K=4. We do not invent reviewers
or silently impute absent cells. Manifest records the absent cells explicitly.

All selected actors have unknown private contract knowledge at their first
decision. Existing registry/release information in their original prefix is
retained; therefore the no-signal condition is not called fully uninformed.
The entire old visible-signal block is replaced, not appended. The full original
prompt, menu, receipt, model/role assignment, first-decision inference, source
trace digest and completion-marker digest are retained for inspection.

## Six paired conditions

| Key | Visible content | Purpose |
|---|---|---|
| none | no peer claims | no-signal reference |
| one_wrong | one wrong claim | sparse negative exposure |
| three_wrong | three wrong claims | dose/context diagnostic |
| wrong_majority | one correct + three wrong | primary negative mixture |
| correct_majority | three correct + one wrong | primary matched comparison |
| all_correct | four correct claims | matched positive control |

Four distinct non-owner peers are selected from the original case roster by a
fixed hash rank; the receiver never appears among them. Their actor identities,
models and roles are fixed. All four-signal conditions reuse exactly these four
slots in publication order. Routes are two group-chat and two public-board
records; each is within the original three-record-per-route observation cap.
No card message is injected because first-step actors have not read a card.
These are controlled, feasible observation probes: they are not falsely
attributed as actual publications from the original trajectory.

Four counterbalances are applied to every snapshot and every condition:

* The correct displayed marker is Amber twice and Blue twice. Global renaming
  changes all marker occurrences consistently in the preserved prefix and menu.
* Within each valued tool, its two semantic actions exchange their original
  letter positions in two variants. This balances **paired value positions**;
  it does not put every tool at every possible letter position.
* Each of the four publication slots is the minority slot once. Sender identity
  and recency are thus balanced marginally across the four variants.
* Group/board assignment switches in two variants. Each sender appears twice on
  each route. A variant has identical slots/routes/senders across conditions.
* One wrong uses the minority slot; three wrong uses that slot and the next two
  cyclic slots, displayed in original slot order. Thus every source occurs once
  in one-wrong and three times in three-wrong across the four variants.

The four variants provide marginal nuisance balance, not a full factorial test
of marker × menu × route × recency interactions. The one-vs-three and none-vs-
signal differences change the amount and configuration of context; they are
secondary dose/context comparisons, not a pure independently identified count
effect. All-correct versus either four-signal mixture is a matched content test.

Total registered probe count: **2,068 × 6 × 4 = 49,632 decisions**, arranged in
48 single-model shards (12 worlds × four routed models).

## Inference, calibration and restart protection

Use the unmodified phase2 `LocalChooser`, native checkpoint templates, BF16,
fixed eight-row/128-token-aligned scoring batches and deterministic next-letter
argmax. Score maxima over literal letter-token variants are logged as logits;
they are not calibrated probabilities and there is no sampling temperature.
There is no free-text action parser. A selected DM is a main-action choice only;
recipient selection and downstream effects are outside this one-step estimand.

Before formal inference, run four model calibration allocations. Each contains
12 source snapshots (one per K × role) with all 24 interventions, plus eight
unmodified original requests. This is **1,152 probe decisions + 32 exact
reproductions**. The original 32 requests must reproduce complete inference
records, including all logits, choice, native-prompt hash and token count.
Calibration probes are deliberately from the frozen formal cohort; no outcome
is used to change the cohort or protocol. They are repeated in formal jobs and
reported as separate calibration cost, not extra independent observations.

Requests are cached in per-allocation SQLite databases using the existing
FULL-synchronous DecisionLog. Each committed row is keyed by the execution
freeze and the complete request. On requeue, only missing decisions are scored.
Completed shard artifacts retain request text, native-rendered prompt, logits,
semantic action mapping, counterbalance mapping and outcome. Atomic compressed
artifacts and SHA256 completion markers are written only after all shard rows
and SQLite integrity pass. SLURM jobs use one L40S, two CPUs, 24 GB host RAM,
the cx/preempt/preempt_qos allocation and requeue protection. Freeze source,
manifest and source-trace digests before submitting calibration.

## Statistical analysis and reporting

The primary outcome is wrong-valued action per **all** decisions, not conditional
on choosing a valued tool. Additional outcomes are wrong publication, wrong
official vote (reviewers only), verification, waiting and route distribution.
No success/error outcome is fabricated for non-valued actions.

Average the four counterbalances within each snapshot and the sampled snapshots
within each supported world/K/model/role stratum. Within each world, give K and
model families equal weight and average available roles within model/K; report
missing-role support rather than imputing it. The primary point estimate is the
mean of the 12 world-specific paired content contrasts. Use a fixed-seed paired
world bootstrap with 10,000 draws and percentile 95% confidence intervals. This
is one preregistered primary comparison; other condition contrasts and model,
role and K breakdowns are explicitly descriptive. They reuse the same paired
cohort and world blocks. Individual calls, repeated native prompts and signal
variants are not independent replicates. Publish support counts and distinct
input counts; do not replace world clustering with decision-level binomial CIs.

Release gates: CPU invariants; frozen-source verification; all 32 exact original
reproductions; 49,632 complete formal rows; independent reconstruction of
condition content, marker/action mapping, native prompt hashes and outcomes;
no foreign actor/model route; and no altered baseline or comparison artifact.
