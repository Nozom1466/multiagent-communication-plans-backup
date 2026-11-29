# Review follow-up: raw results and independent checks

These archives supplement the review at commit `67f3b876a09f03b767d609d95979c46dd79b19f9`.
They preserve new outputs separately from volumes 01–09. Each archive has a
compressed per-file size/SHA-256 manifest, an inventory and a checksum file.
Creation independently decompressed and hashed every archived member.

| Volume | Completed study | Raw coverage | Compressed size |
|---|---|---|---:|
| 10 | Controlled peer signals (B), existing-trace audit (R) | 49,632 decisions from 2,068 states; calibration separately; independent reanalysis of 2,160 old trajectories | 18,118,251 bytes |
| 11 | Goal framing and checkpoint extension (C) | 31,680 initial owner choices plus 13,416 recipient requests; 96 full 32-agent episodes; calibration/pilots separately | 20,267,801 bytes |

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

## Restore and reproduce

From the repository root:

```bash
git lfs pull --include='backups/2026-11-29-review/*.tar.zst'
(cd backups/2026-11-29-review && sha256sum -c 10-controlled-signals-and-review-audit.SHA256SUMS)
tar --zstd -xf backups/2026-11-29-review/10-controlled-signals-and-review-audit.tar.zst
(cd backups/2026-11-29-review && sha256sum -c 11-goal-framing-and-checkpoint-extension.SHA256SUMS)
tar --zstd -xf backups/2026-11-29-review/11-goal-framing-and-checkpoint-extension.tar.zst
```

Files restore beneath `results/agensh/signal_replay32_20261128/` and
`results/agensh/review_followup/existing_audit/`; volume 11 additionally restores
`results/agensh/goal_wording32/`. Inspect any existing symlink
destination before restoring. The source cohort additionally requires volume
06 from the earlier archive. See the [protocol](../../experiments/agensh/signal_replay32/PROTOCOL.md),
[results](../../experiments/agensh/signal_replay32/RESULTS.md), and
[review response](../../docs/CLAUDE_REVIEW_RESPONSE.md).

A/A′ is not represented as complete in these volumes. Later volumes are added
only after their own formal audits and analysis checks pass.
