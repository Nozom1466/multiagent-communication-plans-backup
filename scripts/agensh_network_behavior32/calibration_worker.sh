#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --cpus-per-task=16
#SBATCH --mem=160G
#SBATCH --requeue
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1 TOKENIZERS_PARALLELISM=false
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export PATH="/home/tianshim/.nvm/versions/node/v22.23.1/bin:$PATH"
exec results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32/calibrate.py run "$1"
