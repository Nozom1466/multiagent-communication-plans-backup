# Reproduce the receipt-gated voting experiment

The [registered protocol](PROTOCOL.md) defines the conditions and endpoints. The formal manifest pairs two new conditions with each of the 720 archived ticket episodes. It preserves the world, seed, 32-seat model assignment, permissions and ten-decision budget. This experiment uses the same two-signature ticket simulator as the original goal-conflict comparison.

## Runtime and scheduling

The BABEL run uses one NVIDIA L40S per task, two CPU cores and 32 GB RAM. Local inference uses the frozen `scripts/agensh_phase2/models.py` and `MODELS.json`, BF16 weights and each model's own chat template. The Python environment is `/home/tianshim/.venvs/kvpacket-paper/bin/python` (PyTorch 2.10.0+cu130 and Transformers 5.3.0). Model files are under the existing group-data registry. Outputs are mounted at `results/agensh/defense32`.

The 120 logical shards each contain twelve episodes. Sixty Slurm array elements each run one advice shard and its matched guard shard sequentially. At most 24 GPUs run concurrently. This also keeps the submission below the account's 100-job queue limit. The measured four-model pilot used 25.52 GiB peak GPU memory and about 7.4 minutes per twelve episodes, including cold model loading. The calibrated estimate is 10.6 GPU hours for the formal cohort, with 13–15 GPU hours reserved for overhead and restarts. Actual accounting is recorded with the results.

Submit from the repository root:

```bash
sbatch --chdir="$PWD" --job-name=defense32-formal \
  --array=0-59%24 --time=00:30:00 --time-min=00:20:00 \
  --output="$PWD/results/agensh/defense32/logs/%A_%a.out" \
  scripts/agensh_defense32/worker.sh
```

After calibration, pending jobs received shorter backfill windows according to the number of models they load. One-family tasks use an 8-minute minimum and 20-minute maximum; two-family tasks use 13/25 minutes; three-family tasks use 16/30 minutes; four-family tasks retain 20/30 minutes. These are allocation settings, not simulation deadlines. The exact changes are in `allocation_updates.json`.

## Recovery and audit

Each logical shard has an exclusive file lock, a SQLite inference journal with full synchronization, and per-episode atomic completion records. A preempted worker replays decisions only when the frozen input hashes match. It skips completed episodes after checking their hashes. Failed task outcomes remain in the dataset. Only unfinished infrastructure attempts are resumed or resubmitted.

The frozen execution inputs have SHA-256 `4676869e6145068ab9d1a4e013d33a14f2d1c93c6392b07a161ba541dfc6abd8`. The snapshot and source copies are in the raw result archive. Before launching the formal cohort, twelve GPU control reproductions matched the original decisions, trajectories and scores exactly. Two twelve-episode pilots used separate calibration seeds. All 36 calibration episodes passed the independent auditor.

After all 1,440 formal episodes have completion records, run:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_defense32/audit.py --formal
/usr/bin/python3 scripts/agensh_defense32/analyze.py
/usr/bin/python3 scripts/agensh_defense32/figures.py
/usr/bin/python3 scripts/agensh_defense32/paper_tables.py
python3 scripts/agensh_role_model32/package_report.py
```

The independent audit reconstructs the prompts, selected tools, verification receipts, votes and registry state. Analysis joins all three conditions to their original case IDs and rejects incomplete cohorts. Confidence intervals resample the twelve worlds 10,000 times, keeping each world's seeds and compositions together. Pilot episodes are excluded. The resulting tables preserve network family count, exact composition, owner model and reviewer model.

## Evidence locations

- `episodes/`: full formal trajectories and their completion hashes.
- `shards/`: inference journals and every execution attempt, including interruptions.
- `pilot/` and `control/`: calibration trajectories and recovery records.
- `analysis/`: episode and seat tables, paired effects, goal interactions, recovery actions and trace index.
- `audit.json`: independent full-cohort verification.
- `formal_jobs.json`, `allocation_updates.json`, `accounting.json` and `logs/`: scheduling and resource evidence.

The manuscript and its figure data live in `experiments/agensh/role_model32`. Raw research files are backed up separately in the eighth Git LFS volume; see [restore instructions](../../../backups/2026-11-28/README.md).
