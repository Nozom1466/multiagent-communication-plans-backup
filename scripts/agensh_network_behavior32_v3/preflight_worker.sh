#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=00:30:00
set -eu -o pipefail
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export NB32_AUDIT_SMOKE="/home/tianshim/capstone/multiagent-communication-plans-backup/results/agensh/network_behavior32/native-smoke/20261129T151324Z-f7165b"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PATH="/home/tianshim/.nvm/versions/node/v22.23.1/bin:$PATH"
if [[ ! -f results/agensh/network_behavior32/main-v3/prompt_inventory.json ]]; then
    results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32_v3/main_run.py prepare
fi
results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32_v3/main_run.py freeze
results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32_v3/main_submit.py submit --mode pilot --execute
