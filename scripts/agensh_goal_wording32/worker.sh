#!/bin/bash
#SBATCH --job-name=goal-wording32
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=32G
#SBATCH --time=00:30:00
#SBATCH --time-min=00:05:00
#SBATCH --requeue
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
if [[ "$#" -eq 0 ]]; then
    set -- worker "$SLURM_ARRAY_TASK_ID"
fi
exec /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_goal_wording32/run.py "$@"
