"""Interrupted submission must not duplicate already recorded GPU allocations."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from operations import submit
from run_cases import sha,write


def prepared(tmp_path):
    policy=tmp_path/'operations/allocation_policy.json'
    write(policy,dict(partition='preempt',qos='preempt_qos',gpu='A100_40GB'))
    frozen=tmp_path/'freeze.json';write(frozen,dict(allocation_policy_sha256=sha(policy)))
    return frozen


def test_resume_partial_submission_without_repeating_recorded_jobs(tmp_path):
    frozen=prepared(tmp_path)
    with patch('operations.subprocess.check_output',side_effect=['101\n',subprocess.CalledProcessError(1,['sbatch'])]):
        with pytest.raises(subprocess.CalledProcessError):submit(tmp_path,frozen,3)
    assert len(json.loads((tmp_path/'operations/evaluation_submission.json').read_text())['jobs'])==1
    with patch('operations.subprocess.check_output',side_effect=['102\n','103\n']) as call:
        jobs=submit(tmp_path,frozen,3)
        assert call.call_count==2
        assert [(j['shard'],j['job']) for j in jobs]==[(0,'101'),(1,'102'),(2,'103')]
    with patch('operations.subprocess.check_output') as call:
        assert submit(tmp_path,frozen,3)==jobs
        call.assert_not_called()


def test_resume_rejects_changed_freeze_or_partitioning(tmp_path):
    frozen=prepared(tmp_path)
    with patch('operations.subprocess.check_output',return_value='101\n'):
        submit(tmp_path,frozen,1)
    with patch('operations.subprocess.check_output') as call:
        with pytest.raises(SystemExit):submit(tmp_path,frozen,2)
        write(frozen,dict(changed=True))
        with pytest.raises(SystemExit):submit(tmp_path,frozen,1)
        call.assert_not_called()
