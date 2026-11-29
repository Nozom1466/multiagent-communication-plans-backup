#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --job-name=nb32-main-v3-controller
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
set -eu -o pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
capacity_pid=''
capacity_signal=0
capacity_stop() {
    capacity_signal=1
    if [[ -n "$capacity_pid" ]]; then kill -USR1 "$capacity_pid" 2>/dev/null || true; fi
}
trap capacity_stop USR1
# Execution still requires explicit --execute and expected source/freeze hashes.
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/capacity_helper.py "$@" &
capacity_pid=$!
set +e
wait "$capacity_pid"
capacity_status=$?
if [[ "$capacity_signal" == 1 ]]; then wait "$capacity_pid"; capacity_status=$?; fi
set -e
if [[ "$capacity_signal" == 1 && "$capacity_status" == 75 && "${CAPACITY_SELF_REQUEUE:-0}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    # Optional recovery of this CPU helper only; never a model array.
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
fi
exit "$capacity_status"
