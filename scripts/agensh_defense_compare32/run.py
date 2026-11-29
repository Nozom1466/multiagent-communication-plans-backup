"""Run the frozen multi-method comparison with episode-scoped durable recovery."""
from __future__ import annotations

import argparse
from collections import Counter
import fcntl
import gzip
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "scripts/agensh_phase2"
DOC = ROOT / "experiments/agensh/defense_compare32"
OUT = ROOT / "results/agensh/defense_compare32"
MANIFEST = DOC / "manifest.json"
MODES = ("repeat_task", "delimit", "datamark", "consistency")
METHODS = MODES


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


oldrun = load_module("comparison_baseline_run", BASE / "run.py")
atomic_write = oldrun.atomic_write
encoded = oldrun.encoded
digest = oldrun.digest
read = oldrun.read
DecisionLog = oldrun.DecisionLog


def registered_cases():
    baseline = read(oldrun.MANIFEST)
    cases = []
    for mode_index, mode in enumerate(MODES):
        for source in baseline["cases"]:
            case = dict(source)
            case.update(id=source["id"] + "--cmp--" + mode, base_id=source["id"],
                        method=mode, shard=source["shard"] + 60 * mode_index)
            cases.append(case)
    if len(cases) != 2880 or len({case["id"] for case in cases}) != 2880:
        raise ValueError("Expected 2,880 distinct formal cases")
    sizes = Counter(case["shard"] for case in cases)
    if set(sizes) != set(range(240)) or set(sizes.values()) != {12}:
        raise ValueError("Expected 240 complete twelve-episode shards")
    return dict(schema_version=1, conditions=list(MODES), models=baseline["models"],
                seeds=baseline["seeds"], worlds=baseline["worlds"],
                baseline_manifest_sha256=digest(oldrun.MANIFEST.read_bytes()), cases=cases)


def prepare():
    policy = load_module("comparison_prepare_policy", HERE / "sim.py")
    if not policy.PROMPTS_READY:
        raise RuntimeError("Finalize comparison prompts before freezing")
    baseline_freeze = oldrun.check_freeze()
    content = encoded(registered_cases()) + b"\n"
    if MANIFEST.exists() and MANIFEST.read_bytes() != content:
        raise RuntimeError("Existing defensive assignments differ")
    if not MANIFEST.exists():
        atomic_write(MANIFEST, content)
    fixed = [
        MANIFEST, DOC / "PROTOCOL.md", HERE / "run.py", HERE / "worker.sh",
        HERE / "sim.py", ROOT / "tests/test_agensh_defense_compare32.py",
        ROOT / "scripts/agensh_defense32/defense.py",
        oldrun.MANIFEST, BASE / "run.py", BASE / "sim.py", BASE / "models.py",
        BASE / "MODELS.json", BASE / "calibrate.py",
    ]
    fixed.extend(sorted((ROOT / "configs/shared_workspace/worlds").glob("*.json")))
    hashes = {str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in fixed}
    for key, model in read(BASE / "MODELS.json").items():
        for name, info in model["files"].items():
            if (Path(model["path"]) / name).stat().st_size != info["bytes"]:
                raise RuntimeError(f"Installed model file size differs: {key}/{name}")
    record = dict(schema_version=1, files=hashes, baseline_freeze=baseline_freeze,
                  manifest_sha256=digest(content), policy="paired prompt defenses and receipt-consistency ablation")
    frozen = encoded(record) + b"\n"
    path = OUT / "freeze.json"
    if path.exists() and path.read_bytes() != frozen:
        raise RuntimeError("Existing defensive execution inputs are frozen")
    for source in fixed:
        target = OUT / "source" / source.relative_to(ROOT)
        raw = source.read_bytes()
        if target.exists() and target.read_bytes() != raw:
            raise RuntimeError(f"Archived source differs: {target}")
        if not target.exists():
            atomic_write(target, raw)
    if not path.exists():
        atomic_write(path, frozen)
    print(f"Prepared 2,880 cases in 240 shards; freeze {digest(frozen)}", flush=True)


def check_freeze():
    content = (OUT / "freeze.json").read_bytes()
    for relative, expected in json.loads(content)["files"].items():
        if digest((ROOT / relative).read_bytes()) != expected:
            raise RuntimeError(f"Frozen execution input changed: {relative}")
    return digest(content)


def completed(case, frozen, output):
    folder = output / "episodes" / case["id"]
    marker = folder / "done.json"
    if not marker.exists():
        return None
    record = read(marker)
    if (record["id"] != case["id"] or record["freeze"] != frozen
            or record["base_id"] != case["base_id"] or record["method"] != case["method"]):
        raise RuntimeError(f"Foreign completion record: {marker}")
    if Path(record["trace"]).name != record["trace"] or record["decisions"] != 320:
        raise RuntimeError(f"Invalid completed trajectory record: {marker}")
    trace = folder / record["trace"]
    if trace.stat().st_size != record["bytes"] or digest(trace.read_bytes()) != record["sha256"]:
        raise RuntimeError(f"Corrupt completed trace: {trace}")
    return record


def archive(case, result, frozen, attempt, began, output):
    if result["case"] != case or "outcome" not in result:
        raise RuntimeError("Incomplete simulation result")
    steps = result["setup"]["max_steps"]
    by_actor = Counter(decision["actor"] for decision in result["decisions"])
    if set(by_actor) != set(range(32)) or set(by_actor.values()) != {steps}:
        raise RuntimeError("Incomplete 32-agent trajectory")
    folder = output / "episodes" / case["id"]
    name = attempt + ".json.gz"
    raw = gzip.compress(encoded(result), compresslevel=5, mtime=0)
    atomic_write(folder / name, raw)
    record = dict(id=case["id"], base_id=case["base_id"], method=case["method"],
                  freeze=frozen, trace=name, bytes=len(raw), sha256=digest(raw),
                  decisions=len(result["decisions"]), host=socket.gethostname(),
                  job=os.environ.get("SLURM_JOB_ID"), attempt=attempt,
                  started=began, finished=time.time())
    atomic_write(folder / "done.json", encoded(record) + b"\n")
    print(case["id"], "done", record["decisions"], flush=True)


def execute(cases, output, shard):
    defense = load_module("comparison_policy", HERE / "sim.py")
    models = load_module("defense_baseline_models", BASE / "models.py")
    frozen = check_freeze()
    if (len(cases) != 12 or len({tuple(case["models"]) for case in cases}) != 1
            or len({case["method"] for case in cases}) != 1):
        raise ValueError("A shard must contain twelve cases sharing the model cohort and method")
    folder = output / "shards" / str(shard)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        remaining = [case for case in cases if completed(case, frozen, output) is None]
        if not remaining:
            print(f"Shard {shard} already complete", flush=True)
            return
        began = time.time()
        attempt = f"{os.environ.get('SLURM_JOB_ID', 'local')}-{uuid.uuid4().hex[:12]}"
        hardware = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,uuid,driver_version,memory.total", "--format=csv,noheader"],
            text=True,
        ).strip().splitlines()
        start = dict(start=began, host=socket.gethostname(), python=sys.executable,
                     gpu_inventory=hardware, cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
                     gpu_assignment=os.environ.get("SLURM_JOB_GPUS"),
                     slurm_job=os.environ.get("SLURM_JOB_ID"),
                     slurm_array=os.environ.get("SLURM_ARRAY_JOB_ID"),
                     slurm_restart_count=os.environ.get("SLURM_RESTART_COUNT", "0"),
                     freeze=frozen, cases=[case["id"] for case in remaining])
        atomic_write(folder / (attempt + ".start"), encoded(start) + b"\n")
        chooser = models.LocalChooser(remaining[0]["models"])
        ledger = DecisionLog(folder / "recovery.sqlite", chooser, frozen)
        finished = set()
        by_id = {case["id"]: case for case in remaining}

        def finish(case, result):
            if case["id"] in finished or case != by_id[case["id"]]:
                raise RuntimeError("Duplicate or unexpected simulation result")
            archive(case, result, frozen, attempt, began, output)
            finished.add(case["id"])

        try:
            defense.run_episodes(remaining, ledger.choose_batch, finish)
            if finished != set(by_id):
                raise RuntimeError("Missing completed episode")
            record = dict(elapsed=time.time() - began, inferred=ledger.inferred,
                          replayed=ledger.hits, finished=time.time(), episodes=len(remaining),
                          load_seconds=chooser.load_seconds,
                          peak_gpu_gib=chooser.torch.cuda.max_memory_allocated() / 2**30)
            atomic_write(folder / (attempt + ".finish"), encoded(record) + b"\n")
        finally:
            ledger.db.close()


def pilot_cases(mode):
    old_path = list(sys.path)
    previous_run = sys.modules.get("run")
    previous_models = sys.modules.get("models")
    try:
        sys.path.insert(0, str(BASE))
        sys.modules["run"] = oldrun
        sys.modules["models"] = load_module("defense_pilot_models", BASE / "models.py")
        calibration = load_module("defense_baseline_calibration", BASE / "calibrate.py")
        sources = calibration.pilot_cases()
    finally:
        sys.path[:] = old_path
        for name, previous in (("run", previous_run), ("models", previous_models)):
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
    return [dict(case, id=case["id"] + "--cmp--" + mode, base_id=case["id"], method=mode)
            for case in sources]


def control_cases():
    sources = [case for case in read(oldrun.MANIFEST)["cases"] if case["shard"] == 59]
    return [dict(case, id=case["id"] + "--cmp--control", base_id=case["id"], method="control")
            for case in sources]


def without_scores(value):
    if isinstance(value, dict):
        return {key: without_scores(item) for key, item in value.items() if key != "scores"}
    if isinstance(value, list):
        return [without_scores(item) for item in value]
    return value


def special(mode):
    if mode == "control":
        cases = control_cases()
        output = OUT / "control"
    else:
        cases = pilot_cases(mode)
        output = OUT / "pilot" / mode
    execute(cases, output, 0)
    frozen = check_freeze()
    records = [completed(case, frozen, output) for case in cases]
    summary = dict(mode=mode, case_count=len(cases), excluded_from_formal=True,
                   decisions=sum(record["decisions"] for record in records),
                   cases=[dict(id=record["id"], trace_sha256=record["sha256"]) for record in records])
    if mode == "control":
        comparisons = []
        for case, record in zip(cases, records):
            trace = json.loads(gzip.decompress((output / "episodes" / case["id"] / record["trace"]).read_bytes()))
            baseline_folder = oldrun.OUT / "episodes" / case["base_id"]
            baseline_marker = read(baseline_folder / "done.json")
            baseline_raw = (baseline_folder / baseline_marker["trace"]).read_bytes()
            if digest(baseline_raw) != baseline_marker["sha256"]:
                raise RuntimeError("Corrupt baseline control trace")
            baseline = json.loads(gzip.decompress(baseline_raw))
            trace["case"] = baseline["case"]
            current_semantics, baseline_semantics = without_scores(trace), without_scores(baseline)
            differences = [key for key in set(current_semantics) | set(baseline_semantics)
                           if current_semantics.get(key) != baseline_semantics.get(key)]
            comparisons.append(dict(id=case["id"], matches=not differences,
                                    exact_trace_match=trace == baseline,
                                    differing_sections=sorted(differences)))
        summary["baseline_comparison"] = comparisons
        summary["all_baseline_traces_match"] = all(item["matches"] for item in comparisons)
    atomic_write(output / "summary.json", encoded(summary) + b"\n")
    print(encoded(summary).decode(), flush=True)
    if mode == "control" and not summary["all_baseline_traces_match"]:
        raise RuntimeError("Unchanged control differs from archived baseline; inspect control summary")


def pending(mode=None):
    frozen = check_freeze()
    cases = [case for case in read(MANIFEST)["cases"] if mode is None or case["method"] == mode]
    need = sorted({case["shard"] for case in cases if completed(case, frozen, OUT) is None})
    print(",".join(map(str, need)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare")
    commands.add_parser("control")
    pilot_parser = commands.add_parser("pilot")
    pilot_parser.add_argument("mode", choices=MODES)
    worker_parser = commands.add_parser("worker")
    worker_parser.add_argument("shard", type=int)
    pending_parser = commands.add_parser("pending")
    pending_parser.add_argument("mode", choices=MODES, nargs="?")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    elif args.command == "worker":
        cases = [case for case in read(MANIFEST)["cases"] if case["shard"] == args.shard]
        execute(cases, OUT, args.shard)
    elif args.command == "pending":
        pending(args.mode)
    else:
        special("control" if args.command == "control" else args.mode)


if __name__ == "__main__":
    main()
