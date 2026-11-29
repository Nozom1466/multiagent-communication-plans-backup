"""Record the exact five K-sized, four-hour calibration reservations."""
import json
from pathlib import Path
import subprocess
import time
import uuid

from calibrate import OUT, ROOT, read, sha, sources, valid_done, write


def main():
    if read(OUT / "freeze.json")["files"] != sources():
        raise ValueError("Calibration source differs from freeze")
    frozen = sha(OUT / "freeze.json")
    logdir = OUT / "slurm"
    logdir.mkdir(parents=True, exist_ok=True)
    spec = read(OUT / "manifest.json")
    records = []
    record_path = OUT / "submissions" / (str(time.time_ns()) + "-" + uuid.uuid4().hex[:8] + ".json")
    for shard in range(5):
        cases = [c for c in spec["cases"] if c["shard"] == shard]
        if all(valid_done(OUT / "episodes" / c["id"], frozen) for c in cases):
            continue
        k = len(cases[0]["models"])
        command = ["sbatch", "--parsable", "--job-name=nb32-cal-v1-" + str(shard),
            "--chdir=" + str(ROOT), "--time=04:00:00", f"--gres=gpu:L40S:{k}",
            "--output=" + str(logdir / "%j.log"),
            str(ROOT / "scripts/agensh_network_behavior32/calibration_worker.sh"), str(shard)]
        before = time.time()
        result = subprocess.run(command, text=True, capture_output=True)
        record = dict(shard=shard, models=cases[0]["models"], gpu_count=k,
            reserved_hours=4, command=command, submitted_at=before, returncode=result.returncode,
            stdout=result.stdout.strip(), stderr=result.stderr.strip(), freeze=frozen)
        records.append(record)
        write(record_path, dict(purpose="engineering calibration only", records=records))
        if result.returncode:
            raise RuntimeError("Submission failed; previous jobs retained: " + result.stderr)
        print(json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
