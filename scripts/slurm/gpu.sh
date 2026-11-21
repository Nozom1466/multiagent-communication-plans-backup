#!/bin/bash
#SBATCH --job-name=sw-qwen4b
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=01:30:00
#SBATCH --requeue
set -euo pipefail
source_root=$1
run_root=$2
mode=$3
export PYTHONPATH="$source_root/src"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
python_bin="$HOME/.venvs/reinforce_ada/bin/python"
cd "$source_root"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
if [[ "$mode" == calibration ]]; then
    exec "$python_bin" -m shared_workspace --mode calibration --out "$run_root"
fi
if [[ "$mode" != pilot && "$mode" != autonomous ]]; then
    exit 2
fi
shard_id=$(sed -n "$((SLURM_ARRAY_TASK_ID+1))p" "$4")
test -n "$shard_id"
exec "$python_bin" -m shared_workspace --mode "$mode" --out "$run_root" --cases "$run_root/shards/$shard_id.json"
