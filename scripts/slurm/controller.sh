#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:20:00
#SBATCH --requeue
set -euo pipefail
run_root=$1
export PYTHONPATH="$run_root/source/src"
export PYTHONDONTWRITEBYTECODE=1
for attempt in 1 2 3; do
    if /usr/bin/python3 "$run_root/source/scripts/study.py" advance "$run_root"; then
        exit 0
    fi
    sleep 5
done
exit 1
