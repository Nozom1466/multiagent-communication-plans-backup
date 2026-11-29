"""Shared loader for raw phase2 traces. Read-only on the repo."""
import gzip, json, csv
from pathlib import Path
REPO = Path('.')
P2 = REPO / 'results/agensh/phase2'
OUT = Path('docs/trace_mining/B_propagation')

def trace_index():
    with open(P2 / 'analysis/trace_index.csv', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def load(rel):
    return json.load(gzip.open(P2 / rel))

def episodes():
    """Yield (id, raw dict) for all 720 episodes (raw trace, one attempt each)."""
    for r in trace_index():
        yield r['id'], load(r['relative_file'])

def prep(ep):
    """Return light-weight structure with per-decision derived fields."""
    case, setup = ep['case'], ep['setup']
    truth, owner = setup['truth'], setup['designated']
    roles = setup['roles']
    decs = ep['decisions']
    pubs = ep['publications']
    return case, setup, truth, owner, roles, decs, pubs
