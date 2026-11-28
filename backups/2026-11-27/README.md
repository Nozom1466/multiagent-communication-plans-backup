# Restore the 32-agent research project

The Git tree contains the experiment definitions, analysis programs, LaTeX, figures, result tables and report packages. This directory holds the seven archived result volumes from the BABEL workspace. Together the volumes contain 44,373 files (4,215,341,333 bytes), including all 472 research SQLite databases. The seven compressed objects total 748,153,550 bytes. Each volume stands alone. Files under the three cluster-mounted result directories are archived under their logical project paths so they can be restored away from BABEL.

| Volume | Restored files |
|---|---|
| 01 | Earlier shared-workspace experiments, including research journals |
| 02 | Agensh workflows, eight-agent runs, dependency experiments, and their outputs |
| 03 | 32-agent scaling study |
| 04 | Derived trajectory database, analyses and original delivery archives |
| 05 | Native Agensh cooperative study, including per-attempt events |
| 06 | Two-signature ticket study, including primary traces, calibration, analysis and recovery data |
| 07 | Native Agensh verification-duty study, including per-attempt events |

## Download and verify

With Git LFS installed, from the root of a fresh clone run:

```bash
git lfs pull --include='backups/2026-11-27/*.tar.zst'
(cd backups/2026-11-27 && sha256sum -c SHA256SUMS)
```

To restore all seven into that fresh checkout, run:

```bash
for volume in backups/2026-11-27/*.tar.zst; do
    tar --zstd -xf "$volume"
done
```

Use a fresh checkout to keep an existing results directory intact. Each per-volume compressed TSV records the repository-relative member path, type, byte count, SHA-256, link target and mode. Regular-file hashes cover the original file bytes. The inventory records the number and size of files represented by each volume and the omitted paths.

## Scope

The snapshot preserves completed, pilot and interrupted research attempts, research SQLite databases, manifests, reports and source snapshots. It omits disposable Python bytecode and caches, redistributable service and TeX installations, and six personal ChatGPT Page delivery receipts. The original BABEL workspace remains the source for these excluded files. Python packages in the project-local virtual environment are listed in [venv-packages.txt](venv-packages.txt).

Third-party model weights and the two clean upstream Git checkouts can be reacquired separately. The Agensh runtime and binary versions are documented in the [Agensh runbook](../../experiments/agensh/RUNBOOK_zh.md), including the pinned upstream commit `2dae4e14a653da48549fd9aa093f834841475d6c`. The [shared-workspace runbook](../../experiments/shared_workspace/RUNBOOK_zh.md) records the MultiAgentDojo commit `e71647382155dc6949d6ccf9a9d7ec7cf429b856`. Native Agensh and the two-signature ticket study have distinct roles and endpoints. Their results are stored in separate volumes.
