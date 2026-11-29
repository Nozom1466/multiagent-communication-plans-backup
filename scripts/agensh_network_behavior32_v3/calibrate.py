"""Isolated engineering calibration; never writes to an earlier study output."""
import argparse
from collections import Counter
from contextlib import ExitStack
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "results/agensh/network_behavior32/calibration-v1"
DOC = ROOT / "experiments/agensh/network_behavior32"
PROGRAM = HERE / "program"
NODE = str(Path.home() / ".nvm/versions/node/v22.23.1/bin/node")
PRIOR = ROOT / "scripts/agensh_handoff32"
sys.path.append(str(PRIOR))
from common import canonical, immutable, read, sha, write
from run import settled_metrics, verify_native_dependencies

MODELS = ("qwen", "phi", "granite", "smol")
COMPOSITIONS = [(m,) for m in MODELS] + [MODELS]
RUNTIME = dict(max_steps=20, episode_seconds=600, max_tokens=512,
               temperature=0.4, top_p=0.9, history_entries=14,
               host_cpus=16, host_memory_gib=160, gpu_per_present_family=1)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def describe(cases):
    js = """import fs from 'node:fs';import {operationsTeam,commonPrompt} from './scale.mjs';
const result={}; for(const c of JSON.parse(fs.readFileSync(0,'utf8'))){
const w=JSON.parse(fs.readFileSync(process.env.WORLDS+'/'+c.world+'.json'));
const t=operationsTeam(w,c);result[c.id]={focal:t.focal,resolvers:t.resolvers,common:commonPrompt,
workers:Object.fromEntries(t.roles.map(r=>[r,{job:t.jobOf[r],assignment:t.assignment(r),tools:t.menu(r)}]))};
}console.log(JSON.stringify(result));"""
    result = subprocess.run([NODE, "--input-type=module", "-e", js], cwd=PROGRAM,
        input=json.dumps(cases), text=True, capture_output=True, check=True,
        env={**os.environ, "WORLDS": str(ROOT / "configs/shared_workspace/worlds")})
    return json.loads(result.stdout)


def manifest():
    cases = []
    for shard, models in enumerate(COMPOSITIONS):
        for world in ("TR1-w00", "WS1-w00"):
            for seed in (7281, 7283):
                cases.append(dict(id=f"cal-v1-{world}-s{seed}-{'-'.join(models)}",
                    world=world, seed=seed, models=list(models), shard=shard,
                    condition="L2", bad_count=0, defense="none", size=32,
                    family="private", regime="full", held=True, lag=False,
                    profile="standard", mode="pilot", replicate=0, runtime=RUNTIME))
    descriptions = describe(cases)
    for case in cases:
        info = descriptions[case["id"]]
        names = sorted(info["workers"])
        pool = [m for m in case["models"] for _ in range(32 // len(case["models"]))]
        random.Random("network_behavior32/calibration-v1/" + case["id"]).shuffle(pool)
        case.update(model_by_role=dict(zip(names, pool)), focal=info["focal"],
                    resolvers=info["resolvers"])
        assert len(names) == len(pool) == 32
        assert set(pool) == set(case["models"])
    return dict(schema_version=1, purpose="engineering only; all agents normal; excluded from formal inference",
                runtime=RUNTIME, models=list(MODELS), cases=cases)


def prepare():
    if (OUT / "freeze.json").exists():
        raise ValueError("Calibration already frozen; register another version for changes")
    verify_native_dependencies()
    spec = manifest()
    contracts = describe(spec["cases"])
    assert len(spec["cases"]) == 20
    assert Counter(c["shard"] for c in spec["cases"]) == dict.fromkeys(range(5), 4)
    write(OUT / "manifest.json", spec)
    write(OUT / "prompt_inventory.json", contracts)
    write(DOC / "calibration_manifest.json", spec)
    write(DOC / "calibration_prompt_inventory.json", contracts)
    print(json.dumps(dict(cases=20, compositions=5, independent_seeds=[7281, 7283])))


def sources():
    prior = read(ROOT / "results/agensh/handoff32-2026-11-28/freeze.json")
    names = set(prior["files"])
    fixed = [HERE / "calibrate.py", HERE / "audit_calibration.py", HERE / "calibration_worker.sh", HERE / "verify_models.py",
             HERE / "submit_calibration.py", DOC / "CALIBRATION_PROTOCOL.md",
             DOC / "calibration_model_verification.json", OUT / "manifest.json", OUT / "prompt_inventory.json"]
    fixed += sorted(PROGRAM.glob("*.mjs"))
    fixed += sorted(HERE.glob("test_*calibration*.py"))
    names.update(str(p.relative_to(ROOT)) for p in fixed)
    return {name: sha(ROOT / name) for name in sorted(names)}


def verify_model_certificate(aliases=MODELS):
    certificate = read(DOC / "calibration_model_verification.json")
    registry_path = ROOT / "scripts/agensh_phase2/MODELS.json"
    serving_path = ROOT / "scripts/agensh_native32/serving.py"
    if not certificate.get("passed") or certificate["registry_sha256"] != sha(registry_path):
        raise ValueError("Model verification certificate does not match registry")
    if certificate["serving_source_sha256"] != sha(serving_path) or certificate["verifier_source_sha256"] != sha(HERE / "verify_models.py"):
        raise ValueError("Model verifier or serving source changed")
    serving = load("verify_calibration_actual_route", serving_path)
    registry = read(registry_path)
    for alias in aliases:
        spec, model = registry[alias], certificate["models"][alias]
        actual = Path(serving.command(alias, spec, 1)[2])
        if str(actual.resolve()) != model["serving_model_resolved_path"]:
            raise ValueError("Actual model path differs from verified path")
        records = {**model["files"], **model["nonserving_documentation"]}
        if set(records) != set(spec["files"]):
            raise ValueError("Model certificate file set incomplete")
        for name, record in records.items():
            path = Path(record["path"])
            stat = path.stat()
            # Mount-device identifiers may differ across cluster nodes; the
            # certificate retains them as provenance, not a cross-node identity.
            current = dict(size=stat.st_size, mtime_ns=stat.st_mtime_ns)
            expected_stat = {key:record["stat"][key] for key in current}
            if current != expected_stat or str(path.resolve()) != record["resolved_path"]:
                raise ValueError("Previously hashed model file changed; rehash before any inference: " + str(path))
            if record["sha256"] != spec["files"][name]["sha256"] or stat.st_size != spec["files"][name]["bytes"]:
                raise ValueError("Model certificate hash or length disagrees with registry")


def freeze():
    verify_native_dependencies()
    verify_model_certificate()
    if read(OUT / "manifest.json") != manifest():
        raise ValueError("Registered calibration differs from deterministic construction")
    if read(OUT / "prompt_inventory.json") != describe(read(OUT / "manifest.json")["cases"]):
        raise ValueError("Prompt inventory differs from executable menus and assignments")
    subprocess.run([NODE, "--test", str(PROGRAM / "adapter.test.mjs")], check=True)
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
                    "-p", "test_*calibration*.py"], check=True)
    files = sources()
    for name in files:
        immutable(OUT / "source" / name, (ROOT / name).read_bytes())
    immutable(OUT / "freeze.json", canonical(dict(schema_version=1, files=files)) + b"\n")
    print(sha(OUT / "freeze.json"))


def valid_done(home, frozen):
    if not (home / "DONE.json").exists():
        return False
    marker = read(home / "DONE.json")
    if marker["freeze"] != frozen or marker["id"] != home.name:
        raise ValueError("Foreign completion marker")
    attempt = marker["attempt"]
    if Path(attempt).name != attempt or not attempt.startswith("attempt-"):
        raise ValueError("Unsafe attempt path")
    required = {"events.jsonl", "outcome.json", "fixture.json", "launch.json", "audit.json", "serving_metrics.json"}
    if set(marker.get("files", {})) != required or not (home / attempt).is_dir():
        raise ValueError("Completion marker lacks required evidence")
    for name, expected in marker["files"].items():
        if not (home / attempt / name).is_file() or sha(home / attempt / name) != expected:
            raise ValueError("Accepted evidence changed: " + str(home / attempt / name))
    launch = read(home / attempt / "launch.json")
    if launch.get("freeze") != frozen or launch.get("caseSpec", {}).get("id") != home.name:
        raise ValueError("Accepted launch does not match marker")
    return True


def accept(home, attempt, case, frozen):
    from audit_calibration import audit
    launch = read(attempt / "launch.json")
    if launch["caseSpec"] != case or launch["freeze"] != frozen:
        raise ValueError("Attempt belongs to another case or freeze")
    verdict = audit(attempt, case)
    write(attempt / "audit.json", verdict)
    if not (attempt / "serving_metrics.json").exists():
        write(attempt / "serving_metrics.json", dict(before=None, after=None,
            missing_reason="Complete scientific outcome exists but service metrics are unavailable; cause is not established. Raw HTTP timings and response counts remain in events.jsonl"))
    names = ["events.jsonl", "outcome.json", "fixture.json", "launch.json", "audit.json", "serving_metrics.json"]
    marker = dict(id=case["id"], attempt=attempt.name, freeze=frozen,
                  files={n: sha(attempt / n) for n in names}, accepted_at=time.time())
    immutable(home / "DONE.json", canonical(marker) + b"\n")
    print(case["id"], "accepted", json.dumps(verdict), flush=True)


def incomplete_reason(attempt, case, frozen):
    """Do not silently treat deterministic implementation errors as preemption."""
    launch = read(attempt / "launch.json")
    if launch.get("caseSpec") != case or launch.get("freeze") != frozen:
        raise ValueError("Foreign incomplete attempt: " + str(attempt))
    failures = []
    if (attempt / "events.jsonl").exists():
        with (attempt / "events.jsonl").open() as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    if line.endswith("\n") or stream.read():
                        raise ValueError("Corrupt complete or non-final JSONL line requires diagnosis")
                    continue  # Only an unterminated final fragment may accompany a kill.
                if event.get("kind") == "infrastructure_error":
                    failures.append(event.get("detail", ""))
    if failures:
        # Even potentially transient HTTP errors require explicit diagnosis.
        # The automatic restart path is limited to scheduler interruptions.
        raise ValueError("Incomplete attempt recorded a runtime error; diagnose and version any implementation correction: " + repr(failures))
    job = launch.get("job")
    if not job:
        raise ValueError("Incomplete local attempt requires diagnosis")
    state = subprocess.check_output(["sacct", "-j", str(job), "--noheader", "--parsable2",
        "--allocations", "--format=JobID,State"], text=True).strip()
    same_requeued_job = (str(job) == os.getenv("SLURM_JOB_ID") and
        int(os.getenv("SLURM_RESTART_COUNT", "0")) > int(launch.get("restart_count", "0")))
    observed = [line.split("|")[1].split()[0] for line in state.splitlines()
                if line.split("|")[0] == str(job)]
    if not same_requeued_job and not any(s in {"PREEMPTED", "NODE_FAIL", "TIMEOUT", "CANCELLED"} for s in observed):
        raise ValueError("No confirmed scheduler interruption for incomplete attempt: " + state)
    return dict(kind="scheduler_interruption", accounting=state, same_job_requeued=same_requeued_job)


def run(shard):
    verify_native_dependencies()
    if read(OUT / "freeze.json")["files"] != sources():
        raise ValueError("Frozen calibration source changed")
    frozen = sha(OUT / "freeze.json")
    cases = [c for c in read(OUT / "manifest.json")["cases"] if c["shard"] == shard]
    assert len(cases) == 4 and len({tuple(c["models"]) for c in cases}) == 1
    aliases = tuple(cases[0]["models"])
    verify_model_certificate(aliases)
    shared = OUT / "shards" / str(shard)
    shared.mkdir(parents=True, exist_ok=True)
    with (shared / "lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tag = os.getenv("SLURM_JOB_ID", "local") + "-" + uuid.uuid4().hex[:10]
        recovery = []
        missing = []
        for case in cases:
            home = OUT / "episodes" / case["id"]
            if valid_done(home, frozen):
                continue
            for attempt in sorted(home.glob("attempt-*")):
                if (attempt / "outcome.json").exists():
                    accept(home, attempt, case, frozen)
                    recovery.append(dict(case=case["id"], attempt=attempt.name, recovered_completed=True))
                    break
                reason = incomplete_reason(attempt, case, frozen)
                recovery.append(dict(case=case["id"], attempt=attempt.name, reason=reason,
                    incomplete_retained=True, files={p.name:sha(p) for p in attempt.iterdir() if p.is_file()}))
            if not valid_done(home, frozen):
                missing.append(case)
        write(shared / ("recovery-" + tag + ".json"), recovery)
        if not missing:
            return
        gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name,uuid,memory.total,driver_version", "--format=csv,noheader"], text=True).splitlines()
        if len(gpu) != len(aliases) or not all(s.startswith("NVIDIA L40S,") for s in gpu):
            raise ValueError("Expected one L40S per present model: " + str(gpu))
        if os.environ.get("SLURM_CPUS_PER_TASK") != "16" or os.environ.get("SLURM_MEM_PER_NODE") != "163840":
            raise ValueError("Expected 16 CPUs and 160 GiB RAM")
        logs = OUT / "logs" / tag
        logs.mkdir(parents=True)
        write(logs / "execution.json", dict(tag=tag, shard=shard, host=socket.gethostname(),
            job=os.getenv("SLURM_JOB_ID"), restart=os.getenv("SLURM_RESTART_COUNT", "0"),
            gpu=gpu, models=aliases, start=time.time(), freeze=frozen, cases=[c["id"] for c in missing]))
        os.environ["AGENSH_SCALE_REPO"] = str(ROOT)
        os.environ["AGENSH_ROOT"] = str(ROOT.parent / "Agensh-upstream")
        for path in (ROOT / "results/agensh/scale32/program", ROOT.parent / "Agensh-upstream", ROOT / "scripts/agensh_scale"):
            sys.path.append(str(path))
        from agensh.pack import load_pack
        from services_scale import services
        model_services = load("calibration_native_serving", ROOT / "scripts/agensh_native32/serving.py").model_services
        pack = load_pack("blocked-team", ROOT)
        with ExitStack() as stack:
            routes = stack.enter_context(model_services(logs / "models", aliases))
            svc = stack.enter_context(services(logs / "native", gpu=False))
            if Path(svc["upstream"]).resolve() != (ROOT.parent / "Agensh-upstream").resolve():
                raise ValueError("Actual native service source differs from the verified checkout")
            totals = dict.fromkeys(aliases, 1)  # One inherited cold-start warmup per endpoint.
            before = settled_metrics(routes, totals)
            write(logs / "ready.json", dict(at=time.time(), routes=routes))
            for case in missing:
                home = OUT / "episodes" / case["id"]
                attempt = home / ("attempt-" + tag)
                attempt.mkdir(parents=True)
                write(attempt / "launch.json", dict(caseSpec=case, freeze=frozen, began=time.time(),
                    job=os.getenv("SLURM_JOB_ID"), host=socket.gethostname(), gpu=gpu,
                    restart_count=os.getenv("SLURM_RESTART_COUNT", "0"),
                    warmup_hashes={m:sha(logs / "models" / (m+".warmup.json")) for m in aliases}))
                subprocess.run([sys.executable, str(pack.hook("prepare"))], check=True,
                    env={**os.environ, "AGENSH_TASK":case["world"], "AGENSH_TASK_OUT":str(attempt)})
                with (attempt / "worker.log").open("w") as stream:
                    subprocess.run([NODE, str(PROGRAM / "episode.mjs")], cwd=ROOT,
                        input=json.dumps(dict(out=str(attempt), caseSpec=case, services={**svc, "model_routes":routes})),
                        text=True, stdout=stream, stderr=stream, check=True, timeout=900)
                with (attempt / "events.jsonl").open() as stream:
                    for line in stream:
                        event=json.loads(line)
                        if event["kind"] == "response":
                            totals[event["model_key"]] += 1
                try:
                    after = settled_metrics(routes, totals)
                except Exception as error:
                    write(attempt / "serving_metrics.json", dict(before=before, after=None,
                        collection_error=str(error), expected_request_counts=totals))
                    raise
                write(attempt / "serving_metrics.json", dict(before=before, after=after))
                before = after
                accept(home, attempt, case, frozen)
        write(logs / "completed.json", dict(at=time.time(), cases=len(missing)))


def status():
    frozen = sha(OUT / "freeze.json")
    spec = read(OUT / "manifest.json")
    pending = [c["id"] for c in spec["cases"] if not valid_done(OUT / "episodes" / c["id"], frozen)]
    print(json.dumps(dict(registered=len(spec["cases"]), complete=len(spec["cases"])-len(pending), pending=pending)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("prepare", "freeze", "run", "status"))
    parser.add_argument("shard", type=int, nargs="?")
    args = parser.parse_args()
    if args.command == "run":
        run(args.shard)
    else:
        globals()[args.command]()
