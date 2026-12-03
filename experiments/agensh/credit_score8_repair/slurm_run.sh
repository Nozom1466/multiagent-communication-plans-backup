#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=06:00:00
#SBATCH --requeue
#SBATCH --signal=B:USR1@90
#SBATCH --job-name=credit8-repair
set -uo pipefail
repo=/home/tianshim/capstone/multiagent-communication-plans-backup
study=/data/group_data/cx_group/tianshim/credit_score8_repair_v1
export PYTHONUNBUFFERED=1
export XDG_CACHE_HOME="$study/cache"
export VLLM_CACHE_ROOT="$study/cache/vllm"
export TRITON_CACHE_DIR="$study/cache/triton/$SLURM_JOB_ID"
export TMPDIR=/dev/shm
mkdir -p "$XDG_CACHE_HOME" "$TRITON_CACHE_DIR"
cd "$repo"
child_pid=''
recover() {
  trap '' USR1 TERM
  if [[ -n "$child_pid" ]]; then kill -USR1 "$child_pid" 2>/dev/null || true; wait "$child_pid" || true; fi
  scontrol requeue "$SLURM_JOB_ID"
  exit 0
}
trap recover USR1 TERM
results/agensh/runtime/board-env/bin/python experiments/agensh/credit_score8_repair/run_cases.py "$@" &
child_pid=$!
wait "$child_pid"
status=$?
exit "$status"
