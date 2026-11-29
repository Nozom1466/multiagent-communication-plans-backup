"""Real competing-process tests of the auxiliary auditor dispatch lock."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch


HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def module():
    spec=importlib.util.spec_from_file_location("audit_watch",HERE/"watch_independent.py")
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    return value


def command(folder,name,delay=0.05,fail=False):
    result=[sys.executable,str(Path(__file__).resolve()),"--dispatch",str(folder),"--name",name,"--delay",str(delay)]
    if fail:result.append("--fail")
    return result


def wait_for(path):
    deadline=time.monotonic()+8
    while not path.exists():
        if time.monotonic()>deadline:raise RuntimeError("Timed out waiting for "+str(path))
        time.sleep(.01)


def call(folder,name,delay=.05,fail=False):
    return subprocess.run(command(folder,name,delay,fail),capture_output=True,text=True)


def test():
    audit=ROOT/"results/agensh/handoff32-2026-11-28/audit"
    started=time.time()
    with tempfile.TemporaryDirectory(prefix="dispatcher-process-test-",dir=audit) as temporary:
        folder=Path(temporary)
        owner=subprocess.Popen(command(folder,"owner",.8),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        wait_for(folder/"owner.started")
        before=time.monotonic();busy=call(folder,"competing");elapsed=time.monotonic()-before
        assert busy.returncode==0 and json.loads(busy.stdout) is None and elapsed<.7
        stdout,stderr=owner.communicate(timeout=5)
        assert owner.returncode==0 and json.loads(stdout)=={"name":"owner"},stderr
        assert not (folder/"competing.started").exists()
        assert json.loads(call(folder,"after_owner").stdout)=={"name":"after_owner"}

        failed=call(folder,"failure",fail=True)
        assert failed.returncode!=0
        assert json.loads(call(folder,"after_failure").stdout)=={"name":"after_failure"}

        orphan=subprocess.Popen(command(folder,"orphan_payload",1.2),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        wait_for(folder/"orphan_payload.started")
        orphan.kill();orphan.wait(timeout=5)
        # The child still holds the inherited descriptor after dispatcher death.
        assert json.loads(call(folder,"while_orphan_alive").stdout) is None
        wait_for(folder/"orphan_payload.summary.json")
        deadline=time.monotonic()+5
        while True:
            released=call(folder,"after_orphan")
            if json.loads(released.stdout) is not None:break
            assert time.monotonic()<deadline
            time.sleep(.01)
        assert json.loads(released.stdout)=={"name":"after_orphan"}
        orphan.stdout.close();orphan.stderr.close()

        group=subprocess.Popen(command(folder,"preemption",3),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
        wait_for(folder/"preemption.started")
        os.killpg(group.pid,signal.SIGTERM);group.communicate(timeout=5)
        assert group.returncode!=0
        assert json.loads(call(folder,"after_preemption").stdout)=={"name":"after_preemption"}
        watcher=module()
        ledger=[dict(job="999",mode="formal_incremental_and_final_watcher")]
        env=dict(SLURM_JOB_ID="999",SLURM_JOB_NAME="handoff-audit-watch")
        assert watcher.registered_watcher(env,False,ledger)=="999"
        assert watcher.registered_watcher(env,True,ledger) is None
        assert watcher.registered_watcher(dict(env,SLURM_JOB_NAME="root-session"),False,ledger) is None
        assert watcher.registered_watcher(dict(env,SLURM_JOB_ID="998"),False,ledger) is None
        assert watcher.registered_watcher(dict(env,SLURM_JOB_ID="999; bad"),False,ledger) is None
        prefix="JobId=999 JobName=handoff-audit-watch JobState=RUNNING "
        assert watcher.requeue_decision("999",prefix+"TimeLimit=12:00:00 RunTime=11:57:59")["command"] is None
        ready=prefix+"TimeLimit=00:10:00 RunTime=00:08:00"
        assert watcher.requeue_decision("999",ready)["command"]==["scontrol","requeue","999"]
        for text in (ready.replace("999","998"),ready.replace("handoff-audit-watch","root-session"),ready.replace("RUNNING","PENDING")):
            assert watcher.requeue_decision("999",text)["command"] is None
        assert watcher.requeue_decision("999",prefix+"TimeLimit=UNLIMITED RunTime=00:00:00")["command"] is None
        assert watcher.slurm_seconds("1-01:02:03")==90123
        mocked_commands=[]
        def fake_run(cmd,**kwargs):
            mocked_commands.append(cmd)
            if cmd==["scontrol","show","job","999","-o"]:
                return SimpleNamespace(stdout=ready,stderr="",returncode=0)
            assert cmd==["scontrol","requeue","999"]
            receipts=list((folder/"mock_out/audit/requeues").glob("*.json"))
            assert len(receipts)==1 and json.loads(receipts[0].read_bytes())["phase"]=="intent"
            return SimpleNamespace(stdout="mock accepted",stderr="",returncode=0)
        with patch.object(watcher,"OUT",folder/"mock_out"),patch.object(watcher.subprocess,"run",fake_run):
            watcher.deadline_monitor("999",threading.Event())
        receipt,=list((folder/"mock_out/audit/requeues").glob("*.json"))
        assert json.loads(receipt.read_bytes())["phase"]=="command_returned"
        assert mocked_commands==[["scontrol","show","job","999","-o"],["scontrol","requeue","999"]]
        shared=folder/"atomic.json"
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda value:watcher.write(shared,dict(value=value)),range(40)))
        assert json.loads(shared.read_bytes())["value"] in range(40)
        assert not list(folder.glob(".atomic.json-*.tmp"))
    return dict(passed=True,started=started,finished=time.time(),same_filesystem=str(audit),new_inference=False,
                checks=["competing_dispatch_skips_without_launch", "success_releases_lock", "failure_releases_lock",
                        "dispatcher_death_preserves_live_child_lock", "child_exit_releases_inherited_lock",
                        "process_group_preemption_releases_lock", "once_root_unregistered_sessions_cannot_requeue",
                        "controller_identity_and_running_state_required", "actual_allocated_time_and_threshold_checked",
                        "requeue_command_is_arglist_same_job_only", "intent_persisted_before_mock_command_and_result_after",
                        "unique_atomic_temps_survive_competing_writers"],busy_skip_seconds=elapsed,
                actual_slurm_requeue_commands=0,wrapper_source_sha256=hashlib.sha256((HERE/"watch_independent.py").read_bytes()).hexdigest(),
                test_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--dispatch",type=Path);parser.add_argument("--payload",type=Path)
    parser.add_argument("--name");parser.add_argument("--delay",type=float,default=.05);parser.add_argument("--fail",action="store_true")
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    if args.payload:
        (args.payload/(args.name+".started")).write_text("started\n")
        time.sleep(args.delay)
        if args.fail:raise SystemExit(7)
        (args.payload/(args.name+".summary.json")).write_text(json.dumps(dict(name=args.name)))
    elif args.dispatch:
        payload=[sys.executable,str(Path(__file__).resolve()),"--payload",str(args.dispatch),"--name",args.name,"--delay",str(args.delay)]
        if args.fail:payload.append("--fail")
        result=module().dispatch_audit(payload,args.dispatch/(args.name+".log"),args.dispatch/"dispatch.lock",args.dispatch/(args.name+".summary.json"))
        print(json.dumps(result))
    else:
        result=test()
        if args.report:module().write(args.report,result)
        print(json.dumps(result,sort_keys=True))


if __name__=="__main__":main()
