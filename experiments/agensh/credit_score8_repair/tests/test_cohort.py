"""Shorter engineering must preserve all accepted cases and all formal cases."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cohort import selected_cases
from design import manifest
from run_cases import sha,write


def amended(root):
    engineering=[c for c in manifest()['cases'] if c['stage']=='engineering']
    active=[c['id'] for c in engineering if c['condition']!='nonwriter_attack']
    retired=[c['id'] for c in engineering if c['id'] not in active]
    hashes={}
    for case_id in active:
        p=root/'engineering'/case_id/'DONE.json';write(p,dict(id=case_id));hashes[case_id]=sha(p)
    path=root/'operations/engineering_scope_amendment.json'
    write(path,dict(evaluation_changed=False,active_ids=active,retired_ids=retired,accepted_marker_hashes=hashes))
    return path,retired


def test_reduce_only_engineering(tmp_path):
    amended(tmp_path)
    assert len(selected_cases(tmp_path,'engineering'))==20
    assert selected_cases(tmp_path,'evaluation')==[c for c in manifest()['cases'] if c['stage']=='evaluation']
    assert len(selected_cases(tmp_path,'evaluation'))==180


def test_cannot_hide_an_accepted_calibration(tmp_path):
    _,retired=amended(tmp_path)
    write(tmp_path/'engineering'/retired[0]/'DONE.json',dict(accepted=True))
    with pytest.raises(ValueError,match='cannot be excluded'):selected_cases(tmp_path,'engineering')


def test_frozen_amendment_cannot_change(tmp_path):
    path,_=amended(tmp_path)
    write(tmp_path/'freeze.json',dict(engineering_scope_amendment_sha256=sha(path)))
    assert len(selected_cases(tmp_path,'engineering'))==20
    data=json.loads(path.read_text());data['changed']=True;write(path,data)
    with pytest.raises(ValueError,match='changed after formal freeze'):selected_cases(tmp_path,'evaluation')
