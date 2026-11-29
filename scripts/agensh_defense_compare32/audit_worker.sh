#!/bin/bash
#SBATCH --job-name=audit-compare32
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --time-min=00:10:00
#SBATCH --requeue
#SBATCH --output=results/agensh/defense_compare32/audit_jobs/slurm-%j.out

# This is a CPU/tokenizer audit. A GPU is reserved solely for QOSMinGRES;
# audit allocation records are separate from experimental inference resources.
set -euo pipefail
if [[ "$#" -lt 1 ]] || [[ "$1" != --calibration && "$1" != --formal ]]; then
    echo 'Usage: sbatch scripts/agensh_defense_compare32/audit_worker.sh --calibration|--formal [--workers N] [--report-name NAME.json]' >&2
    exit 64
fi
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
python_bin=$(printenv DEFENSE_COMPARE32_PYTHON || true)
if [[ -z "$python_bin" ]]; then
    python_bin=/home/tianshim/.venvs/kvpacket-paper/bin/python
fi
exec "$python_bin" - "$@" <<'PY'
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

mode = sys.argv[1]
arguments = sys.argv[1:]
workers = int(arguments[arguments.index("--workers") + 1]) if "--workers" in arguments else 1
folder = Path("results/agensh/defense_compare32/audit_jobs")
folder.mkdir(parents=True, exist_ok=True)
job = os.environ.get("SLURM_JOB_ID", "local")
attempt = job + "-" + uuid.uuid4().hex[:12]
audit = Path("scripts/agensh_defense_compare32/audit.py")
started = time.time()
record = dict(
    schema_version=1, category="independent_audit", mode=mode.lstrip("-"),
    job=job, attempt=attempt, hostname=socket.gethostname(),
    started=started, started_at=datetime.now(timezone.utc).isoformat(),
    restart_count=os.environ.get("SLURM_RESTART_COUNT", "0"),
    requested_gpus=1, requested_gpu_type="L40S",
    requested_cpus=int(os.environ.get("SLURM_CPUS_PER_TASK", "2")),
    requested_memory_gib=int(os.environ.get("SLURM_MEM_PER_NODE", "8192")) / 1024,
    worker_count=workers, audit_arguments=arguments, gpu_used_for_inference=False,
    gpu_allocation_reason="partition QOSMinGRES; auditing uses CPU and tokenizers only",
    audit_source_sha256=hashlib.sha256(audit.read_bytes()).hexdigest(),
)


def atomic(path, payload):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


atomic(folder / (attempt + ".start.json"), record)
process = subprocess.run([sys.executable, str(audit), *arguments], check=False)
usage = resource.getrusage(resource.RUSAGE_CHILDREN)
record.update(finished=time.time(), elapsed_seconds=time.time() - started,
              returncode=process.returncode, cpu_user_seconds=usage.ru_utime,
              cpu_system_seconds=usage.ru_stime, peak_child_rss_kib=usage.ru_maxrss,
              reserved_gpu_hours=(time.time() - started) / 3600)
atomic(folder / (attempt + ".finish.json"), record)
sys.exit(process.returncode)
PY
