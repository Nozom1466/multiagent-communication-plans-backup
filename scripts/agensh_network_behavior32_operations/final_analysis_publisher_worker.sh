#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --job-name=nb32-main-v3-controller
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@1200
set -eu -o pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
final_publish_pid='';final_publish_signal=0
final_publish_stop(){ final_publish_signal=1; if [[ -n "$final_publish_pid" ]]; then kill -USR1 "$final_publish_pid" 2>/dev/null || true; fi; }
trap final_publish_stop USR1
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/final_analysis_publisher.py "$@" &
final_publish_pid=$!
if [[ "$final_publish_signal" == 1 ]]; then kill -USR1 "$final_publish_pid" 2>/dev/null || true; fi
set +e
wait "$final_publish_pid";final_publish_status=$?
if [[ "$final_publish_signal" == 1 ]]; then wait "$final_publish_pid";final_publish_status=$?; fi
set -e
if [[ "$final_publish_signal" == 1 && "$final_publish_status" == 75 && "${FINAL_PUBLISH_SELF_REQUEUE:-0}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    scontrol requeue "$SLURM_JOB_ID";exit 0
fi
exit "$final_publish_status"
