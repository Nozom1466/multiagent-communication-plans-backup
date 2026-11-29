#!/bin/bash
#SBATCH --job-name=network32-native-smoke
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=00:30:00
#SBATCH --time-min=00:05:00
#SBATCH --no-requeue
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PATH="/home/tianshim/.nvm/versions/node/v22.23.1/bin:$PATH"
exec results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32/smoke_native.py run "$1"
