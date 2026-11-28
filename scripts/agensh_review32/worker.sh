#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:4
#SBATCH --cpus-per-task=16
#SBATCH --mem=160G
#SBATCH --requeue
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1 TOKENIZERS_PARALLELISM=false
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export PATH="/home/tianshim/.nvm/versions/node/v22.23.1/bin:$PATH"
exec results/agensh/runtime/board-env/bin/python scripts/agensh_review32/work.py worker "$1" "${SLURM_ARRAY_TASK_ID:-0}"
