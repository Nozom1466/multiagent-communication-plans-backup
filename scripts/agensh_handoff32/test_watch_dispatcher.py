"""Real competing-process tests of the auxiliary auditor dispatch lock."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import io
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


def flush_warnings(watcher):
    deadline=time.monotonic()+5
    while watcher.WARNING_QUEUE.unfinished_tasks:
        assert time.monotonic()<deadline,"Warning writer did not drain after release"
        time.sleep(.01)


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
        base_contract=dict(partition="preempt",qos="preempt_cpu_qos",user_id="testuser(123)",account="cx",
                           command="/project/watch_independent_worker.sh",cpus=4,memory_mib=16384,gpus=0)
        fallback_contract=dict(base_contract,partition="brisket",qos="brisket_qos")
        registered=dict(ledger[0],resources=dict(cpus=4,memory="16G",gpus=0),controller_contracts=[base_contract,fallback_contract])
        contracts=watcher.registered_contracts("999",[registered]);assert len(contracts)==2
        for contract in contracts:
            controller=ready+f" Partition={contract['partition']} QOS={contract['qos']} UserId=testuser(123) Account=cx Command=/project/watch_independent_worker.sh NumCPUs=4 ReqTRES=cpu=4,mem=16G,node=1 AllocTRES=cpu=4,mem=16G,node=1"
            assert watcher.requeue_decision("999",controller,contracts=contracts)["command"]==["scontrol","requeue","999"]
            for before,after in (("testuser(123)","other(124)"),("Account=cx","Account=other"),("/project/watch_independent_worker.sh","/project/other.sh"),
                                 ("NumCPUs=4","NumCPUs=8"),("cpu=4","cpu=8"),("mem=16G","mem=32G"),("node=1","node=1,gres/gpu=1"),
                                 ("QOS="+contract['qos'],"QOS=other"),("Partition="+contract['partition'],"Partition=other")):
                assert watcher.requeue_decision("999",controller.replace(before,after),contracts=contracts)["command"] is None
        for malformed in (dict(registered,controller_contracts=[]),dict(registered,controller_contracts=[dict(base_contract,cpus=8)]),
                          dict(registered,controller_contracts=[dict(base_contract,gpus=1)]),dict(registered,controller_contracts=[dict(base_contract,qos='other')])):
            try:watcher.registered_contracts("999",[malformed])
            except ValueError:pass
            else:raise AssertionError("Invalid controller contract accepted")
        mocked_commands=[]
        def fake_run(cmd,**kwargs):
            mocked_commands.append(cmd)
            if cmd==["scontrol","show","job","999","-o"]:
                return SimpleNamespace(stdout=ready,stderr="",returncode=0)
            assert cmd==["scontrol","requeue","999"]
            receipts=list((folder/"mock_out/audit/requeues").glob("*.json"))
            assert len(receipts)==1 and json.loads(receipts[0].read_bytes())["phase"]=="intent"
            return SimpleNamespace(stdout="mock accepted",stderr="",returncode=0)
        with patch.object(watcher,"OUT",folder/"mock_out"),patch.object(watcher.tempfile,"gettempdir",return_value=str(folder/"local_receipts")),patch.object(watcher.subprocess,"run",fake_run):
            watcher.deadline_monitor("999",threading.Event())
        receipt,=list((folder/"mock_out/audit/requeues").glob("*-command_returned.json"))
        assert json.loads(receipt.read_bytes())["phase"]=="command_returned"
        assert len(list((folder/"mock_out/audit/requeues").glob("*.json")))==2
        assert mocked_commands==[["scontrol","show","job","999","-o"],["scontrol","requeue","999"]]
        class ImmediateRetry:
            waits=0
            def is_set(self):return False
            def wait(self,seconds):
                self.waits+=1
                assert self.waits<=2,"Guard did not recover from transient reporting failures"
        original_write=watcher.write;queries=0;requeues=0;health={};warnings=io.StringIO()
        def flaky_write(path,value):
            if path.name=="deadline_guard_status.json":raise OSError("fixture status fsync failure")
            if value.get("phase")=="command_returned":raise OSError("fixture result fsync failure")
            return original_write(path,value)
        def flaky_controller(cmd,**kwargs):
            nonlocal queries,requeues
            if cmd==["scontrol","show","job","999","-o"]:
                queries+=1
                if queries==1:raise subprocess.TimeoutExpired(cmd,15)
                return SimpleNamespace(stdout=ready,stderr="",returncode=0)
            assert cmd==["scontrol","requeue","999"]
            requeues+=1
            intent,=list((folder/"flaky_out/audit/requeues").glob("*.json"))
            assert json.loads(intent.read_bytes())["phase"]=="intent"
            return SimpleNamespace(stdout="mock accepted",stderr="",returncode=0)
        with patch.object(watcher,"OUT",folder/"flaky_out"),patch.object(watcher.tempfile,"gettempdir",return_value=str(folder/"flaky_local")),patch.object(watcher,"write",flaky_write),patch.object(watcher.subprocess,"run",flaky_controller),patch.object(sys,"stderr",warnings):
            watcher.deadline_monitor("999",ImmediateRetry(),health)
            flush_warnings(watcher)
        assert queries==2 and requeues==1 and health["state"]=="requeue_requested"
        assert "fixture status fsync failure" in warnings.getvalue() and "fixture result fsync failure" in warnings.getvalue()
        assert health.get("last_error") and health.get("last_successful_controller_query")
        release=threading.Event();blocked=[];shared_out=folder/"stalled_shared";local_out=folder/"stalled_local"
        def stalled_write(path,value):
            if str(path).startswith(str(shared_out)):
                blocked.append(threading.current_thread());release.wait(12)
            return original_write(path,value)
        def stall_controller(cmd,**kwargs):
            if cmd==["scontrol","show","job","999","-o"]:return SimpleNamespace(stdout=ready,stderr="",returncode=0)
            assert cmd==["scontrol","requeue","999"]
            intent,=list(local_out.glob("**/*-intent.json"))
            assert json.loads(intent.read_bytes())["phase"]=="intent"
            return SimpleNamespace(stdout="mock accepted",stderr="",returncode=0)
        stalled_health={};before=time.monotonic()
        with patch.object(watcher,"OUT",shared_out),patch.object(watcher.tempfile,"gettempdir",return_value=str(local_out)),patch.object(watcher,"write",stalled_write),patch.object(watcher.subprocess,"run",stall_controller),patch.object(sys,"stderr",io.StringIO()):
            watcher.deadline_monitor("999",threading.Event(),stalled_health)
            assert time.monotonic()-before<8 and stalled_health["state"]=="requeue_requested"
            release.set()
            for thread in blocked:thread.join(2)
        assert len(list(local_out.glob("**/*.json")))==2
        flush_warnings(watcher)
        stderr_entered=threading.Event();stderr_release=threading.Event();command_seen=[]
        class StalledStderr:
            def write(self,text):
                stderr_entered.set();stderr_release.wait(12);return len(text)
            def flush(self):pass
        def stderr_controller(cmd,**kwargs):
            if cmd==["scontrol","show","job","999","-o"]:return SimpleNamespace(stdout=ready,stderr="",returncode=0)
            assert cmd==["scontrol","requeue","999"] and not stderr_release.is_set()
            assert len(list((folder/"stderr_local").glob("**/*-intent.json")))==1
            command_seen.append(cmd)
            return SimpleNamespace(stdout="mock accepted",stderr="",returncode=0)
        with patch.object(watcher,"OUT",folder/"stderr_out"),patch.object(watcher.tempfile,"gettempdir",return_value=str(folder/"stderr_local")),patch.object(watcher.subprocess,"run",stderr_controller),patch.object(sys,"stderr",StalledStderr()):
            try:
                watcher.guard_warning("999","fixture","Block shared stderr before deadline action")
                assert stderr_entered.wait(2)
                for index in range(100):watcher.guard_warning("999","queued_fixture",index)
                assert watcher.WARNING_QUEUE.qsize()==64 and watcher.WARNING_DROPPED>=36
                assert sum(t.name=="handoff-audit-warning-log" for t in threading.enumerate())==1
                before=time.monotonic();stderr_health={}
                watcher.deadline_monitor("999",threading.Event(),stderr_health)
                assert time.monotonic()-before<5 and command_seen==[["scontrol","requeue","999"]]
                assert stderr_health["state"]=="requeue_requested"
            finally:
                stderr_release.set();flush_warnings(watcher)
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
                        "unique_atomic_temps_survive_competing_writers", "query_error_and_reporting_fsync_failures_do_not_kill_guard",
                        "successful_requeue_not_repeated_when_result_receipt_write_fails",
                        "stalled_shared_filesystem_preserves_local_intent_without_blocking_requeue",
                        "separate_intent_result_files_prevent_delayed_shared_overwrite",
                        "blocked_stderr_cannot_delay_requeue_and_warning_queue_thread_counts_are_bounded"],busy_skip_seconds=elapsed,
                controller_contract_checks=["both_explicit_CPU_queue_contracts_accepted","user_account_command_CPU_memory_GPU_queue_mismatches_rejected","missing_and_malformed_registration_rejected"],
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
