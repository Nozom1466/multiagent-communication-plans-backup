#!/bin/bash
#SBATCH --job-name=sw-accept
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:20:00
#SBATCH --requeue
set -euo pipefail
source_root=$1
destination=$2
cd "$source_root"
export PYTHONPATH="$source_root/src"
export PYTHONDONTWRITEBYTECODE=1
/usr/bin/python3 -m unittest discover -s tests -v
exec /usr/bin/python3 -m shared_workspace.validate --out "$destination"
