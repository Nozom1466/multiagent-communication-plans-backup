"""Frozen native episodes with composition-sized serving and atomic resume."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

from common import (BASELINE, DOC, HERE, NATIVE, NODE, OUT, PROGRAM, REGISTRY,
                    ROOT, SERVICES, UPSTREAM, canonical, digest, immutable, read, sha, write)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_native_dependencies():
    previous = read(BASELINE / "freeze.json")
    for name, expected in previous["files"].items():
        if sha(ROOT / name) != expected:
            raise ValueError("Frozen native dependency changed: " + name)
    load_module("handoff_previous_native_design", NATIVE / "design.py").verify_base()


def runtime_files():
    fixed = [HERE / name for name in ("common.py", "design.py", "run.py", "acceptance.py", "verify.py", "worker.sh", "test_handoff.py")]
    fixed += sorted(PROGRAM.glob("*.mjs"))
    fixed += [OUT / "manifest.json", OUT / "prompt_inventory.json", DOC / "PROTOCOL.md", BASELINE / "freeze.json"]
    # Freeze the full inherited runtime, including local models, templates, services,
    # world fixtures, historical manifest signatures, and compiled upstream hashes.
    fixed += [ROOT / name for name in read(BASELINE / "freeze.json")["files"]]
    return {str(path.relative_to(ROOT)): sha(path) for path in sorted(set(fixed))}


def fingerprint():
    files = runtime_files()
    return digest(canonical(files)), files


def freeze():
    verify_native_dependencies()
    from design import describe, manifest, validate_prompt_invariants
    spec = read(OUT / "manifest.json")
    if spec != manifest():
        raise ValueError("Manifest is not the registered deterministic construction")
    inventory = describe(spec["cases"] + spec["pilot_cases"])
    if inventory != read(OUT / "prompt_inventory.json"):
        raise ValueError("Prompt inventory differs from execution source")
    validate_prompt_invariants(spec, inventory)
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE), "-p", "test_handoff.py"], check=True)
    source, files = fingerprint()
    stamp = dict(schema_version=1, source=source, files=files, native_freeze_sha256=sha(BASELINE / "freeze.json"),
                 rule="Calibration and formal cases share this execution freeze; outcomes never select cases")
    for name in files:
        immutable(OUT / "source" / name, (ROOT / name).read_bytes())
    immutable(OUT / "freeze.json", canonical(stamp) + b"\n")
    return sha(OUT / "freeze.json")


def completed(home, source, frozen, deep=True):
    home = Path(home)
    if not (home / "DONE.json").exists():
        return False
    marker = read(home / "DONE.json")
    if marker.get("id") != home.name or marker.get("source") != source or marker.get("freeze") != frozen:
        return False
    attempt = marker.get("attempt", "")
    if not attempt.startswith("attempt-") or Path(attempt).name != attempt:
        raise ValueError("Unsafe completion-marker path")
    required = {"events.jsonl", "outcome.json", "fixture.json", "launch.json", "audit.json", "serving_metrics.json"}
    if set(marker.get("files", {})) != required:
        return False
    return all((home / attempt / name).is_file() and (not deep or sha(home / attempt / name) == expected)
               for name, expected in marker["files"].items())


def accept(home, attempt, case, source, frozen, contracts):
    from acceptance import audit
    if read(attempt / "launch.json")["caseSpec"] != case:
        raise ValueError("Attempt launch case differs")
    metadata = audit(attempt, expected_case=case, contracts=contracts)
    write(attempt / "audit.json", metadata)
    if not (attempt / "serving_metrics.json").exists():
        write(attempt / "serving_metrics.json", dict(before=None, after=None,
              missing_reason="Interrupted after complete scientific outcome; raw HTTP timings retained"))
    names = ("events.jsonl", "outcome.json", "fixture.json", "launch.json", "audit.json", "serving_metrics.json")
    marker = dict(id=case["id"], source=source, freeze=frozen, attempt=attempt.name,
        files={name: sha(attempt / name) for name in names}, finished=time.time(),
        condition=case["condition"], replicate=case["replicate"], strict=metadata["strict"],
        timeout=metadata["handoff"]["timeout"], useful_handoff=metadata["handoff"]["useful_handoff"])
    if (home / "DONE.json").exists():
        raise ValueError("Refusing to overwrite an existing completion marker")
    write(home / "DONE.json", marker)
    print(case["id"], "verified", metadata["decisions"], metadata["strict"], metadata["terminal"], flush=True)
    return metadata


def recover(cases, work, source, frozen, contracts, recovery_path):
    records = []
    for case in cases:
        home = work / case["id"]
        if completed(home, source, frozen):
            continue
        if (home / "DONE.json").exists():
            raise ValueError("Invalid existing completion marker: " + case["id"])
        for attempt in sorted(home.glob("attempt-*")):
            if not (attempt / "launch.json").exists():
                raise ValueError("Unidentified attempt: " + str(attempt))
            launch = read(attempt / "launch.json")
            if launch["source"] != source or launch["freeze"] != frozen:
                raise ValueError("Foreign execution attempt: " + str(attempt))
            if (attempt / "outcome.json").exists():
                # A completed scientific failure or watchdog timeout is valid;
                # acceptance errors require diagnosis, never silent outcome selection.
                accept(home, attempt, case, source, frozen, contracts)
                records.append(dict(case=case["id"], attempt=attempt.name, status="recovered_complete_outcome"))
                break
            paths = {p.name: dict(bytes=p.stat().st_size, sha256=sha(p)) for p in attempt.iterdir() if p.is_file()}
            records.append(dict(case=case["id"], attempt=attempt.name, status="interrupted_partial_retained",
                files=paths, policy="Rerun whole incomplete native asynchronous episode with same case and sampling seed; no synthetic decision replay"))
    write(recovery_path, dict(at=time.time(), records=records))
    return [case for case in cases if not completed(work / case["id"], source, frozen)]


def model_metrics(route):
    pattern = re.compile(r"^vllm:(request_(queue|inference|prefill|decode)_time_seconds_(sum|count)|e2e_request_latency_seconds_(sum|count)|request_success_total|prompt_tokens_total|generation_tokens_total)(?:\{[^}]*\})?\s+(\S+)")
    with urllib.request.urlopen(route["url"] + "/metrics", timeout=8) as response:
        payload = response.read().decode()
    values = {}
    for line in payload.splitlines():
        hit = pattern.match(line)
        if hit:
            name, value = hit.group(1), float(hit.groups()[-1])
            values[name] = values.get(name, 0) + value
    if not any("queue_time" in name for name in values):
        raise RuntimeError("Missing vLLM queue histogram")
    return values


def settled_metrics(routes, totals):
    deadline = time.monotonic() + 30
    while True:
        with ThreadPoolExecutor(max_workers=len(routes)) as pool:
            futures = {key: pool.submit(model_metrics, route) for key, route in routes.items()}
            result = {key: future.result() for key, future in futures.items()}
        counts = {key: data.get("request_queue_time_seconds_count", 0) for key, data in result.items()}
        if counts == totals:
            return result
        if any(counts[key] > totals[key] for key in totals) or time.monotonic() > deadline:
            raise ValueError(f"vLLM request counters differ: {counts} versus {totals}")
        time.sleep(0.5)


def registered_cases(mode, shard):
    spec = read(OUT / "manifest.json")
    cases = [case for case in spec["cases" if mode == "main" else "pilot_cases"] if case["shard"] == shard]
    if len(cases) != (60 if mode == "main" else 10) or len({tuple(case["models"]) for case in cases}) != 1:
        raise ValueError("Shard is not a registered fixed-composition sequence")
    return cases


def calibration_certificate(source, frozen):
    evidence = {}
    for case in read(OUT / "manifest.json")["pilot_cases"]:
        home = OUT / "pilot" / case["id"]
        if not completed(home, source, frozen):
            raise ValueError("Calibration incomplete: " + case["id"])
        evidence[case["id"]] = sha(home / "DONE.json")
    return dict(source=source, freeze=frozen, complete=len(evidence), markers=evidence,
                gate="All registered cases accepted including unsuccessful and timed-out outcomes")


def run_shard(mode, shard):
    source, files = fingerprint()
    stamp = read(OUT / "freeze.json")
    if stamp["source"] != source or stamp["files"] != files:
        raise ValueError("Frozen source changed")
    verify_native_dependencies()
    frozen = sha(OUT / "freeze.json")
    if mode == "main":
        if read(OUT / "calibration_certificate.json") != calibration_certificate(source, frozen):
            raise ValueError("Calibration certificate differs")
    cases = registered_cases(mode, shard)
    aliases = tuple(cases[0]["models"])
    contracts = read(OUT / "prompt_inventory.json")
    work = OUT / mode
    shared = OUT / "shards" / f"{mode}-{shard}"
    shared.mkdir(parents=True, exist_ok=True)
    with (shared / "lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tag = os.getenv("SLURM_JOB_ID", "local") + "-" + uuid.uuid4().hex[:10]
        missing = recover(cases, work, source, frozen, contracts, shared / ("recovery-" + tag + ".json"))
        if not missing:
            return
        os.environ["AGENSH_SCALE_REPO"] = str(ROOT)
        for path in (SERVICES, UPSTREAM, ROOT / "scripts/agensh_scale"):
            sys.path.append(str(path))
        from agensh.pack import load_pack
        from services_scale import services
        model_services = load_module("handoff_native_serving", NATIVE / "serving.py").model_services
        logs = OUT / "logs" / tag
        logs.mkdir(parents=True, exist_ok=False)
        gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name,uuid,memory.total,driver_version", "--format=csv,noheader"], text=True).splitlines()
        if len(gpu) != len(aliases) or not all(item.startswith("NVIDIA L40S,") for item in gpu):
            raise RuntimeError(f"Expected exactly K={len(aliases)} L40S GPUs: {gpu}")
        if os.getenv("SLURM_JOB_ID") and (os.getenv("SLURM_CPUS_PER_TASK") != "16" or os.getenv("SLURM_MEM_PER_NODE") != "163840"):
            raise RuntimeError("Expected uniform 16 CPUs and 160 GiB host memory for every K")
        launch = dict(tag=tag, job=os.getenv("SLURM_JOB_ID"), array_job=os.getenv("SLURM_ARRAY_JOB_ID"),
            array_element=os.getenv("SLURM_ARRAY_TASK_ID"), host=socket.gethostname(), start=time.time(), gpu=gpu,
            restart_count=os.getenv("SLURM_RESTART_COUNT", "0"), models=list(aliases),
            cpu=len(os.sched_getaffinity(0)), requested_cpus=os.getenv("SLURM_CPUS_PER_TASK"),
            requested_memory_mib=os.getenv("SLURM_MEM_PER_NODE"), cases=[case["id"] for case in missing], freeze=frozen, source=source,
            mode=mode, shard=shard, simultaneous_episodes=1)
        write(logs / "execution.json", launch)
        pack = load_pack("blocked-team", ROOT)
        with ExitStack() as stack:
            routes = stack.enter_context(model_services(logs / "models", aliases))
            svc = stack.enter_context(services(logs / "native", gpu=False))
            if set(routes) != set(aliases):
                raise ValueError("Warmed endpoint set differs from composition")
            write(logs / "ready.json", dict(start=launch["start"], ready=time.time(), models={key: route["model"] for key, route in routes.items()}))
            cumulative = dict.fromkeys(aliases, 1)
            before = settled_metrics(routes, cumulative)
            for case in missing:
                home = work / case["id"]
                home.mkdir(parents=True, exist_ok=True)
                if completed(home, source, frozen):
                    continue
                attempt = home / ("attempt-" + tag)
                attempt.mkdir()
                write(attempt / "launch.json", dict(caseSpec=case, freeze=frozen, source=source, physical=tag,
                    job=launch["job"], host=launch["host"], fixed_allocation=gpu,
                    all_prepared_endpoints={key: route["model"] for key, route in routes.items()},
                    warmup_hashes={key: sha(logs / "models" / (key + ".warmup.json")) for key in aliases},
                    began=time.time(), block_id=case["block_id"], condition_position=case["condition_position"]))
                subprocess.run([sys.executable, str(pack.hook("prepare"))], check=True,
                    env={**os.environ, "AGENSH_TASK": case["world"], "AGENSH_TASK_OUT": str(attempt)})
                with (attempt / "worker.log").open("w") as stream:
                    subprocess.run([NODE, str(PROGRAM / "episode.mjs")],
                        input=json.dumps(dict(out=str(attempt), caseSpec=case, services={**svc, "model_routes": routes})),
                        cwd=ROOT, text=True, stdout=stream, stderr=stream, timeout=900, check=True)
                with (attempt / "events.jsonl").open() as stream:
                    for line in stream:
                        event = json.loads(line)
                        if event["kind"] == "response":
                            cumulative[event["model_key"]] += 1
                after = settled_metrics(routes, cumulative)
                write(attempt / "serving_metrics.json", dict(before=before, after=after))
                before = after
                accept(home, attempt, case, source, frozen, contracts)
        write(logs / "completed.json", dict(finished=time.time(), episodes=len(missing)))


def status():
    source, _ = fingerprint()
    frozen = sha(OUT / "freeze.json")
    spec = read(OUT / "manifest.json")
    rows = {}
    for mode, key in (("pilot", "pilot_cases"), ("main", "cases")):
        pending = [case for case in spec[key] if not completed(OUT / mode / case["id"], source, frozen)]
        rows[mode] = dict(total=len(spec[key]), complete=len(spec[key]) - len(pending),
                         pending_shards=sorted({case["shard"] for case in pending}))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    worker = commands.add_parser("worker")
    worker.add_argument("mode", choices=("pilot", "main"))
    worker.add_argument("shard", type=int)
    for name in ("freeze", "certify", "status"):
        commands.add_parser(name)
    args = parser.parse_args()
    if args.command == "worker":
        run_shard(args.mode, args.shard)
    elif args.command == "freeze":
        print(freeze())
    elif args.command == "certify":
        source, _ = fingerprint()
        certificate = calibration_certificate(source, sha(OUT / "freeze.json"))
        immutable(OUT / "calibration_certificate.json", canonical(certificate) + b"\n")
        print(json.dumps(certificate))
    else:
        print(json.dumps(status()))
