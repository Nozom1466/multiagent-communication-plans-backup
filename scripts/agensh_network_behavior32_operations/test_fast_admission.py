"""Synthetic CPU fixtures only: no scheduler mutations or scientific outcomes."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock,patch

import fast_admission as f

sys.path.insert(0,str(f.V3))
import analysis_extract as x
import main_run as runner
import main_submit as original
import watch


def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value))


class Fixture:
    def __init__(self,root):
        self.root=Path(root);self.out=self.root/'runtime';self.analysis=self.out/'analysis'/f.CORE
        self.cid='synthetic-case';self.case={'id':self.cid,'mode':'main','synthetic':True}
        self.home=self.out/'main/episodes'/self.cid;self.attempt=self.home/'attempt-synthetic';self.attempt.mkdir(parents=True)
        for name in runner.EVIDENCE:write(self.attempt/name,dict(synthetic=True))
        write(self.attempt/'audit.json',dict(passed=True,independent=True))
        write(self.attempt/'launch.json',dict(freeze=f.FREEZE,caseSpec=runner.derive_execution_case(self.case,f.FREEZE)))
        self.marker=dict(id=self.cid,freeze=f.FREEZE,attempt=self.attempt.name,
                         files={n:f.sha(self.attempt/n) for n in runner.EVIDENCE})
        write(self.home/'DONE.json',self.marker)
        self.features=self.analysis/'main/features';self.cache=self.features/'cases'/self.cid;self.cache.mkdir(parents=True)
        self.code=x._code_binding()
        source=dict(path=str(self.attempt),files={n:self.marker['files'][n] for n in ('events.jsonl','outcome.json','fixture.json','audit.json')},
                    done_path=str(self.home/'DONE.json'),done_sha256=f.sha(self.home/'DONE.json'))
        (self.cache/'agents.csv').write_text('synthetic,only\n')
        self.meta=dict(version=x.VERSION,case_id=self.cid,data_cohort='formal_main',scientific_data=True,source=source,code=self.code,
            counts={'agents':32,'episodes':1},outputs={'agents.csv':f.sha(self.cache/'agents.csv')},
            fingerprint=x.object_sha(dict(version=x.VERSION,source=source,code=self.code)))
        write(self.cache/'manifest.json',self.meta)
        self.index=dict(case_id=self.cid,path='cases/'+self.cid,attempt=str(self.attempt),fingerprint=self.meta['fingerprint'],
            reuse_hint=dict(version=1,manifest_sha256=f.sha(self.cache/'manifest.json'),
                            evidence_stamps=x._evidence_stamps(self.attempt),cache_stamps=x._cache_stamps(self.cache,self.meta)))
        self.indexmeta=dict(version=x.VERSION,data_cohort='formal_main',analysis_source_fingerprint=f.CORE,
                            execution_freeze=f.FREEZE,cases=[self.index])
        write(self.features/'manifest.json',self.indexmeta)
        self.backend=SimpleNamespace(read=f.read,EVIDENCE=runner.EVIDENCE,derive_execution_case=runner.derive_execution_case,
                                     valid_done=Mock(wraps=runner.valid_done))
        self.guard=SimpleNamespace(check=Mock(),pin={'fingerprint':'synthetic-operator'})
        self.e=f.Evidence.__new__(f.Evidence)
        self.e.backend=self.backend;self.e.extractor=x;self.e.guard=self.guard;self.e.out=self.out;self.e.analysis=self.analysis
        self.e.cases={'main':{self.cid:self.case},'pilot':{}};self.e.code=self.code
        self.e.indexes={};self.e.memo={};self.e.anchors={};self.e.counts=Counter()
    def valid(self):return self.e.valid_done(self.home,f.FREEZE)


class CacheTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.fx=Fixture(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_actual_frozen_fast_cache_matches_original_acceptance(self):
        self.assertTrue(runner.valid_done(self.fx.home,f.FREEZE))
        self.assertTrue(self.fx.valid());self.assertTrue(self.fx.valid())
        self.fx.backend.valid_done.assert_not_called()
        self.assertEqual(self.fx.e.counts['analysis_cache_stat_reuse'],2)
    def test_missing_cache_falls_back_once_then_stat_reuses_full_acceptance(self):
        (self.fx.features/'manifest.json').unlink()
        self.assertTrue(self.fx.valid());self.assertTrue(self.fx.valid())
        self.assertEqual(self.fx.backend.valid_done.call_count,1)
        self.assertEqual(self.fx.e.counts['full_verified_stat_reuse'],1)
    def test_tamper_same_size_restored_mtime_cannot_reuse_acceptance(self):
        self.assertTrue(self.fx.valid());p=self.fx.attempt/'events.jsonl';old=p.stat()
        p.write_text(p.read_text().replace('true','True'));os.utime(p,ns=(old.st_atime_ns,old.st_mtime_ns))
        with self.assertRaisesRegex(ValueError,'Accepted evidence changed'):self.fx.valid()
        self.assertEqual(self.fx.backend.valid_done.call_count,1)
    def test_full_memo_detects_changed_raw_with_unchanged_done(self):
        (self.fx.features/'manifest.json').unlink();self.assertTrue(self.fx.valid())
        (self.fx.attempt/'fixture.json').write_text('changed')
        with self.assertRaisesRegex(ValueError,'Accepted evidence changed'):self.fx.valid()
        self.assertEqual(self.fx.backend.valid_done.call_count,2)
    def test_optional_absent_audit_becomes_present_forces_full_check(self):
        write(self.fx.attempt/'main_audit.json',dict(synthetic=True))
        self.assertTrue(self.fx.valid());self.fx.backend.valid_done.assert_called_once()
    def test_cross_mount_device_does_not_get_stripped(self):
        self.fx.indexmeta['cases'][0]['reuse_hint']['evidence_stamps'][str(self.fx.attempt/'events.jsonl')][0]+=1
        write(self.fx.features/'manifest.json',self.fx.indexmeta)
        self.assertTrue(self.fx.valid());self.fx.backend.valid_done.assert_called_once()
    def test_changed_output_or_code_uses_original_full_check(self):
        (self.fx.cache/'agents.csv').write_text('new cache bytes')
        self.assertTrue(self.fx.valid());self.fx.backend.valid_done.assert_called_once()
        self.fx.e.memo.clear();self.fx.e.code={**self.fx.code,'extractor_sha256':'changed'}
        self.assertTrue(self.fx.valid());self.assertEqual(self.fx.backend.valid_done.call_count,2)
    def test_marker_foreign_identity_and_missing_marker_are_not_accepted(self):
        self.assertTrue(self.fx.valid());self.fx.marker['id']='foreign';write(self.fx.home/'DONE.json',self.fx.marker)
        with self.assertRaisesRegex(ValueError,'Malformed'):self.fx.valid()
        (self.fx.home/'DONE.json').unlink()
        with self.assertRaisesRegex(ValueError,'disappeared'):self.fx.valid()
    def test_wrong_registered_case_even_with_valid_hashes_rejected(self):
        self.fx.e.cases['main'][self.fx.cid]['synthetic']='different'
        with self.assertRaisesRegex(ValueError,'launch differs'):self.fx.valid()
    def test_unbound_index_falls_back_but_foreign_cohort_is_hard_hold(self):
        self.fx.indexmeta['analysis_source_fingerprint']='other';write(self.fx.features/'manifest.json',self.fx.indexmeta)
        self.assertTrue(self.fx.valid());self.fx.backend.valid_done.assert_called_once()
        self.fx.e.memo.clear();self.fx.indexmeta['analysis_source_fingerprint']=f.CORE
        self.fx.indexmeta['data_cohort']='pilot';write(self.fx.features/'manifest.json',self.fx.indexmeta)
        with self.assertRaisesRegex(ValueError,'cohort'):self.fx.valid()
    def test_cache_raw_hash_binding_cannot_contradict_done(self):
        self.fx.meta['source']['files']['events.jsonl']='0'*64
        self.fx.meta['fingerprint']=x.object_sha(dict(version=x.VERSION,source=self.fx.meta['source'],code=self.fx.code))
        write(self.fx.cache/'manifest.json',self.fx.meta)
        self.fx.index['fingerprint']=self.fx.meta['fingerprint']
        self.fx.index['reuse_hint']['manifest_sha256']=f.sha(self.fx.cache/'manifest.json')
        self.fx.index['reuse_hint']['cache_stamps']=x._cache_stamps(self.fx.cache,self.fx.meta)
        write(self.fx.features/'manifest.json',self.fx.indexmeta)
        with self.assertRaisesRegex(ValueError,'Cached raw/audit'):self.fx.valid()
    def test_source_guard_change_prevents_any_acceptance(self):
        self.fx.guard.check.side_effect=ValueError('source changed')
        with self.assertRaisesRegex(ValueError,'source changed'):self.fx.valid()
        self.fx.backend.valid_done.assert_not_called()
    def test_evidence_change_during_fast_check_is_rejected(self):
        real=x._fast_cached
        def changed(*args):
            result=real(*args);(self.fx.attempt/'events.jsonl').write_text('changed');return result
        with patch.object(x,'_fast_cached',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'Evidence changed'):self.fx.valid()


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.wrapper_check=patch.object(f,'verify_submission_executable');self.wrapper_check.start();self.addCleanup(self.wrapper_check.stop)
    def fixture(self,root):
        backend=SimpleNamespace(OUT=Path(root),write=write)
        (backend.OUT/'submissions').mkdir()
        submit=f.Submitter.__new__(f.Submitter);submit.backend=backend;submit.guard=SimpleNamespace(check=Mock())
        submit.evidence=SimpleNamespace(pilot_certificate=Mock())
        submit.original=SimpleNamespace(build_plan=original.build_plan,PREFIX=original.PREFIX,
            subprocess=SimpleNamespace(run=Mock(return_value=SimpleNamespace(returncode=0,stdout='123456\n',stderr=''))))
        item=dict(composition_index=10,models=['qwen','phi','granite'],K=3,shards=[120],
            max_concurrent_tasks=1,max_concurrent_gpus=3,command=['sbatch','synthetic-never-executed'])
        plan=dict(arrays=[item],qos_submitted_tasks=99)
        submit.get_plan=Mock(return_value=plan)
        return submit,plan
    def test_frozen_planner_commands_order_and_payload_unchanged(self):
        spec={'main':[dict(id=i,composition_index=i,models=['qwen']*k,K=k,case_ids=['case'+str(i)]) for i,k in enumerate([1,2,3,4])]}
        snapshot=dict(at=123,jobs=[],arrays={})
        expected=original.build_plan(spec,snapshot,'main',24,[],f.FREEZE,[])
        s=f.Submitter.__new__(f.Submitter);s.original=original
        self.assertEqual(s.build_plan(spec,snapshot,'main',24,[],f.FREEZE,[]),expected)
        self.assertEqual([a['K'] for a in expected['arrays']],[4,1,2,3])
        self.assertTrue(all(a['command'][-2:]==[str(original.HERE/'main_worker.sh'),'main'] for a in expected['arrays']))
    def test_exact_command_and_standard_ledger_written(self):
        with tempfile.TemporaryDirectory() as td:
            s,p=self.fixture(td);answer=s.submit('main',24,True)
            self.assertEqual(answer['records'][0]['command'],p['arrays'][0]['command'])
            s.original.subprocess.run.assert_called_once_with(p['arrays'][0]['command'],text=True,capture_output=True)
            ledger=f.read(next((Path(td)/'submissions').glob('*.json')))
            self.assertEqual(ledger,dict(records=answer['records'],cap=24,mode='main'))
    def test_qos_known_full_does_not_submit_or_split_registered_array(self):
        with tempfile.TemporaryDirectory() as td:
            s,p=self.fixture(td);p['qos_submitted_tasks']=100
            result=s.submit('main',24,True);s.original.subprocess.run.assert_not_called()
            self.assertEqual(result['admission_wait'],'observed_QOS100_submit_limit')
            self.assertEqual(list((Path(td)/'submissions').glob('*.json')),[])
    def test_signal_during_sbatch_records_accepted_job_before_restart(self):
        with tempfile.TemporaryDirectory() as td,patch.object(f,'STOP',False):
            s,p=self.fixture(td)
            def accepted(*args,**kw):f.restart();return SimpleNamespace(returncode=0,stdout='123456\n',stderr='')
            s.original.subprocess.run.side_effect=accepted
            with self.assertRaises(f.Restart):s.submit('main',24,True)
            ledger=f.read(next((Path(td)/'submissions').glob('*.json')))
            self.assertEqual(ledger['records'][0]['stdout'],'123456')
    def test_active_count_above_throttle_refused(self):
        with tempfile.TemporaryDirectory() as td:
            s,p=self.fixture(td);s.shards={}
            snapshot=dict(jobs=[dict(own=True,array_id='123',state='RUNNING')]*2,arrays={'123':{'throttle':1}})
            s.capacity=SimpleNamespace(successful_arrays=Mock(return_value={}),scheduler_snapshot=Mock(return_value=snapshot),ACTIVE={'RUNNING'})
            with self.assertRaisesRegex(ValueError,'exceeds throttle'):s.scheduler_snapshot()


class ControllerTests(unittest.TestCase):
    def test_final_status_remains_original_full_validation_callback(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);write(home/'freeze.json',{'synthetic':True});write(home/'pilot_certificate.json',{})
            cases={'pilot':[{'id':'p'}],'main':[{'id':'m'}]}
            write(home/'allocation_plan.json',{'main':[],'pilot':[]})
            for mode in cases:
                write(home/(mode+'_manifest.json'),{'cases':cases[mode]})
                write(home/mode/'episodes'/cases[mode][0]['id']/'DONE.json',{'synthetic':True})
            backend=SimpleNamespace(OUT=home,read=f.read,write=write,sha=lambda p:f.FREEZE,
                verify_model_certificate=Mock(),status=Mock(return_value=dict(complete=1,registered=1)))
            evidence=SimpleNamespace(valid_done=Mock(return_value=True),pilot_certificate=Mock(),counts=Counter())
            guard=SimpleNamespace(check=Mock(),pin={'fingerprint':'synthetic'})
            c=f.controller_class(watch)(evidence=evidence,guard=guard,backend=backend,submitter=SimpleNamespace())
            result=c.step(execute=True)
            self.assertEqual(result['status'],'execution_complete_verified')
            backend.status.assert_called_once_with('main');evidence.pilot_certificate.assert_called_once()
    def test_unchanged_marker_does_not_skip_evidence_stats(self):
        with tempfile.TemporaryDirectory() as td:
            fx=Fixture(td);c=f.controller_class(watch)(evidence=fx.e,guard=fx.guard,
                backend=SimpleNamespace(OUT=fx.out,read=f.read),submitter=SimpleNamespace())
            a,e=c._completed('main',[fx.case],f.FREEZE);self.assertEqual(a,{fx.cid});self.assertEqual(e,[])
            (fx.attempt/'events.jsonl').write_text('changed')
            a,e=c._completed('main',[fx.case],f.FREEZE);self.assertEqual(a,set());self.assertTrue(e)


class InterruptTests(unittest.TestCase):
    def test_submission_executable_must_be_original_wrapper(self):
        with patch.object(f.shutil,'which',return_value='/usr/bin/sbatch'):
            with self.assertRaisesRegex(ValueError,'original authenticated'):f.verify_submission_executable()
        with patch.object(f.shutil,'which',return_value=str(f.SBATCH_WRAPPER)):
            f.verify_submission_executable()
    def test_startup_stop_returns75_before_pin_import_or_scheduler(self):
        with tempfile.TemporaryDirectory() as td:
            stop=Path(td)/'stop';stop.write_text('stop')
            proc=subprocess.run([sys.executable,f.__file__],env={**os.environ,'FAST_ADMISSION_STOP_FILE':str(stop)},capture_output=True,timeout=10)
            self.assertEqual(proc.returncode,75,proc.stderr)
    def test_signal_in_safe_region_interrupts_immediately(self):
        with patch.object(f,'STOP',False),patch.object(f,'CRITICAL',0):
            with self.assertRaises(f.Restart):f.restart()
    def test_wrapper_multiple_signals_waits_for_actual75_then_only_own_requeue(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);child=home/'child.py';ready=home/'ready';calls=home/'calls'
            child.write_text("import signal,time,os\nfrom pathlib import Path\nstop=False\ndef h(*a):\n global stop\n stop=True\nsignal.signal(signal.SIGUSR1,h);signal.signal(signal.SIGTERM,h)\nPath(os.environ['FAST_ADMISSION_READY_FILE']).write_text('ready')\nPath("+repr(str(ready))+").write_text('ready')\nwhile not stop:time.sleep(.01)\ntime.sleep(.3)\nraise SystemExit(75)\n")
            wrapper=(Path(f.__file__).with_name('fast_admission_worker.sh')).read_text()
            wrapper=wrapper.replace('/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/fast_admission.py',sys.executable+' '+str(child))
            (home/'worker.sh').write_text(wrapper);(home/'scontrol').write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> '+str(calls)+'\n');(home/'scontrol').chmod(0o755)
            proc=subprocess.Popen(['bash',str(home/'worker.sh')],env={**os.environ,'PATH':str(home)+':'+os.environ['PATH'],'SLURM_JOB_ID':'999999','FAST_ADMISSION_SELF_REQUEUE':'1'},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                for sig in (signal.SIGUSR1,signal.SIGTERM,signal.SIGUSR1):proc.send_signal(sig);time.sleep(.04)
                out,err=proc.communicate(timeout=5);self.assertEqual(proc.returncode,0,(out,err))
                self.assertEqual(calls.read_text().splitlines(),['requeue 999999'])
            finally:
                if proc.poll() is None:proc.kill();proc.wait()


if __name__=='__main__':unittest.main()
