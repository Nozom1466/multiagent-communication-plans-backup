#!/bin/bash
#SBATCH --job-name=defense-compare32
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=32G
#SBATCH --time=00:45:00
#SBATCH --time-min=00:15:00
#SBATCH --requeue

set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
python_bin=$(printenv DEFENSE_COMPARE32_PYTHON || true)
if [[ -z "$python_bin" ]]; then
    python_bin=/home/tianshim/.venvs/kvpacket-paper/bin/python
fi
if [[ "$#" -gt 0 ]]; then
    exec "$python_bin" scripts/agensh_defense_compare32/run.py "$@"
fi
for method_index in 0 1 2 3; do
    "$python_bin" scripts/agensh_defense_compare32/run.py worker "$((SLURM_ARRAY_TASK_ID + 60 * method_index))"
done
