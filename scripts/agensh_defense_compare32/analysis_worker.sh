#!/bin/bash
#SBATCH --job-name=analysis-compare32
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --time-min=00:10:00
#SBATCH --requeue
#SBATCH --output=results/agensh/defense_compare32/analysis_jobs/slurm-%j.out

# Analysis is CPU only; the partition requires a GPU allocation (QOSMinGRES).
# Submit only after the complete independent formal audit has passed.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
exec /usr/bin/python3 - <<'PY'
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import resource
import socket
import subprocess
import sys
import time
import uuid

folder = Path("results/agensh/defense_compare32/analysis_jobs")
folder.mkdir(parents=True, exist_ok=True)
job = os.environ.get("SLURM_JOB_ID", "local")
attempt = job + "-" + uuid.uuid4().hex[:12]
scripts = Path("scripts/agensh_defense_compare32")
started = time.time()
record = dict(schema_version=1, category="comparative_analysis", job=job, attempt=attempt,
              hostname=socket.gethostname(), started=started,
              started_at=datetime.now(timezone.utc).isoformat(),
              restart_count=os.environ.get("SLURM_RESTART_COUNT", "0"),
              requested_gpus=1, requested_gpu_type="L40S", requested_cpus=2,
              requested_memory_gib=16, gpu_used_for_inference=False,
              gpu_allocation_reason="partition QOSMinGRES; analysis and figure rendering use CPU only",
              sources={name: hashlib.sha256((scripts / name).read_bytes()).hexdigest()
                       for name in ("analyze.py", "figures.py", "paper_tables.py", "analysis_worker.sh")},
              commands=[])


def atomic(path, payload):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2); stream.write("\n")
        stream.flush(); os.fsync(stream.fileno())
    os.replace(temporary, path)


atomic(folder / (attempt + ".start.json"), record)
returncode = 0
for script, arguments in (("analyze.py", ["--workers", "2"]), ("figures.py", []), ("paper_tables.py", [])):
    command = [sys.executable, str(scripts / script), *arguments]
    step_started = time.time()
    process = subprocess.run(command, check=False)
    record["commands"].append(dict(command=command, started=step_started,
                                    elapsed_seconds=time.time() - step_started,
                                    returncode=process.returncode))
    returncode = process.returncode
    atomic(folder / (attempt + ".progress.json"), record)
    if returncode:
        break
usage = resource.getrusage(resource.RUSAGE_CHILDREN)
record.update(finished=time.time(), elapsed_seconds=time.time() - started, returncode=returncode,
              cpu_user_seconds=usage.ru_utime, cpu_system_seconds=usage.ru_stime,
              peak_child_rss_kib=usage.ru_maxrss, reserved_gpu_hours=(time.time() - started) / 3600)
atomic(folder / (attempt + ".finish.json"), record)
sys.exit(returncode)
PY
