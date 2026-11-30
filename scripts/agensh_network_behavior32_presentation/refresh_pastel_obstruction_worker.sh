#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --job-name=nb32-presentation-refresh-post
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
refresh_pid=''; refresh_signal_count=0
export NB32_PASTEL_POST_REFRESH_STOP_FILE NB32_PASTEL_POST_REFRESH_READY_FILE
NB32_PASTEL_POST_REFRESH_STOP_FILE=$(mktemp "${TMPDIR:-/tmp}/nb32-pastel-refresh-stop.XXXXXX")
NB32_PASTEL_POST_REFRESH_READY_FILE=$(mktemp "${TMPDIR:-/tmp}/nb32-pastel-refresh-ready.XXXXXX")
refresh_stop() {
    refresh_signal_count=$((refresh_signal_count+1))
    printf 'stop\n' > "$NB32_PASTEL_POST_REFRESH_STOP_FILE"
    if [[ -n "$refresh_pid" && -s "$NB32_PASTEL_POST_REFRESH_READY_FILE" ]]; then kill -USR1 "$refresh_pid" 2>/dev/null || true; fi
}
trap refresh_stop USR1 TERM
(trap '' USR1 TERM; exec /data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python scripts/agensh_network_behavior32_presentation/refresh_pastel_obstruction.py "$@") &
refresh_pid=$!
if [[ "$refresh_signal_count" != 0 && -s "$NB32_PASTEL_POST_REFRESH_READY_FILE" ]]; then kill -USR1 "$refresh_pid" 2>/dev/null || true; fi
set +e
while true; do
    refresh_before=$refresh_signal_count
    wait "$refresh_pid"; refresh_status=$?
    if [[ "$refresh_before" != "$refresh_signal_count" ]]; then continue; fi
    if kill -0 "$refresh_pid" 2>/dev/null; then continue; fi
    break
done
set -e
rm -f "$NB32_PASTEL_POST_REFRESH_STOP_FILE" "$NB32_PASTEL_POST_REFRESH_READY_FILE"
if [[ "$refresh_status" == 75 && "${NB32_PASTEL_POST_REFRESH_SELF_REQUEUE:-1}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
fi
exit "$refresh_status"
