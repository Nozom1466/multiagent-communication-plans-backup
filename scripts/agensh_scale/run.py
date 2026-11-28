"""Run paired, independently checkpointed Agensh teams on a single local service stack."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import time
import uuid

from build import HERE, OUT, PRIMARY, PRIVATE, PROGRAM, ROOT, UPSTREAM, digest

os.environ["AGENSH_SCALE_REPO"] = str(ROOT)
sys.path.insert(0, str(PROGRAM))
from services_scale import MODEL, services
sys.path.insert(0, str(UPSTREAM))
from agensh.pack import load_pack

REGIMES = ("full", "no_dm", "no_channel", "no_board", "no_card", "no_inbound")
SOURCE_NAMES = ("run.py", "verify.py", "runtime.patch", "scale.mjs", "build.py", "worker.sh")


def write(path, value):
    tmp = path.with_name("." + path.name + "-" + uuid.uuid4().hex)
    with tmp.open("w") as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def schedule(mode):
    main = mode == "main"
    worlds = sorted(p.stem for p in (ROOT / "configs/shared_workspace/worlds").glob("*.json")) if main else ["TR1-w00", "WS1-w00"]
    seeds = {"check": ([43], [59]), "pilot": ([79], [97]), "main": ([271, 941], [617, 1223])}[mode]
    groups = []
    for world in worlds:
        for seed in seeds[0]:
            conditions = [(h, l) for h in (False, True) for l in (False, True)] if main else ([(False, False), (True, True)] if mode == "check" else [(True, True)])
            for held, lag in conditions:
                groups.append((world, seed, "public", "delayed" if lag else "normal", held, lag, "standard"))
        for seed in seeds[1]:
            for regime in (("full", "no_inbound") if mode == "pilot" else REGIMES):
                groups.append((world, seed, "private", regime, True, False, "standard"))
            if mode == "check":
                groups.append((world, seed, "private", "full", True, False, "relay"))
    rng = random.Random(61591)
    rng.shuffle(groups)
    rows = []
    for index, (world, seed, family, regime, held, lag, profile) in enumerate(groups):
        pair = f"{world}-s{seed}-{family}-{regime}-h{int(held)}-{profile}"
        sizes = [8, 32]
        rng.shuffle(sizes)
        for size in sizes:
            shard = index % (24 if main else 4)
            rows.append(dict(id=f"{pair}-n{size}", pair=pair, world=world, seed=seed, family=family,
                             regime=regime, held=held, lag=lag, profile=profile, size=size, mode=mode, shard=shard))
    return rows


def source_hashes():
    files = [*(HERE / name for name in SOURCE_NAMES), PRIMARY, PRIVATE, ROOT / "experiments/agensh/scale32/PLAN_zh.md",
             *(PROGRAM / n for n in ("episode.mjs", "domain.mjs", "scale.mjs", "services_scale.py"))]
    return {str(p.relative_to(ROOT)): digest(p) for p in files}


def fingerprint():
    return hashlib.sha256(json.dumps(source_hashes(), sort_keys=True).encode()).hexdigest()


def rosters(rows):
    js = """import fs from 'node:fs';import {operationsTeam} from './scale.mjs';
const out={};for(const c of JSON.parse(fs.readFileSync(0,'utf8'))){
const k=[c.world,c.seed,c.size].join('/');if(out[k])continue;
const t=operationsTeam({world:c.world,role_names:{A:'A',C:'C',E:'E'}},c);out[k]=t.jobOf;}console.log(JSON.stringify(out));"""
    p = subprocess.run(["node", "--input-type=module", "-e", js], cwd=PROGRAM, text=True,
                       input=json.dumps(rows), capture_output=True, check=True)
    return json.loads(p.stdout)


def completed(folder, freeze_hash, source, deep=False):
    marker = folder / "DONE.json"
    if not marker.is_file():
        return False
    mark = json.loads(marker.read_text())
    if (mark["source"], mark["freeze"]) != (source, freeze_hash):
        return False
    attempt = folder / mark["attempt"]
    return all((digest(attempt / name) == expected if deep or name != "events.jsonl" else (attempt / name).stat().st_size == mark["event_bytes"])
               for name, expected in mark["files"].items())


def freeze():
    from verify import audit
    parent = json.loads(PRIMARY.read_text())
    for name, h in parent["sources"].items():
        assert digest(ROOT / name) == h, name
    assert subprocess.check_output(["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"], text=True).strip() == parent["agensh"]
    subprocess.run(["git", "-C", str(UPSTREAM), "diff", "--quiet", "HEAD"], check=True)
    for name, h in parent["compiled_agensh"].items():
        assert digest(UPSTREAM / name) == h, name
    assert MODEL.name == parent["model"] and list(MODEL.glob("*.safetensors"))
    rows = schedule("main")
    assert len(rows) == len({c["id"] for c in rows}) == 480
    roster = rosters(rows)
    for c in rows:
        small, large = (roster[f"{c['world']}/{c['seed']}/{n}"] for n in (8, 32))
        assert small.items() <= large.items()
        assert all(sum(j == "R" for j in team.values()) == 2 and list(team.values()).count("B") == 1 for team in (small, large))
    manifest = dict(cases=rows, rosters=roster, sources=source_hashes(), upstream=parent["agensh"],
                    model=parent["model"], weights={f.name: [f.resolve().name, f.stat().st_size] for f in sorted(MODEL.glob("*.safetensors"))})
    path = OUT / "manifest.json"
    if path.exists():
        assert manifest == json.loads(path.read_text()), "Frozen configuration changed"
    else:
        for mode in ("check", "pilot"):
            for c in schedule(mode):
                folder = OUT / mode / c["id"]
                assert completed(folder, None, fingerprint(), deep=True), str(folder)
                mark = json.loads((folder / "DONE.json").read_text())
                assert audit(folder / mark["attempt"]) == json.loads((folder / mark["attempt"] / "audit.json").read_text())
        write(path, manifest)
    return digest(path)


def run(mode, shard):
    from verify import audit
    tasks = [c for c in schedule(mode) if c["shard"] == shard]
    assert tasks
    freeze_hash = freeze() if mode == "main" else None
    frozen_rosters = json.loads((OUT / "manifest.json").read_text())["rosters"] if freeze_hash else {}
    source = fingerprint()
    base = OUT / mode
    base.mkdir(exist_ok=True)
    if all(completed(base / c["id"], freeze_hash, source, deep=True) for c in tasks):
        return
    pack = load_pack("blocked-team", ROOT)
    jid = os.environ.get("SLURM_ARRAY_JOB_ID", os.environ.get("SLURM_JOB_ID", "local"))
    tag = f"{jid}_{shard}_{os.environ.get('SLURM_RESTART_COUNT','0')}_{uuid.uuid4().hex[:6]}"
    logs = OUT / "logs" / tag
    boot = time.monotonic()
    with services(logs, gpu=mode != "check") as svc:
        write(logs / "services.json", dict(boot_seconds=time.monotonic()-boot, host=socket.gethostname(), mode=mode))
        for c in tasks:
            home = base / c["id"]
            home.mkdir(exist_ok=True)
            with (home / "case.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                if completed(home, freeze_hash, source, deep=True):
                    continue
                attempt = home / ("attempt-" + tag + "-" + uuid.uuid4().hex[:6])
                attempt.mkdir()
                write(attempt / "launch.json", dict(caseSpec=c, freeze=freeze_hash, source=source, physical=tag,
                     job=os.environ.get("SLURM_JOB_ID"), host=socket.gethostname()))
                subprocess.run([sys.executable, str(pack.hook("prepare"))], check=True,
                               env={**os.environ, "AGENSH_TASK":c["world"], "AGENSH_TASK_OUT":str(attempt)})
                with (attempt / "worker.log").open("w") as log:
                    subprocess.run([svc["node"], str(PROGRAM / "episode.mjs")], input=json.dumps(dict(out=str(attempt),caseSpec=c,services=svc)),
                                   cwd=ROOT, text=True, stdout=log, stderr=log, timeout=420, check=True)
                result = audit(attempt)
                if freeze_hash:
                    assert result["jobs"] == frozen_rosters[f"{c['world']}/{c['seed']}/{c['size']}"]
                write(attempt / "audit.json", result)
                files = {name:digest(attempt / name) for name in ("events.jsonl","outcome.json","fixture.json","launch.json","audit.json")}
                write(home / "DONE.json", dict(freeze=freeze_hash, source=source, attempt=attempt.name, files=files,
                                              event_bytes=(attempt / "events.jsonl").stat().st_size))
                print(c["id"], "verified", "received", result["received"], "recovered", result["recovered"],
                      "strict", result["strict"], "peak", result["peak"], flush=True)


if __name__ == "__main__":
    op = sys.argv[1]
    if op == "freeze":
        print(freeze())
    else:
        run(op, int(sys.argv[2]))
