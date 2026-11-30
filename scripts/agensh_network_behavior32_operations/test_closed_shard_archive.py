import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

P=Path(__file__).with_name('closed_shard_archive.py')
spec=importlib.util.spec_from_file_location('archive_watch_test',P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def row(task='11325718_48',numeric='11325739',state='COMPLETED',end='2026-11-29T20:00:00',submit='2026-11-29T18:00:00'):
    return dict(zip(m.FIELDS,[numeric,task,'nb32-main-v3-main-c4',state,'0:0','2026-11-29T19:00:00',end,'3600','node','123',submit]))

class ClosureTests(unittest.TestCase):
    def test_numeric_task_distinct_and_live_sibling(self):
        r=row();self.assertEqual(m.assert_closed({'11325718_48':r['JobName']},'11325718_49|RUNNING\n',[r]),[r])
    def test_exact_task_pending_rejected(self):
        r=row()
        with self.assertRaises(m.NotReady):m.assert_closed({r['JobID']:r['JobName']},r['JobID']+'|PENDING',[r])
    def test_requeue_requires_closed_final_allocation(self):
        r=row(state='REQUEUED')
        with self.assertRaises(m.NotReady):m.assert_closed({r['JobID']:r['JobName']},'',[r])
        newer=row(state='CANCELLED',submit='2026-11-29T20:01:00');newer['DBIndex']='124'
        self.assertEqual(len(m.assert_closed({r['JobID']:r['JobName']},'',[r,newer])),2)
    def test_name_or_missing_history_refused(self):
        with self.assertRaises(ValueError):m.assert_closed({'11325718_48':'foreign'},'',[row()])
        with self.assertRaises(m.NotReady):m.assert_closed({'11325718_49':'x'},'',[row()])
    def test_parse_real_field_count(self):
        r=row();self.assertEqual(m.parse_accounting('|'.join(r[k] for k in m.FIELDS)+'\n'),[r])
        with self.assertRaises(ValueError):m.parse_accounting('wrong|fields')
    def test_actual_old_main_task_fixture(self):
        # Metadata of the independently checked old v2 task; no outcome read.
        root=m.ROOT/'results/agensh/network_behavior32/main-v2/main/logs'
        files=list(root.glob('11325739-*/execution.json'))
        if not files:self.skipTest('Closed old-v2 fixture unavailable')
        d=m.read(files[0]);self.assertEqual(d['mode'],'main');self.assertEqual(d['shard'],48)
        self.assertTrue(set(d['cases']))
        r=row();self.assertEqual(m.assert_closed({r['JobID']:r['JobName']},'11325718_49|RUNNING',[r])[0]['JobIDRaw'],files[0].parent.name.split('-')[0])

class PurgedControllerTests(unittest.TestCase):
    task='11328056_7'
    def result(self,stderr,stdout='',returncode=1):
        return m.subprocess.CompletedProcess(['scontrol','--oneliner','show','job',self.task],returncode,stdout,stderr)
    def accounting(self):
        r=row(task=self.task,numeric='11329691');r['JobName']='nb32-main-v3-main-c0'
        return r,'|'.join(r[k] for k in m.FIELDS)+'\n'
    def test_known_purged_forms_only(self):
        for message in [f'Job {self.task} not found','Invalid job id specified','slurm_load_jobs error: Invalid job id specified']:
            for ending in ['', '\n']:
                self.assertTrue(m.is_purged_controller_record(self.result(message+ending),self.task))
    def test_ambiguous_wrong_id_stdout_and_other_failures_refused(self):
        actual=f'Job {self.task} not found\n'
        replies=[self.result('Job 11328056_8 not found\n'),self.result('Job 11328056 not found\n'),
                 self.result(actual+'Slurm controller unavailable\n'),self.result('warning\n'+actual),
                 self.result(actual+'\n'),self.result('prefix '+actual),self.result('Invalid job id specified: disconnected\n'),
                 self.result(actual,stdout='JobId=11329691 JobState=RUNNING\n'),
                 self.result(actual,returncode=0),self.result(actual,returncode=2),self.result('Connection refused\n')]
        r,text=self.accounting()
        for reply in replies:
            with self.subTest(stdout=reply.stdout,stderr=reply.stderr,returncode=reply.returncode):
                self.assertFalse(m.is_purged_controller_record(reply,self.task))
                with patch.object(m,'run',side_effect=['',text]),patch.object(m.subprocess,'run',return_value=reply):
                    with self.assertRaises(m.subprocess.CalledProcessError if reply.returncode else ValueError):m.scheduler({self.task:r['JobName']})
    def test_actual_array_reply_accepts_only_after_closed_accounting(self):
        r,text=self.accounting();reply=self.result(f'Job {self.task} not found\n')
        with patch.object(m,'run',side_effect=['',text]),patch.object(m.subprocess,'run',return_value=reply):
            rows,proof=m.scheduler({self.task:r['JobName']})
        self.assertEqual(rows,[r]);self.assertEqual(proof['controller'],[{'task_id':self.task,'controller_record_purged':True}])
        for queue,accounting in [(self.task+'|RUNNING\n',text),('', '')]:
            with patch.object(m,'run',side_effect=[queue,accounting]),patch.object(m.subprocess,'run',return_value=reply) as query:
                with self.assertRaises(m.NotReady):m.scheduler({self.task:r['JobName']})
                query.assert_not_called()

class InterruptionTests(unittest.TestCase):
    def test_outer_initialization_and_polling_interrupt_return75(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            for point in ('initialization','verification','polling'):
                old=m.STOP;m.STOP=False
                try:
                    def interrupt(*args,**kwargs):m.on_signal(signal.SIGUSR1,None)
                    with patch.object(m,'OUTBOX',p/'out'),patch.object(m,'STAGING',p/'stage'),patch.object(m,'SourceGuard') as guard,patch.object(m,'package',side_effect=m.NotReady('not ready')),patch.object(m.time,'sleep') as sleep,patch.object(m.signal,'signal'),patch.object(m.sys,'argv',['watcher','--expected-source-sha256','x','--mode','pilot','--shard','0','--watch']):
                        if point=='initialization':guard.side_effect=interrupt
                        elif point=='verification':guard.return_value.verify.side_effect=interrupt
                        else:sleep.side_effect=interrupt
                        self.assertEqual(m.main(),75)
                finally:m.STOP=old

    def test_real_usr1_unwinds_streaming_reaps_zstd_and_preserves_raw(self):
        # Actual engine and actual zstd; only scheduler/registration use a tiny
        # synthetic fixture. Slow each tar read after data starts flowing so
        # the parent can signal during compression, not before it begins.
        script=r'''
import hashlib,importlib.util,json,os,sys,time
from pathlib import Path
from types import SimpleNamespace
root=Path(sys.argv[1]);path=Path(sys.argv[2])
spec=importlib.util.spec_from_file_location('signal_raw_fixture',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
original_module=m.module;engine=original_module(m.ENGINE,'real_engine_fixture')
m.ROOT=root;m.OUT=root/m.REL;m.OUTBOX=root/'outbox';m.STAGING=root/'staging'
source=m.OUT/'pilot/episodes/fixture/raw.bin';source.parent.mkdir(parents=True);source.write_bytes(os.urandom(4*1024*1024));(source.parent/'DONE.json').write_text('{}')
(root/'source-before.sha256').write_text(m.sha(source))
lock=m.OUT/'pilot/shards/0/lock';lock.parent.mkdir(parents=True);lock.touch()
for n in ('main_manifest.json','pilot_manifest.json','allocation_plan.json'):(m.OUT/n).write_text('{}')
guard=SimpleNamespace(verify=lambda:None,pilot=lambda:None,hashes={})
m.SourceGuard=lambda expected:guard;m.registered=lambda mode,shard:({'id':0},[{'id':'fixture'}])
m.submissions=lambda *args:({'1_0':'fixture'},[]);m.scheduler=lambda *args:([],{})
m.collect=lambda *args:([str(source.relative_to(root))],{})
m.safe_members=lambda *args:None;m.module=lambda *args:engine
real_popen=engine.subprocess.Popen
def record_popen(*args,**kwargs):
    child=real_popen(*args,**kwargs)
    if args[0][0]=='zstd' and '-8' in args[0]:(root/'compressor.pid').write_text(str(child.pid))
    return child
engine.subprocess.Popen=record_popen
real_copy=engine.tarfile.copyfileobj
def slow_copy(src,dst,length=None,*args,**kwargs):
    if length is None:return real_copy(src,dst,length,*args,**kwargs)
    class Slow:
        def __init__(self):self.read_bytes=0
        def read(self,n=-1):
            b=src.read(n);self.read_bytes+=len(b)
            if self.read_bytes>=1024*1024 and not (root/'streaming.ready').exists():(root/'streaming.ready').write_text(str(self.read_bytes))
            time.sleep(.005);return b
    return real_copy(Slow(),dst,length,*args,**kwargs)
engine.tarfile.copyfileobj=slow_copy
package=m.package;m.package=lambda mode,shard,guard:package(mode,shard,guard,m.OUTBOX,m.STAGING)
sys.argv=['watcher','--expected-source-sha256','fixture','--mode','pilot','--shard','0','--watch']
raise SystemExit(m.main())
'''
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);process=subprocess.Popen([sys.executable,'-c',script,t,str(P)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+15
                while not (p/'streaming.ready').exists() and process.poll() is None and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue((p/'streaming.ready').exists(),'Compressor never reached controlled streaming stage')
                pid=int((p/'compressor.pid').read_text());self.assertTrue(Path('/proc',str(pid)).exists())
                started=time.monotonic();process.send_signal(signal.SIGUSR1);stdout,stderr=process.communicate(timeout=5);elapsed=time.monotonic()-started
                self.assertEqual(process.returncode,75,(stdout,stderr));self.assertLess(elapsed,5)
                self.assertFalse(Path('/proc',str(pid)).exists(),'Compressor survived watcher shutdown')
                self.assertFalse(list(p.rglob('*.SEALED.json')))
                failed=list((p/'staging').rglob('FAILED.json'));self.assertEqual(len(failed),1)
                self.assertEqual(json.loads(failed[0].read_text())['error_type'],'ArchiveInterrupted')
                raw=p/m.REL/'pilot/episodes/fixture/raw.bin';self.assertEqual(m.sha(raw),(p/'source-before.sha256').read_text())
                print(json.dumps(dict(real_signal_fixture=True,exit_status=75,signal_to_exit_seconds=elapsed,compressor_pid=pid,compressor_reaped=True,source_bytes=raw.stat().st_size,source_unchanged=True,sealed_files=0,failed_stage_preserved=True)),flush=True)
            finally:
                if process.poll() is None:process.kill();process.communicate()

    def test_wrapper_forwards_signal_received_before_pid_assignment(self):
        worker=P.with_name('archive_worker.sh').read_text()
        # The test-only command replaces Python, never a scheduler command.
        # A signal is delivered synchronously after launch but before $! is
        # assigned. The child waits until the forwarded signal arrives.
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);child=p/'child.py';child.write_text('import signal,time,sys\nsignal.signal(signal.SIGUSR1,lambda *a:sys.exit(75))\nopen(sys.argv[1],"w").close()\nwhile True:time.sleep(.1)\n')
            original='/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/closed_shard_archive.py "$@" &'
            self.assertIn(original,worker)
            replacement=f'{sys.executable} {child} {p/"ready"} &\nwhile [[ ! -f {p/"ready"} ]]; do sleep .01; done\nkill -USR1 "$$"'
            script=p/'worker.sh';script.write_text(worker.replace(original,replacement))
            result=subprocess.run(['bash',str(script)],capture_output=True,text=True,timeout=5,env={**os.environ,'ARCHIVE_SELF_REQUEUE':'0'})
            self.assertEqual(result.returncode,75,result.stderr)

class FullRegistrationTests(unittest.TestCase):
    def test_all_185_actual_shards_equal_frozen_launch_derivation(self):
        import sys
        sys.path.insert(0,str(m.RUNNER.parent))
        runner=m.module(m.RUNNER,'closed_archive_test_frozen_runner')
        for mode,count,case_count in [('pilot',5,80),('main',180,12060)]:
            seen=[]
            for sid in range(count):
                item,cases=m.registered(mode,sid)
                self.assertEqual([c['id'] for c in cases],item['case_ids'])
                for case in cases:
                    exact=runner.derive_execution_case(case,m.EXPECTED)
                    own={**case,'runnable':True,'runtime_status':'frozen','execution_source_freeze':m.EXPECTED}
                    self.assertEqual(own,exact)
                    self.assertEqual(set(exact)-set(case),{'runnable','runtime_status','execution_source_freeze'})
                    if mode=='main':self.assertNotIn('shard',case)
                    else:self.assertEqual(case['shard'],sid)
                    seen.append(case['id'])
            self.assertEqual(len(seen),len(set(seen)));self.assertEqual(len(seen),case_count)
        self.assertEqual(m.registration.cache_info().currsize,2)

class EvidenceTests(unittest.TestCase):
    def test_incomplete_and_case_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);a=p/'attempt-123-x';a.mkdir();case={'id':'c'}
            launch={'caseSpec':dict(case,runnable=True,runtime_status='frozen',execution_source_freeze=m.EXPECTED),'freeze':m.EXPECTED}
            for n in m.EVIDENCE:
                value=launch if n=='launch.json' else {'passed':True} if n=='audit.json' else {}
                (a/n).write_text(json.dumps(value))
            marker={'id':'c','freeze':m.EXPECTED,'attempt':a.name,'files':{n:m.sha(a/n) for n in m.EVIDENCE}}
            (p/'DONE.json').write_text(json.dumps(marker));self.assertEqual(m.validate_done(p,case),marker)
            (a/'events.jsonl').write_text('changed')
            with self.assertRaises(ValueError):m.validate_done(p,case)
    def test_nested_symlink_refused_serving_models_allowed(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);out=root/'study';logs=out/'pilot/logs/123-a/models';logs.mkdir(parents=True);(logs/'qwen.log').write_text('log')
            with patch.object(m,'ROOT',root),patch.object(m,'OUT',out):
                m.safe_members(['study/pilot'])
                (logs/'escape').symlink_to('/etc/passwd')
                with self.assertRaises(ValueError):m.safe_members(['study/pilot'])
    def test_weights_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);out=root/'study';out.mkdir();(out/'model.safetensors').write_text('x')
            with patch.object(m,'ROOT',root),patch.object(m,'OUT',out):
                with self.assertRaises(ValueError):m.safe_members(['study'])
    def test_stat_guard_detects_restored_mtime(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'x';p.write_text('a');g=object.__new__(m.SourceGuard);g.stats={str(p):m.stat(p)}
            p.write_text('changed bytes')
            with self.assertRaises(ValueError):g.verify()
    def test_sealed_payload_tamper_and_extra_file(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'large-test';p.mkdir();payload=p/'large-test.tar.zst';payload.write_bytes(b'abc')
            s={'label':p.name,'freeze':m.EXPECTED,'snapshot_only':True,'archive_verified':True,'closure_verified':True,'source_unchanged':True,'study_complete':False,'files':[dict(file=payload.name,bytes=3,sha256=m.sha(payload))]}
            (p/'large-test.SEALED.json').write_text(json.dumps(s));self.assertEqual(m.validate_sealed(p),s)
            payload.write_bytes(b'bad')
            with self.assertRaises(ValueError):m.validate_sealed(p)


class ScopeTests(unittest.TestCase):
    def test_collect_retains_all_attempts_remaining_session_and_recovery(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);out=root/'study';ids=['c1','c2'];cases=[{'id':x} for x in ids]
            tag='11325739-abc';mode='main';sid=48
            for case in cases:
                home=out/mode/'episodes'/case['id'];a=home/('attempt-'+tag);a.mkdir(parents=True)
                launch={'caseSpec':dict(case,runnable=True,runtime_status='frozen',execution_source_freeze=m.EXPECTED),'freeze':m.EXPECTED,'numeric_job_id':'11325739','job':'11325718_48'}
                for n in m.EVIDENCE:(a/n).write_text(json.dumps(launch if n=='launch.json' else {'passed':True} if n=='audit.json' else {}))
                marker={'id':case['id'],'freeze':m.EXPECTED,'attempt':a.name,'files':{n:m.sha(a/n) for n in m.EVIDENCE}}
                (home/'DONE.json').write_text(json.dumps(marker))
            partial=out/mode/'episodes/c1/attempt-11325739-partial';partial.mkdir();(partial/'events.jsonl').write_text('incomplete')
            for session,remaining in [(tag,['c2']),('11325739-partial',['c1'])]:
                d=out/mode/'logs'/session;d.mkdir(parents=True)
                (d/'execution.json').write_text(json.dumps(dict(mode=mode,shard=sid,freeze=m.EXPECTED,cases=remaining)))
            foreign=out/mode/'logs/999-live';foreign.mkdir();(foreign/'execution.json').write_text('{incomplete')
            shard=out/mode/'shards'/str(sid);shard.mkdir(parents=True);(shard/'recovery-11325739-no-session.json').write_text('{}')
            slurm=out/'slurm';slurm.mkdir();(slurm/'11325718_48.log').write_text('all allocations')
            with patch.object(m,'ROOT',root),patch.object(m,'OUT',out):
                roots,c=m.collect(mode,{'id':sid},cases,{'11325718_48':'nb32-main-v3-main-c4'},[row()],[])
            self.assertEqual(len(c['all_attempts']),3);self.assertEqual(c['numeric_job_ids'],['11325739'])
            self.assertEqual(c['sessions'],['11325739-abc','11325739-partial'])
            self.assertIn('study/main/shards/48',roots);self.assertIn('study/slurm/11325718_48.log',roots)
    def test_transient_query_defers_but_integrity_error_is_fatal(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            for error,expected in [(m.subprocess.CalledProcessError(1,['squeue']),3),(m.subprocess.TimeoutExpired(['sacct'],90),3),(ValueError('integrity changed'),None)]:
                with patch.object(m,'OUTBOX',p/'out'),patch.object(m,'STAGING',p/'stage'),patch.object(m,'SourceGuard'),patch.object(m,'package',side_effect=error),patch.object(m.signal,'signal'),patch.object(m.sys,'argv',['watcher','--expected-source-sha256','x','--mode','pilot','--shard','0']):
                    if expected is None:
                        with self.assertRaisesRegex(ValueError,'integrity changed'):m.main()
                    else:self.assertEqual(m.main(),expected)
    def test_signal_during_package_returns_requeue_status(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);oldstop=m.STOP
            def stopped(*args,**kwargs):
                (p/'interrupted-proof.json').write_text('{"raw_preserved":true}')
                m.STOP=True
                raise ValueError('Stop requested before sealing')
            try:
                m.STOP=False
                with patch.object(m,'OUTBOX',p/'out'),patch.object(m,'STAGING',p/'stage'),patch.object(m,'SourceGuard'),patch.object(m,'package',side_effect=stopped),patch.object(m.signal,'signal'),patch.object(m.sys,'argv',['watcher','--expected-source-sha256','x','--mode','pilot','--shard','0','--watch']):
                    self.assertEqual(m.main(),75)
                self.assertTrue((p/'interrupted-proof.json').exists())
            finally:m.STOP=oldstop
    def test_pending_precheck_before_shard_lock(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'study';p=out/'pilot/episodes/c/DONE.json';p.parent.mkdir(parents=True);p.write_text('{}')
            guard=unittest.mock.Mock()
            with patch.object(m,'OUT',out),patch.object(m,'registered',return_value=({'id':0},[{'id':'c'}])),patch.object(m,'submissions',return_value=({'1_0':'job'},[])),patch.object(m,'scheduler',side_effect=m.NotReady('pending before lock')):
                with self.assertRaisesRegex(m.NotReady,'pending before lock'):m.package('pilot',0,guard,Path(t)/'out',Path(t)/'stage')

if __name__=='__main__':unittest.main()
