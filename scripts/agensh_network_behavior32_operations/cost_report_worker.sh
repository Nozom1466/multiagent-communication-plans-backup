#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --job-name=nb32-main-v3-controller
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
#SBATCH --output=results/agensh/network_behavior32/main-v3/operations/cost-report-%j.log
set -eu -o pipefail
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
cost_pid=''; cost_signalled=0; cost_signal_count=0
export COST_REPORT_STOP_FILE COST_REPORT_READY_FILE
COST_REPORT_STOP_FILE=$(mktemp "${TMPDIR:-/tmp}/nb32-cost-stop.XXXXXX")
COST_REPORT_READY_FILE=$(mktemp "${TMPDIR:-/tmp}/nb32-cost-ready.XXXXXX")
cost_stop() {
    cost_signalled=1
    cost_signal_count=$((cost_signal_count + 1))
    printf 'stop\n' > "$COST_REPORT_STOP_FILE"
    if [[ -n "$cost_pid" && -s "$COST_REPORT_READY_FILE" ]]; then kill -USR1 "$cost_pid" 2>/dev/null || true; fi
}
trap cost_stop USR1 TERM
# Python publishes readiness after installing its handlers. Before then the
# per-invocation stop file supplies shutdown requests without forwarding a signal.
(trap '' USR1 TERM; exec /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/cost_report_driver.py "$@") &
cost_pid=$!
if [[ "$cost_signalled" == 1 && -s "$COST_REPORT_READY_FILE" ]]; then kill -USR1 "$cost_pid" 2>/dev/null || true; fi
set +e
while true; do
    cost_wait_signal_count=$cost_signal_count
    wait "$cost_pid"; cost_status=$?
    # Repeat after any trap during wait even if the child has just exited.
    # Bash then returns the retained actual child status instead of 138/143.
    if [[ "$cost_signal_count" != "$cost_wait_signal_count" ]]; then continue; fi
    if kill -0 "$cost_pid" 2>/dev/null; then continue; fi
    break
done
set -e
rm -f "$COST_REPORT_STOP_FILE" "$COST_REPORT_READY_FILE"
if [[ "$cost_status" == 75 && "${COST_REPORT_SELF_REQUEUE:-1}" == 1 ]]; then
    [[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && -z "${SLURM_ARRAY_JOB_ID:-}" ]] || exit 2
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
fi
exit "$cost_status"
