import importlib.util
import json
from pathlib import Path
import tempfile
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
