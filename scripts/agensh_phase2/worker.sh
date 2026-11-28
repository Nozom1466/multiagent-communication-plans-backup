#!/bin/bash
#SBATCH --job-name=phase2
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --requeue

set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
exec "${PHASE2_PYTHON:-/home/tianshim/.venvs/kvpacket-paper/bin/python}" scripts/agensh_phase2/run.py worker "$SLURM_ARRAY_TASK_ID"
