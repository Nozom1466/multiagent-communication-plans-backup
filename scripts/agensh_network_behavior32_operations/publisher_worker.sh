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
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
publisher_pid=''
publisher_signal=0
publisher_stop() {
    publisher_signal=1
    if [[ -n "$publisher_pid" ]]; then kill -USR1 "$publisher_pid" 2>/dev/null || true; fi
}
trap publisher_stop USR1
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/isolated_publisher.py "$@" &
publisher_pid=$!
if [[ "$publisher_signal" == 1 ]]; then kill -USR1 "$publisher_pid" 2>/dev/null || true; fi
set +e
wait "$publisher_pid"
publisher_status=$?
if [[ "$publisher_signal" == 1 ]]; then wait "$publisher_pid"; publisher_status=$?; fi
set -e
if [[ "$publisher_signal" == 1 && "$publisher_status" == 75 && "${PUBLISHER_SELF_REQUEUE:-0}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
fi
exit "$publisher_status"
