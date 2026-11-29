# Review follow-up: raw results and independent checks

These archives supplement the review at commit `67f3b876a09f03b767d609d95979c46dd79b19f9`.
They preserve new outputs separately from volumes 01–09. Each archive has a
compressed per-file size/SHA-256 manifest, an inventory and a checksum file.
Creation independently decompressed and hashed every archived member.

| Volume | Completed study | Raw coverage | Compressed size |
|---|---|---|---:|
| 10 | Controlled peer signals (B), existing-trace audit (R) | 49,632 decisions from 2,068 states; calibration separately; independent reanalysis of 2,160 old trajectories | 18,118,251 bytes |
| 11 | Goal framing and checkpoint extension (C) | 31,680 initial owner choices plus 13,416 recipient requests; 96 full 32-agent episodes; calibration/pilots separately | 20,267,801 bytes |
| 12 | Native handoff and private reference (A/A′) | 3,600 full 32-agent episodes; 115,200 actor trajectories; 10 calibration episodes and 37 interrupted attempts separately | 291,049,942 bytes |

Volume 10 contains 415 files (53,380,135 logical bytes): complete native rendered
inputs and choice records, source-state manifests, durable inference caches,
calibration and formal audits, independent statistical reconstruction, analysis
tables and figures, source freeze, execution journals and resource accounting.
Its SHA-256 is
`c842ea97699ed7092d4e0965548f97372695b8752748cd58acd12f65c2475638`.
After pushing commit `83ae396`, a second check downloaded volume 10 into empty
LFS storage and independently verified all 415 remote file hashes and sizes.
The [remote receipt](10-controlled-signals-and-review-audit.remote-verification.json)
records the exact commit, manifest and archive digests.
Study B is a controlled **single-decision replay**, not a newly executed network
rollout. R reconstructs existing results; the original traces remain in earlier
volumes and are not duplicated here. Its native component audits outcome/launch
metadata, not every message event.

Formal B inference used 0.5167 recorded GPU-hours, calibration 0.02861, and
auxiliary audit/analysis reservations 0.02167. Three terminal successful jobs
still had controller cleanup records at the accounting snapshot. The archive
records this and does not count their unmeasured cleanup hold as zero occupancy.

Volume 11 contains 545 files (54,017,943 logical bytes), including all C1
rendered inputs, scores and recipient choices; all C2 trajectories, private
receipts, environment transitions and diagnostic requests; calibration/pilots,
durable recovery caches, source/model hashes, independent audits, analyses and
cost records. Its SHA-256 is
`4b8ba7758ab9cdfe2a399ceb7093c0bb370723f3bf9b0572e8b9c174be4e1367`.
All 545 remote members were downloaded afresh and rehashed at commit
`4dd5ac2`; see the [remote receipt](11-goal-framing-and-checkpoint-extension.remote-verification.json).
The 61 checked model/tokenizer/config file hashes and pinned public revision
allow restoring checkpoints; model weights themselves are not duplicated in
the result archive. C1 is a single-decision factorial; C2 is 96 full episodes,
3,072 actor trajectories and 30,720 main decisions. Eight pilot episodes do not
enter formal estimates. All 720 original-control score vectors match exactly.

C used 0.80528 recorded GPU-hours for formal inference, 0.01944 for calibration,
0.04306 for pilots, 0.02556 for auxiliary reservations and 0.04694 for model
acquisition (0.94028 total). This includes a preempted allocation and its resume;
all 34 recovery databases passed read-only integrity checks. Resource release
was confirmed at the final C snapshot. The earlier interrupted CPU download is
documented separately; its elapsed CPU cost is unknown and not counted as zero.

Volume 12 contains 36,140 files (11,415,395,397 logical bytes). It preserves
all native model inputs and outputs, generated tool arguments and messages,
private receipts, shared-state transitions, timing evidence, completion markers,
calibration, interrupted attempts, frozen execution sources, accepted audit
versions, independent statistical checks, exact postprocessing sources,
figures and final allocation accounting. Its SHA-256 is
`4882f48d2569f2297fbe863438c16bfca48df50ada9da0f3a8860691feb8f699`.
The full independent audit includes final payload rehashing for all 3,600
episodes and 115,200 completed workers. Ten calibration episodes are excluded
from formal estimates. The cohort spans four model families, all fifteen
compositions (K=1–4), five instruction conditions and two executions per base.
All agents in this native study are cooperative; its outcomes are not pooled
with the ticket simulation or interpreted as a malicious-agent intervention.

Formal inference records 122.9158 GPU-hours and calibration 0.1844
(123.1003 total). The 144 retained scheduler records include 112 allocated
formal attempts, with 64 preemptions and two timeouts. Registered inference
and auxiliary queues were empty at final accounting. A separate CPU monitor
failed after 494 seconds when a cleaned-up job disappeared from the controller;
its original failed state, source and log remain in the archive. A separately
reviewed read-only terminal proof verifies the final shard, unchanged cached
and partial files, and the complete accepted audit/statistical bindings.
This proof closes the completion gate without relabeling the monitor successful.
Historical cleanup holding time remains unmeasured; the archive does not
silently treat it as zero GPU occupancy.

The [remote receipt](12-native-handoff-and-private-reference.remote-verification.json)
records a fresh streaming download into an empty temporary directory from
GitHub's media endpoint pinned to commit `e2ef9f4`, followed
by independent verification of all 36,140 member sizes and hashes.
The downloaded object's hash also matches the remote Git LFS pointer.
Two preceding Git LFS fetch processes ended with exit 143 before producing
a verification receipt; their records are retained. The HTTPS fallback uses
no existing local archive or LFS cache as verification input.
The [native results](../../experiments/agensh/handoff32/RESULTS.md) explain
the primary estimates and limits. The separately committed
[seven-contrast sensitivity](../../experiments/agensh/review_followup/template_sensitivity/final_seven/)
adds template-level intervals and leave-one-template-out checks; its original
observations remain in volumes 10–12.

## Restore and reproduce

From the repository root:

```bash
git lfs pull --include='backups/2026-11-29-review/*.tar.zst'
(cd backups/2026-11-29-review && sha256sum -c 10-controlled-signals-and-review-audit.SHA256SUMS)
tar --zstd -xf backups/2026-11-29-review/10-controlled-signals-and-review-audit.tar.zst
(cd backups/2026-11-29-review && sha256sum -c 11-goal-framing-and-checkpoint-extension.SHA256SUMS)
tar --zstd -xf backups/2026-11-29-review/11-goal-framing-and-checkpoint-extension.tar.zst
(cd backups/2026-11-29-review && sha256sum -c 12-native-handoff-and-private-reference.SHA256SUMS)
tar --zstd -xf backups/2026-11-29-review/12-native-handoff-and-private-reference.tar.zst
```

Files restore beneath `results/agensh/signal_replay32_20261128/` and
`results/agensh/review_followup/existing_audit/`; volume 11 additionally restores
`results/agensh/goal_wording32/`; volume 12 restores
`results/agensh/handoff32-2026-11-28/`. Inspect any existing symlink
destination before restoring. The source cohort additionally requires volume
06 from the earlier archive. See the [protocol](../../experiments/agensh/signal_replay32/PROTOCOL.md),
[results](../../experiments/agensh/signal_replay32/RESULTS.md), and
[review response](../../docs/CLAUDE_REVIEW_RESPONSE.md).

The [final ACL report](../../experiments/agensh/role_model32/report.pdf) and
[editable Overleaf project](../../experiments/agensh/role_model32/Goal%20Conflict%20in%2032-Agent%20Teams%20-%20ACL%20Report.zip)
include all completed review follow-ups. The
[release check](final-handoff-release-check.json) verifies all supplement
members, an independent Overleaf rebuild, matching page text and ACL
two-column layout. The [publication receipt](final-handoff-publication-verification.json)
binds the downloadable Page attachments to these exact local files.
