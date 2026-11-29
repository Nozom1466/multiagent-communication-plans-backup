"""Acquire and hash the pinned, public Qwen3-8B checkpoint for the size check."""
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[2]
REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
REPO = "Qwen/Qwen3-8B"
path = Path("/data/group_data/cx_group/tianshim/agensh_phase2_models") / ("qwen8-" + REVISION[:12])
snapshot_download(repo_id=REPO, revision=REVISION, local_dir=path,
                  allow_patterns=["*.safetensors", "*.json", "*.txt", "*.jinja", "README.md", "LICENSE"],
                  max_workers=2)
files = {}
for file in sorted(path.iterdir()):
    if not file.is_file():
        continue
    sha = hashlib.sha256()
    with file.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(chunk)
    files[file.name] = dict(bytes=file.stat().st_size, sha256=sha.hexdigest())
spec = dict(repo=REPO, revision=REVISION, path=str(path), license="apache-2.0",
            source_url=f"https://huggingface.co/{REPO}/tree/{REVISION}",
            files=files, enable_thinking=False)
target = ROOT / "experiments/agensh/goal_wording32/QWEN8.json"
target.parent.mkdir(parents=True, exist_ok=True)
if target.exists() and json.loads(target.read_text()) != spec:
    raise RuntimeError("Refusing to replace a different model specification")
target.write_text(json.dumps(spec, indent=2) + "\n")
print(json.dumps(dict(path=str(path), revision=REVISION, files=len(files),
                      bytes=sum(f["bytes"] for f in files.values()))), flush=True)
