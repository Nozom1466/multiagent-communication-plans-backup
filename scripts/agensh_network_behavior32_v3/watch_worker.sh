#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
set -eu -o pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export PATH="/home/tianshim/.nvm/versions/node/v22.23.1/bin:$PATH"
watch_pid=''
watch_requeue=0
request_requeue() {
    watch_requeue=1
    if [[ -n "$watch_pid" ]]; then kill -USR1 "$watch_pid" 2>/dev/null || true; fi
}
trap request_requeue USR1
# The operator must explicitly pass --execute; otherwise this only observes.
results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32_v3/watch.py "$@" &
watch_pid=$!
set +e
wait "$watch_pid"
watch_status=$?
if [[ "$watch_requeue" == 1 ]]; then wait "$watch_pid"; watch_status=$?; fi
set -e
if [[ "$watch_requeue" == 1 && "$watch_status" == 75 ]]; then
    scontrol requeue "${SLURM_JOB_ID:?Slurm controller job ID required}"
    exit 0
fi
exit "$watch_status"
