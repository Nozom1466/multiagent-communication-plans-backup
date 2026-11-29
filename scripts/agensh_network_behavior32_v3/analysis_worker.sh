#!/bin/bash
#SBATCH --account=cx
#SBATCH --job-name=nb32-analysis
#SBATCH --output=results/agensh/network_behavior32/operations/analysis-%j.log
#SBATCH --partition=brisket
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
analysis_pid=''
analysis_requeue=0
request_analysis_requeue() {
    analysis_requeue=1
    if [[ -n "$analysis_pid" ]]; then kill -USR1 "$analysis_pid" 2>/dev/null || true; fi
}
trap request_analysis_requeue USR1
# Run from the repository root. No inference, scheduler submission, or git push.
# Set ANALYSIS_SELF_REQUEUE=0 to preserve/exit instead of requeueing this worker.
"${ANALYSIS_PYTHON:-/home/tianshim/.venvs/kvpacket-paper/bin/python}" scripts/agensh_network_behavior32_v3/analyze_run.py "$@" &
analysis_pid=$!
if [[ "$analysis_requeue" == 1 ]]; then kill -USR1 "$analysis_pid" 2>/dev/null || true; fi
set +e
wait "$analysis_pid"
analysis_status=$?
if [[ "$analysis_requeue" == 1 ]]; then wait "$analysis_pid"; analysis_status=$?; fi
set -e
if [[ "$analysis_requeue" == 1 && "$analysis_status" == 75 && "${ANALYSIS_SELF_REQUEUE:-1}" == 1 ]]; then
    scontrol requeue "${SLURM_JOB_ID:?Analysis worker job ID required}"
    exit 0
fi
exit "$analysis_status"
