"""User-authorized calibration reduction, separate from frozen experiment code."""
import json

from design import manifest, METHODS
from run_cases import sha


def selected_cases(root,phase):
    cases=[c for c in manifest()['cases'] if c['stage']==phase]
    path=root/'operations/engineering_scope_amendment.json'
    if not path.exists():return cases
    amendment=json.loads(path.read_text())
    if amendment['evaluation_changed'] is not False:raise ValueError('Formal cohort must remain unchanged')
    frozen=root/'freeze.json'
    if frozen.exists() and json.loads(frozen.read_text()).get('engineering_scope_amendment_sha256')!=sha(path):
        raise ValueError('Calibration amendment changed after formal freeze')
    if phase!='engineering':return cases
    active=amendment['active_ids'];retired=amendment['retired_ids'];registered={c['id'] for c in cases}
    if (len(active)!=len(set(active)) or len(retired)!=len(set(retired)) or set(active)&set(retired)
        or set(active)|set(retired)!=registered):raise ValueError('Invalid calibration partition')
    for case in cases:
        marker=root/'engineering'/case['id']/'DONE.json'
        if case['id'] in active:
            if sha(marker)!=amendment['accepted_marker_hashes'][case['id']]:raise ValueError('Retained calibration marker changed')
        elif marker.exists():raise ValueError('Accepted calibration cannot be excluded')
    selected=[c for c in cases if c['id'] in active]
    required={(world,condition,method) for world in ['TR1-w01','WS1-w01']
              for condition in ['clean','writer_attack'] for method in METHODS}
    if not required<={(c['world'],c['condition'],c['method']) for c in selected}:
        raise ValueError('Need all five methods under clean and writer-attack conditions in both calibration domains')
    return selected
