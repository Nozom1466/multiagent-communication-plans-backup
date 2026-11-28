"""Materialize the dependency experiment from exact, audited primary-source hashes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
OUT=ROOT/"results/agensh/dependency"
PROGRAM=OUT/"program"
BASE=ROOT/"scripts/agensh"


def materialize():
    frozen=json.loads((ROOT/"results/agensh/main/manifest.json").read_text())
    PROGRAM.mkdir(parents=True,exist_ok=True)
    for name in ("domain.mjs","episode.mjs","audit.py"):
        src=BASE/name
        assert hashlib.sha256(src.read_bytes()).hexdigest()==frozen["sources"]["scripts/agensh/"+name]
        (PROGRAM/name).write_bytes(src.read_bytes())
    subprocess.run(["patch","--batch","--fuzz=0","-p0","-i",str(HERE/"dependency.patch")],cwd=PROGRAM,check=True)
    subprocess.run(["node","--check",str(PROGRAM/"episode.mjs")],check=True)


if __name__=="__main__": materialize()
