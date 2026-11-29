#!/bin/bash
#SBATCH --account=cx
#SBATCH --job-name=nb32-environment
#SBATCH --output=results/agensh/network_behavior32/operations/environment-%j.log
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
environment_pid=''
environment_requeue=0
request_environment_requeue() {
    environment_requeue=1
    if [[ -n "$environment_pid" ]]; then kill -USR1 "$environment_pid" 2>/dev/null || true; fi
}
trap request_environment_requeue USR1
# Submit only after the complete formal analysis job succeeds. No polling here.
"${ANALYSIS_PYTHON:-/home/tianshim/.venvs/kvpacket-paper/bin/python}" scripts/agensh_network_behavior32_v3/environment_run.py "$@" &
environment_pid=$!
if [[ "$environment_requeue" == 1 ]]; then kill -USR1 "$environment_pid" 2>/dev/null || true; fi
set +e
wait "$environment_pid"
environment_status=$?
if [[ "$environment_requeue" == 1 ]]; then wait "$environment_pid"; environment_status=$?; fi
set -e
if [[ "$environment_requeue" == 1 && "$environment_status" == 75 && "${ENVIRONMENT_SELF_REQUEUE:-1}" == 1 ]]; then
    scontrol requeue "${SLURM_JOB_ID:?Environment worker job ID required}"
    exit 0
fi
exit "$environment_status"
