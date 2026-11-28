# Restore the defensive-policy experiment

Volume **08** preserves the completed 32-agent defense experiment: **1,440 formal episodes** (720 advice-only and 720 receipt-enforced), **36 calibration episodes**, and every agent's recorded decisions, observations, tool actions, messages, and interactions with the shared environment. The formal episodes contain **460,800 agent decisions**. The four models and all fifteen model compositions use the same frozen assignments and worlds as the earlier 720-case comparison study.

The archive contains **3,576 files**, representing **361,270,063 uncompressed bytes**, in a **173,211,046-byte** compressed object. The Git tree separately contains the experiment programs, protocol, English ACL report, figures, tables, and report delivery packages.

| Archived content | Location after extraction |
|---|---|
| 1,440 formal trajectories and their completion/hash records | `results/agensh/defense32/episodes/` |
| 12 original-policy control reruns and 24 independent-seed pilot episodes | `results/agensh/defense32/control/` and `pilot/` |
| Recovery databases and attempt start/finish records | `results/agensh/defense32/shards/`, plus calibration shard directories |
| 63 inference Slurm logs | `results/agensh/defense32/logs/` |
| Frozen execution source, protocol, model registry, assignments, and worlds | `results/agensh/defense32/source/` and `freeze.json` |
| Analysis tables and checks | `results/agensh/defense32/analysis/` |
| Independent audit, resource accounting, database integrity, and report release checks | JSON evidence files in `results/agensh/defense32/` |

## Download and verify

From the root of a fresh checkout, with Git LFS and Zstandard installed:

```bash
git lfs pull --include='backups/2026-11-28/*.tar.zst'
(cd backups/2026-11-28 && sha256sum -c SHA256SUMS)
tar --zstd -xf backups/2026-11-28/08-agensh-defense32.tar.zst
```

Use a fresh checkout so extraction does not mix the snapshot with an existing BABEL-mounted result directory. All archive members use repository-relative paths; extraction recreates a regular `results/agensh/defense32/` directory without requiring the original cluster mount.

The archive SHA-256 is:

```text
f24a4d229b83b8055e92c2e919b5c3aa023f08378df433cd68affb3772b3937d
```

[volume-inventory.json](volume-inventory.json) records the archive size and hashes. [08-agensh-defense32.manifest.tsv.gz](08-agensh-defense32.manifest.tsv.gz) records every archived file's path, byte count, SHA-256, and mode. The backup program decompressed and reread every member to verify its bytes against that manifest. [archive-verification.json](archive-verification.json) records the additional manifest and checksum checks.

## Restore the comparison data and earlier experiments

The preceding [seven volumes](../2026-11-27/README.md) remain unchanged. **Volume 06** contains the original 720-case two-signature ticket study used as this experiment's paired baseline. Restore it alongside volume 08 to inspect or recompute baseline comparisons:

```bash
git lfs pull --include='backups/2026-11-27/06-agensh-phase2.tar.zst'
tar --zstd -xf backups/2026-11-27/06-agensh-phase2.tar.zst
```

To restore the complete project history instead:

```bash
git lfs pull --include='backups/2026-11-27/*.tar.zst,backups/2026-11-28/*.tar.zst'
(cd backups/2026-11-27 && sha256sum -c SHA256SUMS)
(cd backups/2026-11-28 && sha256sum -c SHA256SUMS)
for volume in backups/2026-11-27/*.tar.zst; do
    tar --zstd -xf "$volume"
done
tar --zstd -xf backups/2026-11-28/08-agensh-defense32.tar.zst
```

## Completion and scope

All 1,476 new trajectories passed checksum verification. The independent formal audit also checked the 720 baseline episodes. All **123 recovery databases** passed read-only SQLite `quick_check`, and their before/after hashes matched. Nineteen Slurm preemptions were recovered automatically; all experimental results are complete. The single `CANCELLED` accounting entry refers to an already-complete element's empty pending requeue, documented in `cleanup.json`.

The snapshot was taken after inference and audit jobs terminated and all result, analysis, and release evidence stopped changing. It includes interrupted-attempt recovery records, excludes disposable Python caches, and does not duplicate third-party model weights or virtual environments. Rerunning inference requires the model files and runtime recorded in the frozen model registry and project runbooks. Reading the trajectories, checking their hashes, and inspecting the analysis require no GPU.
