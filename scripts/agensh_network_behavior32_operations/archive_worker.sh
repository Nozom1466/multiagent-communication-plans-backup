#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --job-name=nb32-main-v3-controller
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@300
set -eu -o pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
archive_pid=''
archive_signal=0
archive_stop() {
    archive_signal=1
    if [[ -n "$archive_pid" ]]; then kill -USR1 "$archive_pid" 2>/dev/null || true; fi
}
trap archive_stop USR1
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/closed_shard_archive.py "$@" &
archive_pid=$!
if [[ "$archive_signal" == 1 ]]; then kill -USR1 "$archive_pid" 2>/dev/null || true; fi
set +e
wait "$archive_pid"
archive_status=$?
if [[ "$archive_signal" == 1 ]]; then wait "$archive_pid"; archive_status=$?; fi
set -e
if [[ "$archive_signal" == 1 && "$archive_status" == 75 && "${ARCHIVE_SELF_REQUEUE:-0}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
fi
exit "$archive_status"
