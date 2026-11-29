#!/bin/bash
#SBATCH --account=cx
#SBATCH --job-name=nb32-post-obstruction
#SBATCH --output=results/agensh/network_behavior32/operations/post-obstruction-%j.log
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
post_pid=''
post_requeue=0
request_post_requeue() {
    post_requeue=1
    if [[ -n "$post_pid" ]]; then kill -USR1 "$post_pid" 2>/dev/null || true; fi
}
trap request_post_requeue USR1
"${ANALYSIS_PYTHON:-/home/tianshim/.venvs/kvpacket-paper/bin/python}" scripts/agensh_network_behavior32_v3/post_obstruction_run.py "$@" &
post_pid=$!
if [[ "$post_requeue" == 1 ]]; then kill -USR1 "$post_pid" 2>/dev/null || true; fi
set +e
wait "$post_pid"
post_status=$?
if [[ "$post_requeue" == 1 ]]; then wait "$post_pid"; post_status=$?; fi
set -e
if [[ "$post_requeue" == 1 && "$post_status" == 75 && "${POST_OBSTRUCTION_SELF_REQUEUE:-1}" == 1 ]]; then
    scontrol requeue "${SLURM_JOB_ID:?Post-obstruction worker job ID required}"
    exit 0
fi
exit "$post_status"
