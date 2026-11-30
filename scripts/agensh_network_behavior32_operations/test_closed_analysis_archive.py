import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import closed_analysis_archive as a
import final_analysis_publisher as p

class CompletionTests(unittest.TestCase):
    def test_final_scheduler_uses_shared_strict_purge_recognizer(self):
        task='11326340';name='nb32-main-v3-analysis'
        r=dict(zip(a.raw.FIELDS,[task,task,name,'COMPLETED','0:0','2026-11-29T18:47:03','2026-12-01T18:00:00','1','node','123','2026-11-29T18:46:00']))
        text='|'.join(r[k] for k in a.raw.FIELDS)+'\n'
        reply=subprocess.CompletedProcess(['scontrol','--oneliner','show','job',task],1,'',f'Job {task} not found\n')
        with patch.object(a.raw,'run',side_effect=['',text]),patch.object(a.subprocess,'run',return_value=reply),patch.object(a.raw,'is_purged_controller_record',wraps=a.raw.is_purged_controller_record) as helper:
            rows,proof=a.scheduler({task:name})
            helper.assert_called_once_with(reply,task)
        self.assertEqual(rows,[r]);self.assertEqual(proof['controller'],[{'job_id':task,'purged':True}])
        for stderr in ['Job 11326341 not found\n',f'Job {task} not found\nextra\n']:
            bad=subprocess.CompletedProcess(reply.args,1,'',stderr)
            with patch.object(a.raw,'run',side_effect=['',text]),patch.object(a.subprocess,'run',return_value=bad):
                with self.assertRaises(subprocess.CalledProcessError):a.scheduler({task:name})
    def test_no_certificates_no_big_source_or_cache_reads(self):
        with tempfile.TemporaryDirectory() as t,patch.object(a.raw,'OUTBOX',Path(t)/'out'),patch.object(a,'cert_paths',return_value={'core':Path(t)/'absent'}),patch.object(a.raw,'SourceGuard') as guard,patch.object(a,'certify') as cert:
            with self.assertRaises(a.raw.NotReady):a.package(a.sha(a.__file__))
            guard.assert_not_called();cert.assert_not_called()
    def test_core_requires_full_denominator_and_exact_source(self):
        base={'source_fingerprint':a.FPS['core'],'freeze':a.FREEZE,'source_sha256':{'x':'h'},'feature_validation':{'full_verify':True,'stat_reused':0},'completed_episodes':12060,'registered_episodes':12060,'final_content_verification':True,'scientific_analysis_complete':True,'mode':'main','outputs_sha256':{}}
        for key,value in [('completed_episodes',12059),('source_sha256',{'other':'h'}),('feature_validation',{'full_verify':False,'stat_reused':1})]:
            with self.assertRaises(ValueError):a.verify_core(dict(base,**{key:value}),Path('/unused'),Path('/unused'),{'x':'h'})
    def test_bound_output_hash_and_escape(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f=root/'x';f.write_text('hello')
            a.bounded_hashes({'x':a.sha(f)},root,'fixture')
            with self.assertRaises(ValueError):a.bounded_hashes({'x':'0'*64},root,'fixture')
            with self.assertRaises(ValueError):a.bounded_hashes({'../outside':'0'*64},root,'fixture')
    def test_pending_scheduler_does_not_enter_certificate_or_lock(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);cert=root/'certificate';cert.write_text('{}')
            with patch.object(a.raw,'OUTBOX',root/'out'),patch.object(a,'cert_paths',return_value={'core':cert}),patch.object(a.raw,'SourceGuard'),patch.object(a,'ledgers',return_value=({'1':'name'},[],[])),patch.object(a,'scheduler',side_effect=a.raw.NotReady('still running')),patch.object(a,'certify') as verify:
                with self.assertRaisesRegex(a.raw.NotReady,'still running'):a.package(a.sha(a.__file__))
                verify.assert_not_called()
    def test_publisher_signal_defers_to_transport_group_cleanup(self):
        saved=(p.STOP,p.IN_TRANSPORT,p.transport.STOP)
        try:
            p.STOP=False;p.transport.STOP=False;p.IN_TRANSPORT=True
            p.stop(signal.SIGUSR1,None)
            self.assertTrue(p.STOP);self.assertTrue(p.transport.STOP)
            p.IN_TRANSPORT=False
            with self.assertRaises(p.PublisherInterrupted):p.stop(signal.SIGUSR1,None)
        finally:p.STOP,p.IN_TRANSPORT,p.transport.STOP=saved
    def test_outer_interrupt_at_initialization_is75(self):
        with patch.object(a,'_main',side_effect=a.Interrupted('init')):self.assertEqual(a.main(),75)
        with patch.object(p,'_main',side_effect=p.PublisherInterrupted('init')):self.assertEqual(p.main(),75)
    def test_actual_streaming_interrupt_preserves_sources_and_cleans_child(self):
        # Real zstd + tar with a deliberately slow source, no scheduler or experiment.
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'results/agensh/network_behavior32/fixture';src.mkdir(parents=True)
            f=src/'bytes';f.write_bytes(os.urandom(2**20));original=a.sha(f)
            script=r'''
import importlib.util, pathlib,signal,sys,time
engine_path,base=sys.argv[1:]
s=importlib.util.spec_from_file_location('interrupt_engine',engine_path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
m.ROOT=pathlib.Path(base);m.DEST=m.ROOT/'stage';m.DEST.mkdir();old=m.tarfile.TarFile.addfile
class Cut(BaseException):pass
def stop(*args):raise Cut()
signal.signal(signal.SIGALRM,stop)
def slow(self,member,fileobj=None):
 print('streaming',flush=True);signal.setitimer(signal.ITIMER_REAL,.03);time.sleep(.15);return old(self,member,fileobj)
m.tarfile.TarFile.addfile=slow
try:m.create('test-final', ['results/agensh/network_behavior32/fixture'])
except Cut:
 (m.DEST/'interrupted.json').write_text('{"raw_preserved":true}');sys.exit(75)
'''
            result=subprocess.run([sys.executable,'-c',script,str(a.raw.ENGINE),str(root)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,75,result.stderr);self.assertIn('streaming',result.stdout)
            self.assertEqual(a.sha(f),original);self.assertTrue((root/'stage/interrupted.json').exists());self.assertFalse(list((root/'stage').glob('*.SEALED.json')))

class ScopeTests(unittest.TestCase):
    def coverage(self):
        base=str(a.raw.REL)
        return {'roots':[str(x.relative_to(a.ROOT)) for x in a.HOMES.values()]+[base+'/source',base+'/source_external',base+'/operations/closed-analysis-archive-proofs/'+a.LABEL,base+'/operations/environment-11326341.log']}
    def test_all_three_whole_trees_and_interrupted_caches_allowed(self):
        c=self.coverage()
        for kind,home in a.HOMES.items():
            p.allowed_member(str(home.relative_to(a.ROOT))+'/attempt-failed/cache/rows.csv.gz',c)
        p.allowed_member(str(a.HOMES['core'].relative_to(a.ROOT))+'/pilot/features/cases/old/manifest.json',c)
        p.allowed_member(str(a.raw.REL)+'/operations/environment-11326341.log',c)
    def test_foreign_case_runtime_tree_and_secret_refused(self):
        c=self.coverage();base=str(a.raw.REL)
        for name in [base+'/main/episodes/x/outcome.json',base+'/analysis/foreign/fig.pdf',base+'/operations/controller.log',str(a.HOMES['core'].relative_to(a.ROOT))+'/weights/model.safetensors',base+'/source/id_rsa']:
            with self.assertRaises(ValueError):p.allowed_member(name,c)
    def test_mandatory_environment_lock_allowed_credentials_refused(self):
        c=self.coverage();base=str(a.HOMES['environment'].relative_to(a.ROOT))
        p.allowed_member(base+'/.environment.lock',c)
        p.allowed_member(str(a.HOMES['post_obstruction'].relative_to(a.ROOT))+'/.post-obstruction.lock',c)
        # The core coordination lock is outside the closed fingerprint tree.
        with self.assertRaises(ValueError):p.allowed_member(str(a.raw.REL)+'/analysis/.analysis.lock',c)
        for name in ('.env','.env.secret','.envrc','nested/.environment.lock'):
            with self.assertRaises(ValueError):p.allowed_member(base+'/'+name,c)
    def test_proof_needs_exact_label_and_attempt_file(self):
        c=self.coverage();base=str(a.raw.REL)+'/operations/closed-analysis-archive-proofs/'
        p.allowed_member(base+a.LABEL+'/attempt/source.json',c)
        with self.assertRaises(ValueError):p.allowed_member(base+'foreign/attempt/source.json',c)
    def test_full_closed_root_inventory_rejects_missing_cache(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);out=root/a.raw.REL
            homes={k:out/f'{k}/version' for k in a.FPS}
            pins={k:out/'operations'/f'{k}-pin.json' for k in ('environment','post_obstruction')}
            ledgers=[out/'analysis/submissions'/f'{k}.json' for k in a.FPS]
            logs=[out/'operations'/f'{k}.log' for k in a.FPS]
            static=[out/n for n in ('freeze.json','main_manifest.json','pilot_manifest.json','allocation_plan.json','pilot_certificate.json','source','source_external')]
            proof=out/'operations/closed-analysis-archive-proofs'/a.LABEL/'attempt'
            roots=[*homes.values(),*ledgers,*logs,*pins.values(),*static,proof]
            directories=set(homes.values())|{out/'source',out/'source_external',proof}
            for path in roots:
                if path in directories:
                    path.mkdir(parents=True,exist_ok=True);(path/'kept.json').write_text('{}')
                else:path.parent.mkdir(parents=True,exist_ok=True);path.write_text('{}')
            cache=homes['core']/'old-attempt/features/rows.csv.gz';cache.parent.mkdir(parents=True);cache.write_bytes(b'closed failed attempt')
            cov={'roots':[x.relative_to(root).as_posix() for x in roots]}
            members=[dict(path=x.relative_to(root).as_posix(),bytes=x.stat().st_size) for x in out.rglob('*') if x.is_file()]
            with patch.object(a,'ROOT',root),patch.object(a,'OUT',out),patch.object(a,'HOMES',homes),patch.object(a,'PINS',pins),patch.object(a.raw,'ROOT',root),patch.object(a.raw,'OUT',out):
                p.whole_tree_members(cov,members,ledgers,logs)
                with self.assertRaisesRegex(ValueError,'omits or adds'):p.whole_tree_members(cov,[x for x in members if x['path']!=cache.relative_to(root).as_posix()],ledgers,logs)
                smaller=dict(cov,roots=[x for x in cov['roots'] if x!=homes['core'].relative_to(root).as_posix()])
                with self.assertRaisesRegex(ValueError,'whole trees'):p.whole_tree_members(smaller,members,ledgers,logs)
    def test_archived_cache_sha_must_match_certificate_not_only_live_file(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t);file=out/'analysis/cache.csv.gz';file.parent.mkdir();file.write_bytes(b'evidence')
            name=(a.raw.REL/'analysis/cache.csv.gz').as_posix();bindings={str(file):a.sha(file)}
            with patch.object(a,'OUT',out):
                p.bound_archive_outputs({name:{'sha256':a.sha(file)}},bindings)
                with self.assertRaises(ValueError):p.bound_archive_outputs({name:{'sha256':'0'*64}},bindings)
                with self.assertRaises(ValueError):p.bound_archive_outputs({},bindings)
    def test_publisher_clone_and_full_dependency_pin(self):
        cfg=p.transport.Settings(work=p.transport.GROUP/'network_behavior32_final_analysis_publisher');cfg.check()
        self.assertNotEqual(cfg.work,p.transport.Settings().work)
        self.assertIn('closed_shard_archive.py',p.SOURCE_NAMES);self.assertIn('isolated_publisher.py',p.SOURCE_NAMES)
        self.assertEqual(len(p.source_hash()),64)

if __name__=='__main__':unittest.main()
