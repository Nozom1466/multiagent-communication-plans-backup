#!/bin/bash
#SBATCH --job-name=handoff-independent-audit
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=00:30:00
#SBATCH --time-min=00:05:00
#SBATCH --requeue
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
exec /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_handoff32/audit_independent.py "$@" --workers "${SLURM_CPUS_PER_TASK:-8}"
