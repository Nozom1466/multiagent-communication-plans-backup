"""Stable identifiers and durable JSON for the shared workspace study."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs" / "shared_workspace"
RESULTS = ROOT / "results" / "shared_workspace"
PROTOCOL = ROOT / "experiments" / "shared_workspace" / "protocol_plan.json"
ROLES = tuple("ABCDEFGH")
MASTER_SEED = 20261119


def packed(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(packed(value).encode()).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def seed(*parts):
    data = "|".join(map(str, parts)).encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:8], "big")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_text(path, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as out:
        name = out.name
        try:
            out.write(body)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(name)
            raise
    os.replace(name, path)


def write(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n")
