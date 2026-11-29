#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --cpus-per-task=16
#SBATCH --mem=160G
#SBATCH --time=04:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1 TOKENIZERS_PARALLELISM=false
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export PATH="/home/tianshim/.nvm/versions/node/v22.23.1/bin:$PATH"
main_mode=${1:?pilot or main mode required}
main_shard=${SLURM_ARRAY_TASK_ID:-${2:-}}
[[ -n "$main_shard" ]] || { echo 'Registered shard ID required' >&2; exit 2; }
main_pid=''
main_requeue=0
request_requeue() {
    main_requeue=1
    if [[ -n "$main_pid" ]]; then kill -USR1 "$main_pid" 2>/dev/null || true; fi
}
trap request_requeue USR1
results/agensh/runtime/board-env/bin/python scripts/agensh_network_behavior32_v3/main_run.py run --mode "$main_mode" --shard "$main_shard" &
main_pid=$!
set +e
wait "$main_pid"
main_status=$?
if [[ "$main_requeue" == 1 ]]; then
    wait "$main_pid"
    main_status=$?
fi
set -e
if [[ "$main_requeue" == 1 && "$main_status" == 75 ]]; then
    # Only this allocation; never cancel or mutate any unrelated job.
    main_requeue_job=${SLURM_JOB_ID:?Slurm job ID required}
    if [[ -n "${SLURM_ARRAY_JOB_ID:-}" && -n "${SLURM_ARRAY_TASK_ID:-}" ]]; then
        main_requeue_job="${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}"
    fi
    scontrol requeue "$main_requeue_job"
    exit 0
fi
exit "$main_status"
