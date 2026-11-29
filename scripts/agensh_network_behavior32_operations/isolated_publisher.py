"""Append sealed study archives through an isolated clone. Dry-run by default."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import datetime
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import uuid

ROOT=Path(__file__).resolve().parents[2]
GROUP=Path('/data/group_data/cx_group/tianshim')
RUNTIME=ROOT/'results/agensh/network_behavior32/main-v3'
PREFIX='backups/2026-11-29-network-behavior/'
REMOTE='git@github.com:Nozom1466/multiagent-communication-plans-backup.git'
STOP=False


class GitFailure(RuntimeError):
    pass


def need(ok,message):
    if not ok:raise ValueError(message)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def load(path):return json.loads(Path(path).read_text())


def write_new(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(value,sort_keys=True,indent=2).encode()+b'\n'
    if path.exists():
        need(path.read_bytes()==data,'Immutable local record differs: '+str(path));return
    tmp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    with tmp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    os.link(tmp,path);tmp.unlink()


def source_hash():
    parent=Path(__file__).parent
    return hashlib.sha256(canonical({n:sha(parent/n) for n in ('isolated_publisher.py','publisher_worker.sh')})).hexdigest()


@dataclass
class Settings:
    root:Path=ROOT
    runtime:Path=RUNTIME
    outbox:Path=GROUP/'network_behavior32_archive_outbox'
    work:Path=GROUP/'network_behavior32_backup_publisher'
    lfs:Path=GROUP/'network_behavior32_lfs_cache'
    remote:str=REMOTE
    strict:bool=True
    @property
    def clone(self):return self.work/'clone'

    def check(self):
        root=self.root.resolve();work=self.work.resolve();outbox=self.outbox.resolve();lfs=self.lfs.resolve()
        need(root!=work and root not in work.parents and work not in root.parents,'Publisher must be wholly outside original repository')
        need(work!=outbox and work not in outbox.parents and outbox not in work.parents,'Outbox/clone must be disjoint')
        need(root!=lfs and root not in lfs.parents,'LFS cache must not use original repository')
        if self.strict:
            need(self.remote==REMOTE,'Unexpected publication remote')
            need(all(p.is_relative_to(GROUP.resolve()) for p in (work,outbox,lfs)),'Publisher storage must stay on group volume')
        need(not self.clone.is_symlink(),'Clone must not be a symlink')


def source_member_allowed(name,seal,coverage):
    path=PurePosixPath(name)
    need(not path.is_absolute() and '..' not in path.parts,'Unsafe archive member path')
    base=PurePosixPath('results/agensh/network_behavior32/main-v3')
    need(path.is_relative_to(base),'Archive member outside this runtime')
    parts=path.relative_to(base).parts
    need(parts and not any(p in {'.git','.ssh','model_weights','venv','node_modules'} for p in parts),'Forbidden archive content directory')
    name=parts[-1].lower()
    need(not name.startswith('.env') and name not in {'id_rsa','id_ed25519','credentials','credentials.json','known_hosts','config.json.secret'},'Credential file forbidden')
    need(not any(name.endswith(x) for x in ('.safetensors','.bin','.pt','.pth','.ckpt','.gguf','.ggml','.onnx','.db','.sqlite','.sqlite3','.sqlite-wal','.sqlite-shm')),'Weights/runtime database forbidden')
    mode=seal['mode'];cid=set(seal['case_ids']);sessions=set(coverage['sessions']);tasks=set(coverage['task_ids'])
    need('models' not in parts or (len(parts)>=4 and parts[0]==mode and parts[1]=='logs' and parts[2] in sessions),'Model directory outside captured serving session')
    allowed=(len(parts)>=4 and parts[0]==mode and parts[1]=='episodes' and parts[2] in cid)
    allowed |= len(parts)>=4 and parts[0]==mode and parts[1]=='logs' and parts[2] in sessions
    allowed |= len(parts)>=4 and parts[0]==mode and parts[1]=='shards' and parts[2]==str(seal['shard'])
    allowed |= len(parts)==2 and parts[0]=='slurm' and any(parts[1]==t+'.log' for t in tasks)
    allowed |= len(parts)==2 and parts[0]=='submissions' and name.endswith('.json')
    allowed |= len(parts)==1 and parts[0] in {'freeze.json','main_manifest.json','pilot_manifest.json','allocation_plan.json','pilot_certificate.json'}
    allowed |= len(parts)>=2 and parts[0] in {'source','source_external'}
    allowed |= len(parts)>=5 and parts[:3]==('operations','closed-archive-proofs',seal['label'])
    need(allowed,'Archive member outside closed shard scope: '+str(path))


def check_tar(parts,rows):
    expected={x['path']:x for x in rows};seen=set()
    cat=subprocess.Popen(['cat','--',*[str(p) for p in parts]],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    dec=subprocess.Popen(['zstd','-qdc'],stdin=cat.stdout,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL);cat.stdout.close()
    try:
        with tarfile.open(fileobj=dec.stdout,mode='r|') as tar:
            for item in tar:
                if STOP:raise InterruptedError('Shutdown during archive verification')
                need(item.isfile() and item.name in expected and item.name not in seen,'Unexpected/nonregular/duplicate archive member')
                row=expected[item.name];need(item.size==row['bytes'],'Archive member size mismatch')
                stream=tar.extractfile(item);h=hashlib.sha256()
                for block in iter(lambda:stream.read(1<<20),b''):h.update(block)
                need(h.hexdigest()==row['sha256'],'Archive member content mismatch');seen.add(item.name)
        need(dec.wait()==0 and cat.wait()==0 and seen==set(expected),'Incomplete compressed archive')
    finally:
        for process in (dec,cat):
            if process.poll() is None:process.terminate();process.wait()
        dec.stdout.close()


def validate_bundle(directory,cfg,frozen,verify_archive=True):
    cfg.check();directory=Path(directory)
    need(directory.parent.resolve()==cfg.outbox.resolve() and not directory.is_symlink(),'Only direct immutable outbox children')
    label=directory.name;hit=re.fullmatch(r'large-(main|pilot)-v3-shard-(\d{3})-([0-9a-f]{12})',label)
    need(hit is not None and hit[3]==frozen[:12],'Unexpected archive label')
    seal_path=directory/(label+'.SEALED.json');need(seal_path.is_file() and not seal_path.is_symlink(),'Missing closed seal')
    need(seal_path.stat().st_size<=2**20,'Oversize seal');sealed=sha(seal_path);seal=load(seal_path)
    mode=hit[1];sid=int(hit[2]);need(seal.get('schema_version')==1 and seal.get('label')==label and seal.get('mode')==mode and seal.get('shard')==sid and seal.get('freeze')==frozen,'Seal identity differs')
    need(seal.get('snapshot_only') is True and seal.get('study_complete') is False,'Unexpected completion claim')
    need(all(seal.get(k) is True for k in ('archive_verified','closure_verified','source_unchanged')),'Unverified archive closure')
    need(sha(cfg.runtime/'freeze.json')==frozen,'Runtime freeze changed')
    plan=load(cfg.runtime/'allocation_plan.json');f=load(cfg.runtime/'freeze.json')
    plan_rel='results/agensh/network_behavior32/main-v3/allocation_plan.json'
    need(f['files'].get(plan_rel)==sha(cfg.runtime/'allocation_plan.json'),'Allocation plan not bound to freeze')
    if cfg.strict:need(len(plan['main'])==180 and len(plan['pilot'])==5,'Incomplete frozen registry')
    candidates=[s for s in plan[mode] if s['id']==sid];need(len(candidates)==1,'Unregistered shard')
    expected_cases=sorted(candidates[0]['case_ids']);need(seal['case_ids']==expected_cases,'Seal case coverage mismatch')
    files=seal['files'];need(isinstance(files,list) and 4<=len(files)<=1000,'Unexpected sealed file count')
    names=[x['file'] for x in files];need(len(names)==len(set(names)),'Duplicate sealed filename')
    fixed={label+'.'+suffix for suffix in ('inventory.json','members.json.gz','coverage.json','source.json')}
    need(fixed.issubset(names),'Missing sealed metadata')
    for row in files:
        n=row['file'];need(isinstance(n,str) and Path(n).name==n and (n in fixed or re.fullmatch(re.escape(label)+r'\.tar\.zst(?:\.part\d{4})?',n)),'Unapproved filename')
        need(type(row['bytes']) is int and row['bytes']>=0 and re.fullmatch('[0-9a-f]{64}',row['sha256']),'Invalid sealed digest')
        p=directory/n;need(p.is_file() and not p.is_symlink() and p.resolve().parent==directory.resolve(),'Unsafe source file')
        need(p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],'Sealed bytes changed')
    need({p.name for p in directory.iterdir()}==set(names)|{seal_path.name},'Unsealed extra files in outbox')
    coverage=load(directory/(label+'.coverage.json'));source=load(directory/(label+'.source.json'));inventory=load(directory/(label+'.inventory.json'))
    need(all(coverage.get(k)==seal[k] for k in ('label','mode','shard','freeze','case_ids')),'Coverage identity mismatch')
    done=coverage['accepted_done_sha256'];need(set(done)==set(expected_cases) and all(re.fullmatch('[0-9a-f]{64}',v) for v in done.values()),'DONE coverage mismatch')
    need(hashlib.sha256(canonical(done)).hexdigest()==seal['accepted_done_digest'],'DONE digest mismatch')
    need(coverage.get('closure_verified') is True and coverage.get('source_members_after_equal') is True,'Coverage not closed')
    need(source['runtime_freeze']==frozen,'Wrong source provenance')
    need(source['registry_sha256']=={k:sha(cfg.runtime/(k+'.json')) for k in ('main_manifest','pilot_manifest','allocation_plan')},'Registry provenance mismatch')
    need(inventory.get('label')==label and inventory.get('snapshot_only') is True and inventory.get('study_complete') is False and inventory.get('independently_rehashed_all_members') is True,'Archive inventory not verified')
    need(inventory['member_manifest']['file']==label+'.members.json.gz' and inventory['member_manifest']['sha256']==sha(directory/(label+'.members.json.gz')),'Member inventory binding mismatch')
    with gzip.open(directory/(label+'.members.json.gz'),'rb') as stream:raw=stream.read(32*2**20+1)
    need(len(raw)<=32*2**20,'Oversize member inventory');rows=json.loads(raw)
    need(len(rows)==inventory['member_count'] and len({x['path'] for x in rows})==len(rows),'Member cardinality mismatch')
    roots=[PurePosixPath(x) for x in inventory['roots']]
    need(all(not x.is_absolute() and '..' not in x.parts for x in roots),'Unsafe archive roots')
    need(set(coverage['roots']).issubset(inventory['roots']),'Coverage roots omitted from inventory')
    for row in rows:
        source_member_allowed(row['path'],seal,coverage)
        need(any(PurePosixPath(row['path']).is_relative_to(x) for x in roots),'Member not covered by source roots')
        need(type(row['bytes']) is int and row['bytes']>=0 and re.fullmatch('[0-9a-f]{64}',row['sha256']),'Invalid member metadata')
    need(sum(x['bytes'] for x in rows)==inventory['uncompressed_member_bytes'],'Uncompressed size mismatch')
    parts=inventory['parts'];payload_names=[x['file'] for x in parts]
    need(set(payload_names)==set(names)-fixed and len(payload_names)==len(set(payload_names)),'Payload list mismatch')
    need(payload_names==([label+'.tar.zst'] if len(parts)==1 and payload_names[0]==label+'.tar.zst' else [label+'.tar.zst.part'+str(i).zfill(4) for i in range(len(parts))]),'Payload ordering mismatch')
    byname={x['file']:x for x in files};need(all(x==byname[x['file']] for x in parts),'Part hashes disagree')
    combined=hashlib.sha256();size=0
    for n in payload_names:
        with (directory/n).open('rb') as stream:
            for block in iter(lambda:stream.read(1<<20),b''):combined.update(block);size+=len(block)
    need(size==inventory['archive_bytes'] and combined.hexdigest()==inventory['archive_sha256'],'Complete compressed archive mismatch')
    if verify_archive:check_tar([directory/n for n in payload_names],rows)
    need(sealed==sha(seal_path) and all(sha(directory/x['file'])==x['sha256'] for x in files),'Source changed during validation')
    return dict(label=label,seal=seal,seal_sha256=sealed,files={PREFIX+x['file']:dict(path=directory/x['file'],bytes=x['bytes'],sha256=x['sha256'],payload=x['file'] in payload_names) for x in files}|{PREFIX+seal_path.name:dict(path=seal_path,bytes=seal_path.stat().st_size,sha256=sealed,payload=False)})


class Publisher:
    def __init__(self,cfg):self.cfg=cfg;cfg.check();self.queries=[]
    def env(self):
        env={k:v for k,v in os.environ.items() if not k.startswith(('GIT_TRACE','GIT_CONFIG_')) and k not in {'GIT_CURL_VERBOSE','GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_COMMON_DIR','GIT_OBJECT_DIRECTORY','GIT_ALTERNATE_OBJECT_DIRECTORIES','GIT_NAMESPACE','GIT_LFS_SKIP_PUSH'}}
        env.update(GIT_ASKPASS='/bin/false',SSH_ASKPASS='/bin/false',GIT_TERMINAL_PROMPT='0',GIT_LFS_SKIP_SMUDGE='1',GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=yes -o IdentityAgent=none')
        return env
    def git(self,*args,check=True,cwd=None,binary=False):
        command=['git','-c','lfs.storage='+str(self.cfg.lfs),*map(str,args)]
        if STOP:raise InterruptedError('Shutdown before Git operation')
        process=subprocess.Popen(command,cwd=cwd or self.cfg.clone,env=self.env(),text=not binary,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        started=time.monotonic()
        try:
            while True:
                try:stdout,stderr=process.communicate(timeout=1);break
                except subprocess.TimeoutExpired:
                    if STOP or time.monotonic()-started>900:
                        os.killpg(process.pid,signal.SIGTERM)
                        try:process.communicate(timeout=5)
                        except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.communicate()
                        raise InterruptedError('Own Git process interrupted; remote state will be rechecked')
        finally:
            if process.poll() is None:process.terminate();process.wait()
        p=subprocess.CompletedProcess(command,process.returncode,stdout,stderr)
        if check and p.returncode:raise GitFailure('Git command failed ('+str(p.returncode)+'): '+' '.join(map(str,args[:2])))
        return p
    def preflight(self):
        p=self.git('ls-remote','--heads',self.cfg.remote,'main',cwd=self.cfg.work)
        need(re.fullmatch(r'[0-9a-f]{40}\s+refs/heads/main\s*',p.stdout) is not None,'Remote main missing')
        return p.stdout.split()[0]
    def ensure_clone(self):
        self.cfg.work.mkdir(parents=True,exist_ok=True);self.cfg.lfs.mkdir(parents=True,exist_ok=True)
        self.preflight()
        ownership=dict(remote=self.cfg.remote,isolated_root=str(self.cfg.clone.resolve()),original_repository=str(self.cfg.root.resolve()))
        if not self.cfg.clone.exists():
            stage=self.cfg.work/('clone-staging-'+uuid.uuid4().hex)
            self.git('clone','--no-checkout','--filter=blob:none','--depth=1','--single-branch','--branch','main',self.cfg.remote,stage,cwd=self.cfg.work)
            write_new(stage/'.git/PUBLISHER_OWNED.json',ownership);stage.rename(self.cfg.clone)
        need((self.cfg.clone/'.git').is_dir() and not (self.cfg.clone/'.git').is_symlink(),'Not an independent clone')
        need(load(self.cfg.clone/'.git/PUBLISHER_OWNED.json')==ownership,'Clone lacks exact publisher ownership record')
        need(Path(self.git('rev-parse','--git-common-dir').stdout.strip()).as_posix()=='.git','Linked/shared Git metadata forbidden')
        need(self.git('remote','get-url','origin').stdout.strip()==self.cfg.remote,'Clone origin changed')
        need(Path(self.git('rev-parse','--show-toplevel').stdout.strip()).resolve()==self.cfg.clone.resolve(),'Wrong clone working tree')
        initialized=self.cfg.clone/'.git/PUBLISHER_INITIALIZED.json'
        if not initialized.exists():
            self.git('config','core.hooksPath',self.cfg.clone/'.git/publisher-hooks')
            self.git('lfs','install','--local')
            self.git('sparse-checkout','init','--no-cone')
            self.git('sparse-checkout','set','--no-cone','/.gitattributes')
            self.git('checkout','--detach','origin/main')
            write_new(initialized,ownership)
    def recover_dirty_clone(self):
        # Only this publisher's authenticated independent clone can be moved.
        # Preserve every staged/untracked byte; never reset/clean an operator tree.
        self.ensure_clone()
        if not self.git('status','--porcelain').stdout:return False
        target=self.cfg.work/('interrupted-clone-'+str(time.time_ns())+'-'+uuid.uuid4().hex[:8])
        self.journal('preserve-interrupted-clone',destination=str(target))
        self.cfg.clone.rename(target);self.ensure_clone();return True
    def journal(self,kind,**data):
        p=self.cfg.work/'journal'/(str(time.time_ns())+'-'+uuid.uuid4().hex[:8]+'-'+kind+'.json');write_new(p,dict(at=now(),kind=kind,**data));return p
    def fetch(self):
        self.git('fetch','--no-tags','origin','main');return self.git('rev-parse','FETCH_HEAD').stdout.strip()
    def blob(self,commit,path,max_bytes=32*2**20):
        exists=self.git('cat-file','-e',commit+':'+path,check=False)
        if exists.returncode:return None
        size=int(self.git('cat-file','-s',commit+':'+path).stdout);need(size<=max_bytes,'Unexpected oversized remote Git blob')
        p=self.git('show',commit+':'+path,binary=True,check=False)
        need(p.returncode==0,'Cannot read exact remote Git blob');return p.stdout
    @staticmethod
    def pointer(data,row):
        expected=('version https://git-lfs.github.com/spec/v1\noid sha256:'+row['sha256']+'\nsize '+str(row['bytes'])+'\n').encode()
        return data==expected
    def matches(self,commit,path,row):
        data=self.blob(commit,path,512 if row['payload'] else max(row['bytes'],1))
        if data is None:return False
        need(self.pointer(data,row) if row['payload'] else (len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']),'Remote filename already has different bytes: '+path)
        return True
    def additions(self,files,message,race_hook=None):
        allowed=set(files);need(all(p.startswith(PREFIX) and '/' not in p[len(PREFIX):] for p in allowed),'Unapproved Git destination')
        for attempt in range(4):
            if STOP:raise InterruptedError('Publisher shutdown before push')
            base=self.fetch();missing={p:v for p,v in files.items() if not self.matches(base,p,v)}
            if not missing:return base
            dirty=self.git('status','--porcelain').stdout
            if dirty:
                self.recover_dirty_clone();continue
            self.git('sparse-checkout','set','--no-cone','/.gitattributes',*['/'+p for p in sorted(allowed)])
            self.git('checkout','--detach',base)
            for path,row in missing.items():
                dest=self.cfg.clone/path;dest.parent.mkdir(parents=True,exist_ok=True)
                need(not dest.exists(),'Unexpected local filename collision')
                shutil.copyfile(row['path'],dest);need(sha(dest)==row['sha256'],'Copy changed source')
                if row['payload']:need(self.git('check-attr','filter','--',path).stdout.strip().endswith(': lfs'),'Large payload is not LFS tracked')
            self.git('add','--sparse','--',*sorted(missing))
            staged=self.git('diff','--cached','--name-status','--no-renames').stdout.splitlines()
            need(set(staged)=={'A\t'+p for p in missing},'Staging would modify unrelated or existing files')
            for path,row in missing.items():
                if row['payload']:need(self.pointer(self.blob('',path,512),row),'Staged LFS pointer differs')
            self.git('commit','-m',message);commit=self.git('rev-parse','HEAD').stdout.strip()
            self.journal('commit',base=base,commit=commit,paths=sorted(missing),attempt=attempt)
            if race_hook:race_hook(attempt,base,commit)
            if STOP:raise InterruptedError('Publisher shutdown before push')
            pushed=self.git('push','origin','HEAD:refs/heads/main',check=False)
            self.journal('push',commit=commit,returncode=pushed.returncode)
            if pushed.returncode==0:return commit
            latest=self.fetch()
            if latest==base:raise RuntimeError('Push failed without competing main update; preserve for retry/diagnosis')
            # Only unpublished local additions are reconstructed on new remote main.
            # All original remote commits remain parents; no force or merge is used.
        raise RuntimeError('Concurrent main updates exceeded four bounded attempts')
    def download(self,commit,path,row):
        host='https://media.githubusercontent.com/media/' if row['payload'] else 'https://raw.githubusercontent.com/'
        url=host+'Nozom1466/multiagent-communication-plans-backup/'+commit+'/'+path
        h=hashlib.sha256();total=0
        if STOP:raise InterruptedError('Shutdown before remote verification')
        with urllib.request.urlopen(url,timeout=60) as response:
            need(response.status==200,'Remote download not successful')
            for block in iter(lambda:response.read(1<<20),b''):
                if STOP:raise InterruptedError('Shutdown during remote verification')
                h.update(block);total+=len(block);need(total<=row['bytes'],'Oversized remote payload')
        need(total==row['bytes'] and h.hexdigest()==row['sha256'],'Actual remote payload digest differs')
        return dict(path=path,url=url,bytes=total,sha256=h.hexdigest(),verified=True)
    def reachable(self,commit):
        tip=self.fetch()
        if self.git('merge-base','--is-ancestor',commit,tip,check=False).returncode:
            self.git('fetch','--deepen=1000','origin','main');tip=self.git('rev-parse','FETCH_HEAD').stdout.strip()
        need(self.git('merge-base','--is-ancestor',commit,tip,check=False).returncode==0,'Published commit not reachable from main')
        return tip
    def publish(self,bundle):
        label=bundle['label'];state=self.cfg.work/'state'/label;state.mkdir(parents=True,exist_ok=True)
        marker=state/'PUBLISHED.json'
        if marker.exists():
            done=load(marker);need(done['seal_sha256']==bundle['seal_sha256'],'Published seal changed');return done
        data_commit=self.additions(bundle['files'],'Back up closed study shard '+label)
        proof_path=PREFIX+label+'.remote-verification.json';base=self.fetch();old=self.blob(base,proof_path)
        proof_local=state/(label+'.remote-verification.json');reused=old is not None or proof_local.exists()
        if old is not None:
            proof=json.loads(old);need(proof['label']==label and proof['seal_sha256']==bundle['seal_sha256'],'Remote proof differs from sealed input')
            need({x['path']:(x['bytes'],x['sha256']) for x in proof['files']}=={p:(v['bytes'],v['sha256']) for p,v in bundle['files'].items()},'Remote proof has different coverage')
            if proof_local.exists():need(proof_local.read_bytes()==old,'Local/remote proof conflict')
            else:proof_local.write_bytes(old)
        elif proof_local.exists():proof=load(proof_local)
        else:
            verified=[self.download(data_commit,p,v) for p,v in sorted(bundle['files'].items())]
            proof=dict(schema_version=1,label=label,seal_sha256=bundle['seal_sha256'],commit=data_commit,created_utc=now(),actual_remote_downloads=True,all_downloads_rehashed=True,study_complete=False,files=verified)
            write_new(proof_local,proof)
        need(proof['label']==label and proof['seal_sha256']==bundle['seal_sha256'] and proof.get('actual_remote_downloads') is True and proof.get('all_downloads_rehashed') is True,'Invalid preserved proof')
        need(re.fullmatch('[0-9a-f]{40}',proof['commit']) is not None,'Invalid data commit')
        need({x['path']:(x['bytes'],x['sha256']) for x in proof['files']}=={p:(v['bytes'],v['sha256']) for p,v in bundle['files'].items()} and all(x.get('verified') is True for x in proof['files']),'Proof file coverage differs')
        self.reachable(proof['commit'])
        # Recheck preserved proofs after a restart; a claim in a JSON file is not
        # substituted for independently obtained bytes at the exact data commit.
        if reused:
            for p,v in sorted(bundle['files'].items()):self.download(proof['commit'],p,v)
        row=dict(path=proof_local,bytes=proof_local.stat().st_size,sha256=sha(proof_local),payload=False)
        proof_commit=self.additions({proof_path:row},'Verify remote backup '+label)
        checked=self.download(proof_commit,proof_path,row);tip=self.reachable(proof_commit)
        done=dict(schema_version=1,label=label,seal_sha256=bundle['seal_sha256'],data_commit=proof['commit'],proof_commit=proof_commit,proof_sha256=row['sha256'],proof_download=checked,verified_main_tip=tip,published_at=now(),remote_verified=True,study_complete=False)
        write_new(marker,done);self.journal('published',**done);return done


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('ab') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield
        finally:fcntl.flock(f,fcntl.LOCK_UN)


def stop(signum,frame):
    global STOP
    STOP=True


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--execute',action='store_true');p.add_argument('--watch',action='store_true');p.add_argument('--label');p.add_argument('--expected-source');p.add_argument('--expected-freeze');p.add_argument('--source-hash',action='store_true');p.add_argument('--interval',type=int,default=60)
    args=p.parse_args()
    if args.source_hash:print(source_hash());return
    need(args.expected_freeze is not None and re.fullmatch('[0-9a-f]{64}',args.expected_freeze),'Expected runtime freeze required')
    need(not args.execute or args.expected_source==source_hash(),'Execute requires exact source fingerprint')
    need(1<=args.interval<=60,'Polling interval must be 1..60s')
    need(args.label is None or re.fullmatch(r'large-(main|pilot)-v3-shard-\d{3}-[0-9a-f]{12}',args.label),'Invalid selected label')
    cfg=Settings();cfg.check();captured=source_hash();runtime_bound={p:sha(cfg.runtime/p) for p in ('freeze.json','allocation_plan.json','main_manifest.json','pilot_manifest.json')};signal.signal(signal.SIGUSR1,stop)
    cfg.work.mkdir(parents=True,exist_ok=True)
    with lock(cfg.work/'publisher.lock'):
        publisher=Publisher(cfg);validated={};hard_holds=set();failures=0;initialized=False
        while not STOP:
            need(source_hash()==captured,'Publisher source changed; stop')
            need(all(sha(cfg.runtime/p)==digest for p,digest in runtime_bound.items()),'Runtime registration changed; stop')
            if args.execute and not initialized:
                try:publisher.ensure_clone();initialized=True
                except InterruptedError:
                    if STOP:break
                    raise
                except GitFailure as error:
                    failures+=1;publisher.journal('startup-network-deferred',reason=str(error));print(json.dumps(dict(status='startup-network-deferred',reason=str(error))),flush=True)
                    if not args.watch:break
                    until=time.monotonic()+args.interval
                    while not STOP and time.monotonic()<until:time.sleep(min(1,until-time.monotonic()))
                    continue
            for directory in sorted(cfg.outbox.glob(args.label or 'large-*-v3-shard-*')):
                if STOP:break
                if directory.name in hard_holds:continue
                if not directory.is_dir() or not (directory/(directory.name+'.SEALED.json')).is_file():continue
                marker=cfg.work/'state'/directory.name/'PUBLISHED.json'
                if marker.exists():
                    need(load(marker)['seal_sha256']==sha(directory/(directory.name+'.SEALED.json')),'Previously published seal changed');continue
                try:
                    stamps=tuple((p.name,p.stat().st_dev,p.stat().st_ino,p.stat().st_size,p.stat().st_mtime_ns,p.stat().st_ctime_ns) for p in sorted(directory.iterdir()))
                    cached=validated.get(directory.name)
                    bundle=cached[1] if cached and cached[0]==stamps else validate_bundle(directory,cfg,args.expected_freeze)
                    validated[directory.name]=(stamps,bundle)
                    need(source_hash()==captured,'Publisher source changed during validation')
                    result=publisher.publish(bundle) if args.execute else dict(label=bundle['label'],validated=True,read_only=True,files=len(bundle['files']))
                    print(json.dumps(result),flush=True)
                except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as error:
                    failures+=1
                    publisher.journal('held',label=directory.name,error_type=type(error).__name__,reason=str(error)[:1500]);print(json.dumps(dict(label=directory.name,status='held',reason=str(error)[:500])),flush=True)
                    if isinstance(error,ValueError):hard_holds.add(directory.name)
                    # No scientific retry or seal deletion. A later loop can retry
                    # a transient network issue; a conflicting remote stays held.
            if not args.watch:break
            until=time.monotonic()+args.interval
            while not STOP and time.monotonic()<until:time.sleep(min(1,until-time.monotonic()))
    if STOP:raise SystemExit(75)
    if failures and not args.watch:raise SystemExit(2)


if __name__=='__main__':main()
