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
