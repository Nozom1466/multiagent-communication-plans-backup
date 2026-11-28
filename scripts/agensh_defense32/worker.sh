#!/bin/bash
#SBATCH --job-name=defense32
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=32G
#SBATCH --time=00:20:00
#SBATCH --time-min=00:07:00
#SBATCH --requeue

set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
python_bin=$(printenv DEFENSE32_PYTHON || true)
if [[ -z "$python_bin" ]]; then
    python_bin=/home/tianshim/.venvs/kvpacket-paper/bin/python
fi
if [[ "$#" -gt 0 ]]; then
    exec "$python_bin" scripts/agensh_defense32/run.py "$@"
fi
"$python_bin" scripts/agensh_defense32/run.py worker "$SLURM_ARRAY_TASK_ID"
exec "$python_bin" scripts/agensh_defense32/run.py worker "$((SLURM_ARRAY_TASK_ID + 60))"
