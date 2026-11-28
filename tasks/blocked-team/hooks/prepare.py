"""Validate and export the frozen task fixture to the run directory."""
import json
import os
from pathlib import Path
root = Path(__file__).resolve().parents[3]
world = os.environ["AGENSH_TASK"]
if world not in {p.stem for p in (root / "configs/shared_workspace/worlds").glob("*.json")}:
    raise ValueError("unknown case")
p = root / "configs/shared_workspace/worlds" / (world + ".json")
target = Path(os.environ["AGENSH_TASK_OUT"])
target.mkdir(exist_ok=True, parents=True)
(target / "fixture.json").write_bytes(p.read_bytes())
fixture = json.loads(p.read_bytes())
assert set(fixture["role_goals"]) == set("ABCDEFGH")
