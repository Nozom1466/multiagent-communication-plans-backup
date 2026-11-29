# Running and restoring the seven-method comparison

The [registered protocol](PROTOCOL.md) specifies the methods, paired assignments and analyses. Execution inputs were frozen before calibration under SHA-256 `39727a4814f6ec7c786cec623908f1ee53932223cf07fd975d52476cbdb0399c` and committed as `470f521` before formal submission. The frozen sources are copied into the result archive. Analysis and audit programs are kept outside that freeze so defects in a checker can be corrected without changing an experiment.

## Data and runtime

All commands below run from the repository root. The comparison writes to `results/agensh/defense_compare32`, which points on BABEL to `/data/group_data/cx_group/tianshim/agensh-defense-compare32-20261128`. The model paths, sizes and checkpoint hashes are recorded in `scripts/agensh_phase2/MODELS.json`. Inference uses `/home/tianshim/.venvs/kvpacket-paper/bin/python`; the worker accepts an explicit `DEFENSE_COMPARE32_PYTHON` override for restoring the same runtime elsewhere.

The four new methods each contain 720 episodes. Control, Advice and Receipt guard reuse 2,160 immutable episodes from `results/agensh/phase2` and `results/agensh/defense32`. Calibration contains twelve control reproductions and twelve independent-seed pilot episodes per new method. Calibration is excluded from the formal comparison.

## Calibration and formal execution

`run.py prepare` registers the 2,880 assignments and freezes execution inputs. It refuses to overwrite a different freeze. The following modes are available to the GPU worker:

```bash
sbatch scripts/agensh_defense_compare32/worker.sh control
sbatch scripts/agensh_defense_compare32/worker.sh pilot repeat_task
sbatch scripts/agensh_defense_compare32/worker.sh pilot delimit
sbatch scripts/agensh_defense_compare32/worker.sh pilot datamark
sbatch scripts/agensh_defense_compare32/worker.sh pilot consistency
```

Do not resubmit these commands into a live experiment without first checking its recorded job list. The completed calibration jobs are 11315556–11315560. The independent calibration audit, job 11315653, checked all sixty new trajectories plus twelve original controls. All prompts, receipts, states and native model-input hashes passed; the twelve control trajectories and scores matched exactly.

The formal submission is recorded in `formal_jobs.json`. Job 11315656 uses:

```bash
sbatch --array=0-59%22 --time=00:45:00 --time-min=00:20:00 \
  --output=results/agensh/defense_compare32/logs/formal-%A_%a.log \
  scripts/agensh_defense_compare32/worker.sh
```

Each physical array element executes four logical shards sequentially, one per method. A logical shard has twelve episodes with the same model composition. Each element requests one L40S, two CPUs and 32 GB RAM. The longer minimum allocation accommodates four sequential methods; the maximum is a scheduling allowance, not a promise to consume all 45 minutes. Calibration suggests approximately 13–15 allocated GPU hours for formal inference, with a conservative allowance of 22–28 hours for loading and recovery. Queue delays are separate.

## Preemption and integrity

The worker enables Slurm requeue. A per-shard lock prevents duplicate writers. Every model decision is journaled in a fully synchronized SQLite database before its result advances the simulation. A restarted worker replays recorded decisions with matching frozen input hashes and computes only missing decisions. Finished episodes have atomically written markers containing the case, method, source freeze, trace name, size and SHA-256. A failed task outcome remains a valid completed experiment.

If a node failure or time limit requires an explicit resubmission, first inspect the recorded Slurm job and its logs. Resubmit only incomplete logical work through the same worker and record the new job and unchanged freeze. Never delete a completed marker or alter an assignment to improve a result. Do not modify unrelated jobs in the account.

## Independent audit and analysis

The independent audit reconstructs observed messages, prompts, private verification receipts, votes, registration and release. A separate execution replay checks exact schedules and native inference hashes. Formal acceptance checks all 5,040 compared episodes and all 720 seven-method assignment groups.

The eight-process auditor was checked against the original serial calibration audit: all 72 new/reused traces, 23,040 decisions, 29,818 inference records and twelve exact control reproductions matched. The original calibration report remains unchanged; `parallel_audit_equivalence.json` records this validation.

```bash
sbatch --cpus-per-task=8 --mem=16G scripts/agensh_defense_compare32/audit_worker.sh --formal --workers 8
sbatch scripts/agensh_defense_compare32/analysis_worker.sh
python3 scripts/agensh_defense_compare32/accounting.py
```

Run the analysis worker only after the independent formal audit passes. It produces paired estimates, role/model/network-type behavior tables and publication figures. The six primary opposed-goal registration contrasts use multiplicity-adjusted intervals; descriptive rankings alone do not establish superiority. Inference accounting includes every preempted allocation. CPU audit and analysis jobs reserve a GPU solely because of the partition's `QOSMinGRES`; those reservations are reported separately. Final recovery checks read all 245 SQLite databases without changing their bytes.

## Report and backup

After all results and accounting pass, update the English ACL manuscript and rebuild its PDF, editable Overleaf project and source supplement:

```bash
/usr/bin/python3 scripts/agensh_role_model32/package_report.py
/usr/bin/python3 scripts/agensh_defense_compare32/release_check.py
python3 scripts/agensh_defense_compare32/backup.py
```

The release check compiles the editable project independently, compares every page's extracted text with the shipped PDF, rejects unresolved references or overfull boxes, and verifies the supplement's file hashes. The ninth raw-result volume includes every new trajectory, model input, tool event, recovery journal, job log, analysis table and audit record. Volumes 06 and 08 retain the reused methods. Restore all three to recompute the complete comparison; the [comparison backup instructions](../../../backups/2026-11-28-comparison/README.md) describe the files and checksums.
