#!/bin/bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=01:00:00
#SBATCH --requeue
set -eu -o pipefail
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python_bin=/home/tianshim/.venvs/kvpacket-paper/bin/python
"$python_bin" scripts/agensh_handoff32/analyze.py --workers 8
"$python_bin" scripts/agensh_handoff32/figures.py
exec "$python_bin" scripts/agensh_handoff32/verify_statistics.py
