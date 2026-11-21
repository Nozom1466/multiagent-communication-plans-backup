"""Run engineering calibration or a previously registered study shard."""
import argparse
import os
import platform
import socket
import time
from pathlib import Path

from .backend import LocalModel, Oracle, default_snapshot
from .common import digest, read, write
from .design import PRIORITY, autonomous_cases, calibration_cases, lookup, registry
from .runner import run_case, source_id, utc


def select(args):
    if args.mode == "calibration":
        if args.cases:
            raise ValueError("Calibration uses the six predeclared cases only")
        return [c for w in PRIORITY for c in calibration_cases(w)]
    known = {c["case"]: c for c in (autonomous_cases() if args.mode == "autonomous" else registry())}
    if args.cases:
        chosen = read(args.cases)
        ids = chosen["cases"]
        if not ids or len(set(ids)) != len(ids) or not set(ids) <= known.keys():
            raise ValueError("Expected distinct case IDs registered for this study mode")
        return [known[k] for k in ids]
    if args.mode in {"pilot", "autonomous"}:
        raise ValueError("A study worker requires a frozen shard")
    return list(known.values())


def execute(args):
    out = args.out.resolve()
    cases = select(args)
    study_worker = args.mode in {"pilot", "autonomous"}
    registration = {"mode": args.mode, "case_registry_hash": digest(autonomous_cases() if args.mode == "autonomous" else registry()),
                    "code_hash": source_id()}
    runfile = out / "registration.json"
    # Study shard registration is written by its submitter before any workers enter.
    if runfile.exists():
        if read(runfile) != registration:
            raise ValueError("Run directory belongs to another mode, registry or code version")
    else:
        write(runfile, registration)
    start = time.monotonic()
    job = os.getenv("SLURM_JOB_ID", "local")
    allocation = {"job": job, "array_index": os.getenv("SLURM_ARRAY_TASK_ID"), "start_utc": utc(),
                  "host": socket.gethostname(), "python": platform.python_version(), "mode": args.mode,
                  "planned_ids": [c["case"] for c in cases], "cases": [], "state": "loading"}
    path = out / "jobs" / (job + "-" + str(os.getpid()) + "-" + str(time.time_ns()) + ".json")
    def save():
        allocation["elapsed_seconds"] = time.monotonic() - start
        write(path, allocation)
    save()
    try:
        remaining = []
        for c in cases:
            runfile = out / "cases" / c["case"] / "run.json"
            prior = read(runfile)["execution_status"] if runfile.is_file() else None
            if prior == "complete":
                allocation["cases"].append({"case": c["case"], "status": "already_complete"})
            elif study_worker and prior == "infrastructure_missing":
                allocation["cases"].append({"case": c["case"], "status": prior})
            else:
                remaining.append(c)
        if remaining:
            model = Oracle() if args.mode == "oracle" else LocalModel(args.snapshot)
            if study_worker:
                frozen = read(out / "backend.lock.json")
                if {k:v for k,v in model.meta.items() if k != "load_seconds"} != frozen:
                    raise RuntimeError("The allocated device or software differs from the calibrated study runtime")
            allocation.update(backend=model.meta, startup_seconds=time.monotonic()-start, state="running")
            save()
            for c in remaining:
                allocation["current_case"] = c["case"]
                begin = time.monotonic()
                save()
                result = run_case(out, lookup(c["world"]), c, model)
                allocation["cases"].append({"case": c["case"], "status": result, "wall_seconds": time.monotonic()-begin})
                allocation.pop("current_case")
                save()
                print(c["case"], result, flush=True)
                if result != "complete" and not (study_worker and result == "infrastructure_missing"):
                    raise RuntimeError("Case has unresolved infrastructure failure")
        allocation["state"] = "complete"
    except BaseException as exc:
        allocation.update(state="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        allocation["end_utc"] = utc()
        save()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("calibration", "pilot", "autonomous", "oracle"), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cases", type=Path, help="One shard from the registered study matrix")
    ap.add_argument("--snapshot", type=Path, default=default_snapshot())
    execute(ap.parse_args())
