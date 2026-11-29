#!/bin/bash
#SBATCH --job-name=goal-wording-audit-analysis
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --time-min=00:05:00
#SBATCH --requeue
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
task_python=/home/tianshim/.venvs/kvpacket-paper/bin/python
"$task_python" - <<'PY'
import json, os, socket, time
from pathlib import Path
p=Path('results/agensh/goal_wording32/analysis_jobs');p.mkdir(exist_ok=True)
record=dict(job=os.environ.get('SLURM_JOB_ID'),restart=os.environ.get('SLURM_RESTART_COUNT','0'),host=socket.gethostname(),started=time.time())
(p/(str(record['job'])+'-'+str(record['restart'])+'.start.json')).write_text(json.dumps(record)+'\n')
PY
"$task_python" scripts/agensh_goal_wording32/audit.py --scope formal --workers 2
"$task_python" scripts/agensh_goal_wording32/analyze.py
"$task_python" - <<'PY'
import json, os, time
from pathlib import Path
p=Path('results/agensh/goal_wording32/analysis_jobs')
record=dict(job=os.environ.get('SLURM_JOB_ID'),restart=os.environ.get('SLURM_RESTART_COUNT','0'),finished=time.time())
(p/(str(record['job'])+'-'+str(record['restart'])+'.finish.json')).write_text(json.dumps(record)+'\n')
PY
