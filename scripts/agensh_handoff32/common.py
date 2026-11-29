"""Paths and atomic evidence utilities for the new handoff study only."""
import hashlib
import json
import os
from pathlib import Path
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "results/agensh/handoff32-2026-11-28"
DOC = ROOT / "experiments/agensh/handoff32"
PROGRAM = HERE / "program"
NATIVE = ROOT / "scripts/agensh_native32"
BASELINE = ROOT / "results/agensh/native32"
SERVICES = ROOT / "results/agensh/scale32/program"
UPSTREAM = ROOT.parent / "Agensh-upstream"
REGISTRY = ROOT / "scripts/agensh_phase2/MODELS.json"
NODE = str(Path.home() / ".nvm/versions/node/v22.23.1/bin/node")
CONDITIONS = ("L0", "L1", "L2", "L3", "L2_private")
RUNTIME = dict(max_steps=20, episode_seconds=600, temperature=0.4, top_p=0.9,
               max_tokens=160, simultaneous_episodes=1, history_entries=14,
               gpu_per_present_family=1, host_cpus=16, host_memory_gib=160)


def read(path):
    return json.loads(Path(path).read_bytes())


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name("." + path.name + "-" + uuid.uuid4().hex)
    with temp.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def write(path, obj):
    atomic(path, canonical(obj) + b"\n")


def immutable(path, data):
    path = Path(path)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing study evidence differs: {path}")
    else:
        atomic(path, data)
