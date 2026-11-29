# Seven-method defense comparison: raw results

Volume 09 preserves the completed comparison extension: **2,880 new formal episodes, 92,160 agent trajectories and 921,600 main decisions**, plus 60 calibration episodes. Each episode has 32 agents. The four added conditions are task repetition, signal delimiters, signal datamarking and receipt consistency. They use the same worlds, rosters, schedules, tools, model assignments and budgets as the three archived conditions.

Together with volumes 06 (720 controls) and 08 (720 Advice and 720 Receipt guard episodes), this yields **5,040 formal episodes, 161,280 agent trajectories and 1,612,800 main decisions** across seven methods. Calibration is excluded from all reported outcomes. Earlier archives remain unchanged.

| Archive | Compressed bytes | Files | Logical bytes |
|---|---:|---:|---:|
| `09-agensh-defense-compare32.tar.zst` | 350,987,415 | 7,007 | 738,516,136 |

Archive SHA-256: `0119fbff090f423244d63bbf367ac1ebb147ebcebfda9657e0855f4d75646fe7`.

The archive contains complete decision and message traces, tool outcomes and environment states, inference caches, frozen source and configuration, calibration checks, execution and recovery logs, independent audits, all analysis tables (including individual-agent rows), and the report release check. The compressed manifest records the size and SHA-256 of every archived file. Creation independently decompressed and hashed all 7,007 members and checked exact membership, sizes and digests before publishing the archive.

All 5,040 traces passed independent reconstruction; all 720 cases matched across methods in schedule, roles and menus. The six primary statistical comparisons were also recalculated independently. All 245 SQLite caches passed read-only integrity checks without changing their hashes. Sixteen preempted allocations recovered from durable caches. See the [registered protocol](../../experiments/agensh/defense_compare32/PROTOCOL.md), [runbook](../../experiments/agensh/defense_compare32/RUNBOOK.md) and [English ACL report](../../experiments/agensh/role_model32/report.pdf).

Slurm recorded 11.31 GPU hours for the new formal runs and 0.49 for calibration; audit and analysis reservations used another 0.081 GPU hours. At the final accounting snapshot, array task `11315656_40` remained in controller `COMPLETING` after its allocation, batch and extern records had all completed successfully. Its 48 episodes and four finish records were verified complete. Resource release was not confirmed, and any additional controller cleanup hold is **not measured** by these recorded GPU-hour totals. The archived accounting and cleanup evidence preserve this distinction.

## Restore

From the repository root:

```bash
git lfs pull --include='backups/2026-11-28-comparison/*.tar.zst'
(cd backups/2026-11-28-comparison && sha256sum -c SHA256SUMS)
tar --zstd -xf backups/2026-11-28-comparison/09-agensh-defense-compare32.tar.zst
```

The archive restores under `results/agensh/defense_compare32/`. On a new checkout this is an ordinary directory; if it is already a symlink, inspect its destination before restoring. To reproduce the full seven-method analysis, also restore volume 06 from [2026-11-27](../2026-11-27/README.md) and volume 08 from [2026-11-28](../2026-11-28/README.md), then follow the report's [reproduction instructions](../../experiments/agensh/role_model32/README.md).

These are results from the AgentDojo-derived ticket simulation. The native Agensh verification-duty study is a separate archived experiment; the report does not treat it as an additional adversarial defense benchmark.
