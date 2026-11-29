# Review follow-up: raw results and independent checks

These archives supplement the review at commit `67f3b876a09f03b767d609d95979c46dd79b19f9`.
They preserve new outputs separately from volumes 01–09. Each archive has a
compressed per-file size/SHA-256 manifest, an inventory and a checksum file.
Creation independently decompressed and hashed every archived member.

| Volume | Completed study | Raw coverage | Compressed size |
|---|---|---|---:|
| 10 | Controlled peer signals (B), existing-trace audit (R) | 49,632 decisions from 2,068 states; calibration separately; independent reanalysis of 2,160 old trajectories | 18,118,251 bytes |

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

## Restore and reproduce

From the repository root:

```bash
git lfs pull --include='backups/2026-11-29-review/*.tar.zst'
(cd backups/2026-11-29-review && sha256sum -c 10-controlled-signals-and-review-audit.SHA256SUMS)
tar --zstd -xf backups/2026-11-29-review/10-controlled-signals-and-review-audit.tar.zst
```

Files restore beneath `results/agensh/signal_replay32_20261128/` and
`results/agensh/review_followup/existing_audit/`. Inspect any existing symlink
destination before restoring. The source cohort additionally requires volume
06 from the earlier archive. See the [protocol](../../experiments/agensh/signal_replay32/PROTOCOL.md),
[results](../../experiments/agensh/signal_replay32/RESULTS.md), and
[review response](../../docs/CLAUDE_REVIEW_RESPONSE.md).

A/A′ and C are not represented as complete in this volume. Later volumes are
added only after their own formal audits and analysis checks pass.
