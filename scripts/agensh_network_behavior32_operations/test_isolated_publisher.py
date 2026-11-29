import copy
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import isolated_publisher as m


def run(*cmd,cwd=None):
    p=subprocess.run(list(map(str,cmd)),cwd=cwd,capture_output=True,text=True)
    if p.returncode:raise AssertionError(p.stderr)
    return p.stdout.strip()


def fixture(base):
    root=base/'original';root.mkdir();(root/'DO_NOT_TOUCH').write_text('original workspace')
    runtime=root/'results/agensh/network_behavior32/main-v3';runtime.mkdir(parents=True)
    plan={'main':[{'id':0,'case_ids':['c0']}],'pilot':[{'id':0,'case_ids':['p0']}]}
    for n,value in [('allocation_plan',plan),('main_manifest',{'cases':['c0']}),('pilot_manifest',{'cases':['p0']})]:
        (runtime/(n+'.json')).write_text(json.dumps(value))
    (runtime/'freeze.json').write_text(json.dumps({'files':{'results/agensh/network_behavior32/main-v3/allocation_plan.json':m.sha(runtime/'allocation_plan.json')}}))
    frozen=m.sha(runtime/'freeze.json');label='large-main-v3-shard-000-'+frozen[:12]
    cfg=m.Settings(root=root,runtime=runtime,outbox=base/'outbox',work=base/'publisher',lfs=base/'lfs',remote=str(base/'remote.git'),strict=False)
    directory=cfg.outbox/label;directory.mkdir(parents=True)
    member='results/agensh/network_behavior32/main-v3/main/episodes/c0/attempt-000/events.jsonl';data=b'{"event":"test"}\n'
    rows=[{'path':member,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'mode':0o644}]
    tarbytes=io.BytesIO()
    with tarfile.open(fileobj=tarbytes,mode='w') as tar:
        info=tarfile.TarInfo(member);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    compressed=subprocess.run(['zstd','-q','-c'],input=tarbytes.getvalue(),capture_output=True,check=True).stdout
    payload=directory/(label+'.tar.zst');payload.write_bytes(compressed)
    members=directory/(label+'.members.json.gz');members.write_bytes(gzip.compress(m.canonical(rows)))
    roots=['results/agensh/network_behavior32/main-v3/main/episodes/c0']
    inventory=dict(label=label,snapshot_only=True,study_complete=False,independently_rehashed_all_members=True,member_count=1,uncompressed_member_bytes=len(data),roots=roots,archive_bytes=len(compressed),archive_sha256=m.sha(payload),parts=[{'file':payload.name,'bytes':len(compressed),'sha256':m.sha(payload)}],member_manifest={'file':members.name,'sha256':m.sha(members)})
    done={'c0':'a'*64}
    coverage=dict(label=label,mode='main',shard=0,freeze=frozen,case_ids=['c0'],accepted_done_sha256=done,closure_verified=True,source_members_after_equal=True,roots=roots,sessions=[],task_ids=[])
    source=dict(runtime_freeze=frozen,registry_sha256={n:m.sha(runtime/(n+'.json')) for n in ('main_manifest','pilot_manifest','allocation_plan')})
    for suffix,value in [('inventory.json',inventory),('coverage.json',coverage),('source.json',source)]:
        (directory/(label+'.'+suffix)).write_bytes(m.canonical(value))
    seal=dict(schema_version=1,label=label,mode='main',shard=0,freeze=frozen,snapshot_only=True,study_complete=False,archive_verified=True,closure_verified=True,source_unchanged=True,case_ids=['c0'],accepted_done_digest=hashlib.sha256(m.canonical(done)).hexdigest(),files=[{'file':p.name,'bytes':p.stat().st_size,'sha256':m.sha(p)} for p in sorted(directory.iterdir())])
    (directory/(label+'.SEALED.json')).write_bytes(m.canonical(seal))
    return cfg,directory,frozen


def init_remote(cfg,base):
    run('git','init','--bare','--initial-branch=main',cfg.remote)
    seed=base/'seed';run('git','init','--initial-branch=main',seed)
    (seed/'.gitattributes').write_text(m.PREFIX+'large-*.tar.zst* filter=lfs diff=lfs merge=lfs -text\n')
    (seed/'README.md').write_text('existing upstream work\n')
    run('git','add','.',cwd=seed);run('git','commit','-m','seed',cwd=seed);run('git','remote','add','origin',cfg.remote,cwd=seed);run('git','push','origin','main',cwd=seed)
    return seed


class LocalPublisher(m.Publisher):
    def __init__(self,cfg):super().__init__(cfg);self.downloads=[];self.bad_download=False
    def download(self,commit,path,row):
        if self.bad_download:raise ValueError('Mock actual remote download mismatch')
        blob=subprocess.run(['git','--git-dir='+self.cfg.remote,'show',commit+':'+path],capture_output=True,check=True).stdout
        if row['payload']:
            assert self.pointer(blob,row)
            # The standalone-file adapter inherits per-command lfs.storage; this
            # is a deliberately mocked media endpoint backed by that cache.
            # Bare-Git commits/races and staged pointers are real; no claim of
            # actual HTTP/LFS remote round-trip is made by these local tests.
            matches=list(self.cfg.lfs.rglob(row['sha256']))
            assert len(matches)==1, matches
            data=matches[0].read_bytes()
        else:data=blob
        assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
        self.downloads.append(path)
        return dict(path=path,url='local-test-only:'+commit+'/'+path,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),verified=True)


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name)
        self.env=patch.dict(os.environ,dict(GIT_AUTHOR_NAME='Publisher Test',GIT_AUTHOR_EMAIL='test@example.invalid',GIT_COMMITTER_NAME='Publisher Test',GIT_COMMITTER_EMAIL='test@example.invalid'))
        self.env.start();self.cfg,self.directory,self.frozen=fixture(self.base)
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def setup_pub(self):
        seed=init_remote(self.cfg,self.base);pub=LocalPublisher(self.cfg);pub.ensure_clone();bundle=m.validate_bundle(self.directory,self.cfg,self.frozen);return pub,bundle,seed
    def test_sealed_archive_full_verification_and_scope(self):
        b=m.validate_bundle(self.directory,self.cfg,self.frozen);self.assertEqual(len(b['files']),6)
        seal=b['seal'];coverage=m.load(self.directory/(b['label']+'.coverage.json'))
        for bad in ['../../secret','results/agensh/network_behavior32/main-v3/main/episodes/other/attempt/events.jsonl','results/agensh/network_behavior32/main-v3/source/model.safetensors','results/agensh/network_behavior32/main-v3/source/.ssh/id_ed25519']:
            with self.assertRaises(ValueError):m.source_member_allowed(bad,seal,coverage)
    def test_mutated_payload_extra_file_and_symlink_reject(self):
        payload=next(self.directory.glob('*.tar.zst'));payload.write_bytes(payload.read_bytes()+b'x')
        with self.assertRaises(ValueError):m.validate_bundle(self.directory,self.cfg,self.frozen)
    def test_root_workspace_isolation_rejected(self):
        self.cfg.work=self.cfg.root/'publisher'
        with self.assertRaises(ValueError):self.cfg.check()
    def test_local_git_lfs_pointers_mocked_media_two_commits_and_idempotency(self):
        pub,bundle,seed=self.setup_pub();before=(self.cfg.root/'DO_NOT_TOUCH').read_bytes()
        done=pub.publish(bundle);self.assertTrue(done['remote_verified']);self.assertGreaterEqual(len(pub.downloads),7)
        tip=run('git','--git-dir='+self.cfg.remote,'rev-parse','main');done2=pub.publish(bundle)
        self.assertEqual(done,done2);self.assertEqual(run('git','--git-dir='+self.cfg.remote,'rev-parse','main'),tip)
        self.assertEqual((self.cfg.root/'DO_NOT_TOUCH').read_bytes(),before)
        self.assertEqual(run('git','--git-dir='+self.cfg.remote,'show','main:README.md'),'existing upstream work')
    def test_concurrent_fastforward_preserves_other_commit(self):
        pub,bundle,seed=self.setup_pub();injected=[]
        def race(attempt,base,commit):
            if not injected:
                (seed/'OTHER.md').write_text('new work by someone else\n');run('git','add','OTHER.md',cwd=seed);run('git','commit','-m','other work',cwd=seed);run('git','push','origin','main',cwd=seed);injected.append(True)
        result=pub.additions(bundle['files'],'archive',race_hook=race)
        self.assertTrue(injected);self.assertEqual(run('git','--git-dir='+self.cfg.remote,'show','main:OTHER.md'),'new work by someone else')
        self.assertEqual(run('git','--git-dir='+self.cfg.remote,'rev-parse','main'),result)
    def test_different_existing_remote_bytes_never_overwritten(self):
        pub,bundle,seed=self.setup_pub();path=next(p for p,v in bundle['files'].items() if not v['payload'])
        dest=seed/path;dest.parent.mkdir(parents=True);dest.write_text('conflicting existing bytes')
        run('git','add',path,cwd=seed);run('git','commit','-m','conflict',cwd=seed);run('git','push','origin','main',cwd=seed)
        before=run('git','--git-dir='+self.cfg.remote,'rev-parse','main')
        with self.assertRaises(ValueError):pub.publish(bundle)
        self.assertEqual(run('git','--git-dir='+self.cfg.remote,'rev-parse','main'),before)
    def test_failed_remote_download_never_publishes_proof_or_done(self):
        pub,bundle,seed=self.setup_pub();pub.bad_download=True
        with self.assertRaises(ValueError):pub.publish(bundle)
        self.assertFalse((self.cfg.work/'state'/bundle['label']/'PUBLISHED.json').exists())
        self.assertIsNone(pub.blob(pub.fetch(),m.PREFIX+bundle['label']+'.remote-verification.json'))
        pub.bad_download=False;done=pub.publish(bundle);self.assertTrue(done['remote_verified'])
    def test_restart_after_proof_push_recovers_by_actual_remote_verification(self):
        pub,bundle,seed=self.setup_pub();done=pub.publish(bundle)
        state=self.cfg.work/'state'/bundle['label'];(state/'PUBLISHED.json').unlink();(state/(bundle['label']+'.remote-verification.json')).unlink()
        fresh=LocalPublisher(self.cfg);fresh.ensure_clone();again=fresh.publish(bundle)
        self.assertEqual(done['data_commit'],again['data_commit']);self.assertEqual(done['proof_sha256'],again['proof_sha256']);self.assertGreaterEqual(len(fresh.downloads),7)
    def test_attr_drift_refuses_ordinary_git_payload(self):
        pub,bundle,seed=self.setup_pub();(seed/'.gitattributes').write_text('')
        run('git','add','.gitattributes',cwd=seed);run('git','commit','-m','attr change',cwd=seed);run('git','push','origin','main',cwd=seed)
        with self.assertRaises(ValueError):pub.publish(bundle)

    def test_interrupted_staging_is_preserved_and_reconstructed(self):
        pub,bundle,seed=self.setup_pub();(self.cfg.clone/'interrupted.tmp').write_text('preserve this exact byte content')
        done=pub.publish(bundle);self.assertTrue(done['remote_verified'])
        preserved=list(self.cfg.work.glob('interrupted-clone-*'))
        self.assertEqual(len(preserved),1);self.assertEqual((preserved[0]/'interrupted.tmp').read_text(),'preserve this exact byte content')
        self.assertIsNone(pub.blob(pub.fetch(),'interrupted.tmp'))
    def test_http_download_requires_actual_bytes_not_lfs_pointer(self):
        bundle=m.validate_bundle(self.directory,self.cfg,self.frozen);pub=m.Publisher(self.cfg)
        path,row=next((p,v) for p,v in bundle['files'].items() if v['payload'])
        class Response(io.BytesIO):status=200
        actual=row['path'].read_bytes()
        with patch.object(m.urllib.request,'urlopen',return_value=Response(actual)) as http:
            self.assertTrue(pub.download('a'*40,path,row)['verified'])
            self.assertTrue(http.call_args.args[0].startswith('https://media.githubusercontent.com/media/'))
        pointer=('version https://git-lfs.github.com/spec/v1\noid sha256:'+row['sha256']+'\nsize '+str(row['bytes'])+'\n').encode()
        with patch.object(m.urllib.request,'urlopen',return_value=Response(pointer)):
            with self.assertRaises(ValueError):pub.download('a'*40,path,row)
    def test_extra_unsealed_file_and_symlink_refused(self):
        extra=self.directory/'unsealed.txt';extra.write_text('do not publish')
        with self.assertRaises(ValueError):m.validate_bundle(self.directory,self.cfg,self.frozen)
        extra.unlink();payload=next(self.directory.glob('*.tar.zst'));other=self.base/'payload-copy';other.write_bytes(payload.read_bytes());payload.unlink();payload.symlink_to(other)
        with self.assertRaises(ValueError):m.validate_bundle(self.directory,self.cfg,self.frozen)
    def test_seal_mutation_during_archive_verification_rejected(self):
        seal=next(self.directory.glob('*.SEALED.json'))
        def change(*args):seal.write_text(seal.read_text()+' ')
        with patch.object(m,'check_tar',side_effect=change):
            with self.assertRaisesRegex(ValueError,'Source changed'):m.validate_bundle(self.directory,self.cfg,self.frozen)
    def test_shutdown_terminates_only_own_git_command_group(self):
        pub,bundle,seed=self.setup_pub();timer=threading.Timer(.1,lambda:setattr(m,'STOP',True));timer.start();began=time.monotonic()
        try:
            with self.assertRaises(InterruptedError):pub.git('-c','alias.publisherpause=!sleep 30','publisherpause')
            self.assertLess(time.monotonic()-began,4)
        finally:timer.cancel();m.STOP=False

    def test_unverified_remote_proof_never_marks_published(self):
        pub,bundle,seed=self.setup_pub();real=pub.download
        def fail_proof(commit,path,row):
            if path.endswith('.remote-verification.json'):raise ValueError('mock proof download failure')
            return real(commit,path,row)
        with patch.object(pub,'download',side_effect=fail_proof):
            with self.assertRaises(ValueError):pub.publish(bundle)
        self.assertFalse((self.cfg.work/'state'/bundle['label']/'PUBLISHED.json').exists())
        self.assertIsNotNone(pub.blob(pub.fetch(),m.PREFIX+bundle['label']+'.remote-verification.json'))
        self.assertTrue(pub.publish(bundle)['remote_verified'])
    def test_download_shutdown_cannot_claim_success(self):
        bundle=m.validate_bundle(self.directory,self.cfg,self.frozen);pub=m.Publisher(self.cfg)
        path,row=next((p,v) for p,v in bundle['files'].items() if v['payload'])
        class Response(io.BytesIO):
            status=200
            def read(self,n=-1):m.STOP=True;return super().read(n)
        try:
            with patch.object(m.urllib.request,'urlopen',return_value=Response(row['path'].read_bytes())):
                with self.assertRaises(InterruptedError):pub.download('a'*40,path,row)
        finally:m.STOP=False
    def test_only_captured_serving_model_logs_allowed(self):
        bundle=m.validate_bundle(self.directory,self.cfg,self.frozen);coverage=m.load(self.directory/(bundle['label']+'.coverage.json'));coverage['sessions']=['captured']
        base='results/agensh/network_behavior32/main-v3/main/logs/'
        m.source_member_allowed(base+'captured/models/qwen.log',bundle['seal'],coverage)
        for name in ['foreign/models/qwen.log','captured/models/weights.safetensors','captured/models/run.sqlite']:
            with self.assertRaises(ValueError):m.source_member_allowed(base+name,bundle['seal'],coverage)

    def test_watch_retries_startup_network_failure_then_shuts_down(self):
        calls=[]
        def boot():
            calls.append(1)
            if len(calls)==1:raise m.GitFailure('temporary network')
            m.STOP=True
        args=['isolated_publisher.py','--execute','--watch','--interval','1','--expected-source',m.source_hash(),'--expected-freeze',self.frozen]
        try:
            with patch.object(m,'Settings',return_value=self.cfg),patch.object(sys,'argv',args),patch.object(m.Publisher,'ensure_clone',side_effect=boot) as init:
                with self.assertRaises(SystemExit) as result:m.main()
                self.assertEqual(result.exception.code,75);self.assertEqual(init.call_count,2)
            self.assertEqual(len(list((self.cfg.work/'journal').glob('*startup-network-deferred.json'))),1)
        finally:m.STOP=False

    def test_bootstrap_shutdown_exits75_for_own_worker_requeue(self):
        def interrupted():m.STOP=True;raise InterruptedError('SSH interrupted by shutdown')
        args=['isolated_publisher.py','--execute','--watch','--expected-source',m.source_hash(),'--expected-freeze',self.frozen]
        try:
            with patch.object(m,'Settings',return_value=self.cfg),patch.object(sys,'argv',args),patch.object(m.Publisher,'ensure_clone',side_effect=interrupted):
                with self.assertRaises(SystemExit) as result:m.main()
                self.assertEqual(result.exception.code,75)
            self.assertFalse((self.cfg.work/'state').exists())
        finally:m.STOP=False


if __name__=='__main__':unittest.main()
