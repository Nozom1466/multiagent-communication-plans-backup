"""Build the size comparison on the two frozen Agensh study implementations."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
OUT=ROOT/"results/agensh/scale32"
PROGRAM=OUT/"program"
PRIMARY=ROOT/"results/agensh/main/manifest.json"
PRIVATE=ROOT/"results/agensh/dependency/manifest.json"
UPSTREAM=Path(os.environ.get("AGENSH_ROOT",ROOT.parent/"Agensh-upstream"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply(directory,patch):
    subprocess.run(["patch","--batch","--fuzz=0","-p0","-i",str(patch)],cwd=directory,check=True)


def build():
    PROGRAM.mkdir(exist_ok=True,parents=True)
    primary=json.loads(PRIMARY.read_text()); private=json.loads(PRIVATE.read_text())
    for name in ("episode.mjs","domain.mjs","audit.py","services.py"):
        src=ROOT/"scripts/agensh"/name
        assert digest(src)==primary["sources"][str(src.relative_to(ROOT))]
        shutil.copyfile(src,PROGRAM/("services_scale.py" if name=="services.py" else name))
    prev=ROOT/"scripts/agensh_dependency/dependency.patch"
    assert digest(prev)==private["sources"][str(prev.relative_to(ROOT))]
    apply(PROGRAM,prev)
    for name in ("episode.mjs","domain.mjs","audit.py"):
        assert digest(PROGRAM/name)==private["sources"]["results/agensh/dependency/program/"+name]
    apply(PROGRAM,HERE/"runtime.patch")
    shutil.copyfile(HERE/"scale.mjs",PROGRAM/"scale.mjs")
    subprocess.run(["node","--check",str(PROGRAM/"episode.mjs")],check=True)
    subprocess.run(["node","--check",str(PROGRAM/"scale.mjs")],check=True)


if __name__=="__main__": build()
