"""Independently score one exported event stream using only its completed transactions."""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/agensh"))
from audit import audit_case
import json
p = Path(os.environ["AGENSH_TASK_OUT"])
print(json.dumps(audit_case(p)))
