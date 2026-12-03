"""The CPU controller must yield safely before its scheduler window expires."""
import json
import os
from pathlib import Path
import signal
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import controller
from run_cases import write


def test_controller_completes_current_cycle_and_requests_requeue(tmp_path,monkeypatch):
    write(tmp_path/'operations/evaluation_submission.json',dict(complete=True))
    monkeypatch.setattr(sys,'argv',['controller','--root',str(tmp_path),'--hours','1'])
    monkeypatch.setattr(controller,'status',lambda root:dict(engineering=dict(accepted=22,expected=22),evaluation=dict(accepted=7,expected=180)))
    calls=[]
    monkeypatch.setattr(controller,'tick',lambda root,phase:calls.append(phase))
    monkeypatch.setattr(controller.time,'sleep',lambda seconds:os.kill(os.getpid(),signal.SIGUSR1))
    old={s:signal.getsignal(s) for s in [signal.SIGUSR1,signal.SIGTERM]}
    try:
        with pytest.raises(SystemExit) as stopped:controller.main()
        assert stopped.value.code==75
        assert calls==['evaluation']
        assert json.loads((tmp_path/'operations/controller_status.json').read_text())['state']=='controller_requeue_requested'
    finally:
        for sig,handler in old.items():signal.signal(sig,handler)
