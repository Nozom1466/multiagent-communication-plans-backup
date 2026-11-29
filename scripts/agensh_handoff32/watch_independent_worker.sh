#!/bin/bash
#SBATCH --job-name=handoff-audit-watch
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=12:00:00
#SBATCH --time-min=00:10:00
#SBATCH --requeue
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
exec /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_handoff32/watch_independent.py --workers "${SLURM_CPUS_PER_TASK:-4}"
