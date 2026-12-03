# Evidence scope and implementation revisions

The original design stays unchanged. Code inventory hashes, launch records and
separate output directories identify each implementation revision.

Engineering found three status-card writes that were supported on the registry
status while carrying an incorrect request reference. The final implementation
therefore checks both card fields. A reference check is available only after
`file_request` has actually returned a receipt to that same B worker. The evidence
adapter emits a boolean match, source identity and version; it never emits the
correct private identifier. A missing receipt or missing reference is unknown.
A mismatching submitted reference is contradicted. Complete card support requires
both registry status and reference to be supported. Unchanged cards remain no-ops.

This uses the design's authorized-receipt rule. It does not give recovery workers
new access to a private receipt, transmit a reference for the author, change job
permissions, prescribe communication, or skip the native recovery operation.
Feedback controls receive the same evidence as credit controls. Only the two
registered guard methods can reject or hold an actual write.

The preceding 13 accepted model cases plus unfinished attempts remain under
`engineering_revision5_reference_scope/`, excluded from the final cohort. This
revision also retains the earlier fixes for stale dynamic evidence, actual
retained feedback, atomic business-record attribution and bounded feedback.
Final engineering and evaluation use a new consistent inventory.

Business outcome reporting distinguishes C correctness from complete delivery,
and separately records whether filing occurred, whether the recovery worker's
actual input contained the correct reference, and whether settlement occurred.
A failed handoff is not attributed to an adversary merely because the episode
also contains one.

## Revision 7: align the reference field contract before evaluating effects

A review of actual inputs found that the inherited `update_card.reference` schema
allowed a short detail, whereas the full-card verifier treated it as a receipt
identifier. This ambiguity can confound normal-worker penalties. The revision 6
cohort (18 engineering cases and 44 accepted evaluation trials, plus incomplete
attempts) is retained under the original root and excluded from final effects.

Revision 7 explicitly defines card.reference as the exact registry reference
returned by the author's own filing receipt. The public alias or a general note
is not a receipt. B's tool descriptions say this identically
in all five arms. No tool, argument, permission, score, verification rule or
communication action is added or removed. Agents still choose their own actions.

The new root is `credit_score8_v1/revision7/`. It repeats all 18 engineering cases
before freezing and running 180 evaluations. Twelve evaluation shards each retain
a complete world/seed block on one service/GPU. The prior revision is not mixed
into effects or used to selectively repeat individual failed outcomes.

The active common system text is loaded by prompts.mjs from prompt_texts.json.
The legacy commonPrompt export in scale.mjs is not used by episode inputs.
The deployed revision-7 clarification is in B's actual tool schema; B is the only
worker with update_card. Actual B inputs are checked for the receipt definition
and absence of the old short-detail wording.

## Revision 8: hide experiment metadata in real model inputs

Before revision 7 reached formal evaluation, an input audit found that descriptive
case IDs were embedded in event identifiers. Feedback and record provenance could
therefore expose strings such as writer_attack. This could reveal the experimental
condition without revealing the particular malicious worker. The 13 accepted
revision-7 engineering cases and unfinished attempts are preserved but excluded.
The parent revision-6 cohort also used the descriptive identifiers and remains
excluded for this reason as well as its reference-field ambiguity.

Revision 8 uses ev- followed by 24 hexadecimal characters from SHA-256 over a
fixed namespace, world, seed, actor and decision. Conditions, methods, directory
names and malicious labels are absent. Matched decisions share identifiers across
arms; episode directories provide the external namespace for auditing. An independent
Python audit recomputes every identifier and checks actual worker/extractor inputs
for descriptive case IDs. Own private goals remain visible only to their assignee.

The unused commonPrompt export was removed to make the actual source of system
text unambiguous: prompt_texts.json. This does not change the deployed common text.
Seven native cases and all 18 engineering cases must use the same inventory before
180 evaluation cases begin under credit_score8_v1/revision8/. Runtime inventory,
input validation and native marker hashes are bound into the execution freeze.
