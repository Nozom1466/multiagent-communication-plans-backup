#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --job-name=nb32-main-v3-controller
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=2-00:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
#SBATCH --output=results/agensh/network_behavior32/main-v3/controller/fast-admission-%j.log
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export PATH="/home/tianshim/capstone/multiagent-communication-plans-backup/results/agensh/network_behavior32/main-v3/controller/submit-bin:$PATH"
admission_pid=''; admission_signalled=0; admission_signal_count=0
export FAST_ADMISSION_STOP_FILE FAST_ADMISSION_READY_FILE
FAST_ADMISSION_STOP_FILE=$(mktemp "${TMPDIR:-/tmp}/nb32-admission-stop.XXXXXX")
FAST_ADMISSION_READY_FILE=$(mktemp "${TMPDIR:-/tmp}/nb32-admission-ready.XXXXXX")
admission_stop() {
    admission_signalled=1
    admission_signal_count=$((admission_signal_count + 1))
    printf 'stop\n' > "$FAST_ADMISSION_STOP_FILE"
    if [[ -n "$admission_pid" && -s "$FAST_ADMISSION_READY_FILE" ]]; then kill -USR1 "$admission_pid" 2>/dev/null || true; fi
}
trap admission_stop USR1 TERM
(trap '' USR1 TERM; exec /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/fast_admission.py "$@") &
admission_pid=$!
if [[ "$admission_signalled" == 1 && -s "$FAST_ADMISSION_READY_FILE" ]]; then kill -USR1 "$admission_pid" 2>/dev/null || true; fi
set +e
while true; do
    admission_wait_signal_count=$admission_signal_count
    wait "$admission_pid"; admission_status=$?
    if [[ "$admission_signal_count" != "$admission_wait_signal_count" ]]; then continue; fi
    if kill -0 "$admission_pid" 2>/dev/null; then continue; fi
    break
done
set -e
rm -f "$FAST_ADMISSION_STOP_FILE" "$FAST_ADMISSION_READY_FILE"
if [[ "$admission_status" == 75 && "${FAST_ADMISSION_SELF_REQUEUE:-1}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
fi
exit "$admission_status"
