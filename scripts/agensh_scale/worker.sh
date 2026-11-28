#!/bin/bash
#SBATCH --job-name=ag-scale
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=56G
#SBATCH --time=02:00:00
#SBATCH --requeue
set -euo pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1 TOKENIZERS_PARALLELISM=false
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export PATH="$HOME/.nvm/versions/node/v22.23.1/bin:$PATH"
for attempt in 1 2 3; do
  if results/agensh/runtime/board-env/bin/python scripts/agensh_scale/run.py "$1" "${SLURM_ARRAY_TASK_ID:-0}"; then exit 0; fi
  if (( attempt < 3 )); then sleep 5; fi
done
exit 1
