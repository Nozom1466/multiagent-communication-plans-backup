#!/bin/bash
#SBATCH --job-name=handoff-ops-watch
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=06:00:00
#SBATCH --time-min=00:10:00
#SBATCH --requeue
set -eu -o pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
exec /home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_handoff32/operations_watch.py
