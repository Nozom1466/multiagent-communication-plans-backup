"""Operational admission using unchanged, fully-verified evidence caches.

No scientific implementation is patched. Full final verification remains in the
original runner; these caches only avoid repeating raw hashes while scheduling.
"""
from __future__ import annotations
import argparse
from collections import Counter
from contextlib import contextmanager
import fcntl
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import shutil
import sys
import time
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
V3=ROOT/'scripts/agensh_network_behavior32_v3'
OUT=ROOT/'results/agensh/network_behavior32/main-v3'
FREEZE='9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
CORE='3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134'
ANALYSIS=OUT/'analysis'/CORE
SBATCH_WRAPPER=OUT/'controller/submit-bin/sbatch'
START_SELF=Path(__file__).read_bytes()
STOP=False
CRITICAL=0


class Restart(BaseException):pass
def restart(*args):
    global STOP
    STOP=True
    if not CRITICAL:raise Restart('Admission controller interrupted; preserve state')
def check_stop():
    p=os.getenv('FAST_ADMISSION_STOP_FILE')
    if STOP or (p and Path(p).exists() and Path(p).stat().st_size):raise Restart('Stop requested')
@contextmanager
def critical():
    # Never interrupt between sbatch acceptance and its standard durable ledger.
    # Once the command returns, stop before another submission. No RPC retry.
    global CRITICAL
    CRITICAL+=1
    try:yield
    finally:CRITICAL-=1
def require(ok,why):
    if not ok:raise ValueError(why)
def read(p):return json.loads(Path(p).read_text())
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def stamp(p):
    try:s=Path(p).stat()
    except FileNotFoundError:return None
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]
def immutable(p,data):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(canonical(data)+b'\n');f.flush();os.fsync(f.fileno())


def source_files():
    require(sha(OUT/'freeze.json')==FREEZE,'Wrong runtime freeze')
    frozen=read(OUT/'freeze.json');core=read(ANALYSIS/'analysis_source.json')
    require(core['fingerprint']==CORE==hashlib.sha256(canonical(dict(files=core['source_sha256'],environment=core['environment']))).hexdigest(),'Wrong analysis source binding')
    names={str((ROOT/p).resolve()):v for p,v in frozen['files'].items()}
    for mapping in (frozen.get('metric_runtime_sources',{}),core['source_sha256']):
        for p,digest in mapping.items():
            p=str(Path(p).resolve())
            require(p not in names or names[p]==digest,'Conflicting source bindings')
            names[p]=digest
    require(all(sha(p)==digest for p,digest in names.items()),'Frozen dependency changed')
    extras=[HERE/n for n in ('fast_admission.py','fast_admission_worker.sh','test_fast_admission.py','FAST_ADMISSION.md','capacity_helper.py')]
    ledger=read(OUT/'controller/submission.json')
    require(Path(ledger['wrapper']).resolve()==SBATCH_WRAPPER.resolve() and sha(SBATCH_WRAPPER)==ledger['wrapper_sha256'],
            'Original authenticated sbatch wrapper changed')
    extras += [V3/'watch.py',ANALYSIS/'analysis_source.json',OUT/'freeze.json',OUT/'pilot_certificate.json',
               OUT/'controller/submission.json',SBATCH_WRAPPER]
    names.update({str(p.resolve()):sha(p) for p in extras});return names


def make_pin(path):
    require(Path(__file__).read_bytes()==START_SELF,'Operator changed during import')
    body=dict(schema_version=1,kind='scheduling_stat_cache_only',freeze=FREEZE,core=CORE,files=source_files(),
              python=sys.version,prefix=str(Path(sys.prefix).resolve()))
    body['fingerprint']=hashlib.sha256(canonical(body)).hexdigest();immutable(path,body);return body


class Guard:
    def __init__(self,path,expected):
        self.path=Path(path);before=stamp(path);pinsha=sha(path);self.pin=read(path);body={k:v for k,v in self.pin.items() if k!='fingerprint'}
        require(self.pin['fingerprint']==expected==hashlib.sha256(canonical(body)).hexdigest(),'Wrong operational source pin')
        require(body['freeze']==FREEZE and body['core']==CORE and body['python']==sys.version
                and body['prefix']==str(Path(sys.prefix).resolve()),'Operator environment differs')
        require(body['files']==source_files(),'Operational source closure changed')
        require(stamp(path)==before and sha(path)==pinsha,'Pin changed during verification')
        self.stamps={p:stamp(p) for p in body['files']};self.stamps[str(self.path.resolve())]=stamp(path)
    def check(self):
        check_stop()
        require(all(stamp(p)==old for p,old in self.stamps.items()),'Pinned source metadata changed; stop admission')


def components():
    sys.path.insert(0,str(V3))
    backend=importlib.import_module('main_run');extractor=importlib.import_module('analysis_extract')
    submitter=importlib.import_module('main_submit');watch=importlib.import_module('watch')
    spec=importlib.util.spec_from_file_location('admission_capacity',HERE/'capacity_helper.py')
    capacity=importlib.util.module_from_spec(spec);spec.loader.exec_module(capacity)
    return backend,extractor,submitter,watch,capacity


def verify_submission_executable():
    found=shutil.which('sbatch')
    require(found is not None and Path(found).resolve()==SBATCH_WRAPPER.resolve(),
            'PATH must retain the original authenticated study sbatch wrapper')


class Evidence:
    """Source-bound accepted cases; never checks delivery/task success."""
    def __init__(self,backend,extractor,guard,out=OUT,analysis=ANALYSIS):
        self.backend=backend;self.extractor=extractor;self.guard=guard;self.out=Path(out).resolve();self.analysis=Path(analysis).resolve()
        self.registries={m:backend.read(self.out/(m+'_manifest.json')) for m in ('main','pilot')}
        self.cases={m:{c['id']:c for c in r['cases']} for m,r in self.registries.items()}
        require(len(self.cases['main'])==12060 and len(self.cases['pilot'])==80,'Wrong registration counts')
        self.code=extractor._code_binding();self.indexes={};self.memo={};self.counts=Counter();self.anchors={}
    def expected(self,mode,cid):return self.backend.derive_execution_case(self.cases[mode][cid],FREEZE)
    def index(self,mode):
        path=self.analysis/mode/'features/manifest.json';st=stamp(path)
        if st is None:return {}
        old=self.indexes.get(mode)
        if old and old[0]==st:return old[1]
        # Atomic producer replacement is permitted; this immutable captured
        # index is never treated as a final scientific certificate.
        data=path.read_bytes();meta=json.loads(data)
        require(st==stamp(path),'Feature index changed while reading; retry next cycle')
        cohort='formal_main' if mode=='main' else 'pilot'
        if meta.get('analysis_source_fingerprint')!=CORE or meta.get('execution_freeze')!=FREEZE:
            self.counts['index_unbound']+=1;return {}
        require(meta.get('version')==self.extractor.VERSION and meta.get('data_cohort')==cohort,
                'Feature index schema/cohort differs')
        entries={i['case_id']:i for i in meta['cases']}
        require(len(entries)==len(meta['cases']) and set(entries)<=set(self.cases[mode]),'Duplicate/foreign cached case')
        self.indexes[mode]=(st,entries,hashlib.sha256(data).hexdigest());return entries
    def cache(self,mode,cid,attempt,marker_digest,marker):
        entry=self.index(mode).get(cid)
        if not entry:return None
        root=(self.analysis/mode/'features').resolve()
        fast=self.extractor._fast_cached(attempt,root,entry,self.code)
        if not fast:return None
        home,meta,_,hint=fast
        require(meta['version']==self.extractor.VERSION and meta['data_cohort']==('formal_main' if mode=='main' else 'pilot')
                and meta['scientific_data'] is (mode=='main'),'Cache metadata cohort differs')
        require(meta['source']['done_path']==str((attempt.parent/'DONE.json').resolve())
                and meta['source']['done_sha256']==marker_digest,'Accepted DONE differs from bound cache')
        require(meta['counts'].get('agents')==32 and meta['counts'].get('episodes')==1,'Cached case does not contain32 seats')
        require(all(marker['files'].get(name)==digest for name,digest in meta['source']['files'].items()),
                'Cached raw/audit hashes differ from accepted marker')
        return dict(cache_manifest=str(home/'manifest.json'),cache_manifest_sha256=hint['manifest_sha256'],
                    cache_fingerprint=meta['fingerprint'],index_sha256=self.indexes[mode][2])
    def valid_done(self,home,frozen):
        self.guard.check();require(frozen==FREEZE,'Wrong requested freeze')
        home=Path(home).resolve();mode=home.parent.parent.name;cid=home.name
        require(mode in self.cases and cid in self.cases[mode] and home==self.out/mode/'episodes'/cid,'Foreign case path')
        marker_path=home/'DONE.json';key=mode+'/'+cid
        if not marker_path.exists():
            require(key not in self.anchors,'Previously validated DONE disappeared');return False
        before_marker=stamp(marker_path);data=marker_path.read_bytes();digest=hashlib.sha256(data).hexdigest();marker=json.loads(data)
        require(before_marker==stamp(marker_path),'DONE changed while reading')
        require(marker.get('id')==cid and marker.get('freeze')==FREEZE and set(marker.get('files',{}))==self.backend.EVIDENCE,
                'Malformed accepted marker')
        require(key not in self.anchors or self.anchors[key]==digest,'Previously validated DONE bytes changed')
        name=marker.get('attempt','');require(Path(name).name==name and name.startswith('attempt-'),'Unsafe accepted attempt')
        attempt=(home/name).resolve();require(attempt.parent==home,'Attempt escaped case home')
        current=self.extractor._evidence_stamps(attempt)
        expected=self.expected(mode,cid);case_digest=hashlib.sha256(canonical(expected)).hexdigest()
        memo=self.memo.get(key)
        binding=dict(attempt=str(attempt),done_sha256=digest,case_sha256=case_digest,evidence_stamps=current)
        if memo==binding:
            self.counts['full_verified_stat_reuse']+=1
        else:
            cached=self.cache(mode,cid,attempt,digest,marker)
            if cached is not None:
                self.counts['analysis_cache_stat_reuse']+=1
            else:
                self.counts['original_full_valid_done']+=1
                if not self.backend.valid_done(home,FREEZE):return False
            # Small exact launch data is checked even on an analysis-cache hit.
            launch=self.backend.read(attempt/'launch.json')
            require(launch.get('freeze')==FREEZE and launch.get('caseSpec')==expected,'Accepted launch differs from registration')
            require(current==self.extractor._evidence_stamps(attempt),'Evidence changed during acceptance validation')
            require(sha(marker_path)==digest,'DONE changed during acceptance validation')
            # Only locally FULL-validated evidence becomes an independent memo;
            # analysis-cache cases keep checking their complete cache binding.
            if cached is None:self.memo[key]=binding
        require(current==self.extractor._evidence_stamps(attempt),'Evidence changed during scheduling check')
        self.anchors[key]=digest;return True
    def pilot_certificate(self):
        self.guard.check();p=self.out/'pilot_certificate.json';digest=sha(p);cert=self.backend.read(p)
        require(all(cert.get(k) is True for k in ('passed','implementation_audited','diagnostic_pass')),'Pilot gate not passed')
        require(cert['freeze']==FREEZE and cert['runtime']==self.backend.RUNTIME,'Wrong pilot runtime')
        require(cert['main_manifest_sha256']==sha(self.out/'main_manifest.json') and cert['pilot_manifest_sha256']==sha(self.out/'pilot_manifest.json'),'Pilot registry binding differs')
        require(set(cert['markers'])==set(self.cases['pilot']),'Pilot certificate lacks exact80 cases')
        for cid,expected in cert['markers'].items():
            home=self.out/'pilot/episodes'/cid
            require(self.valid_done(home,FREEZE) and sha(home/'DONE.json')==expected,'Pilot evidence differs from certificate')
        require(sha(p)==digest,'Pilot certificate changed');return cert


class Submitter:
    def __init__(self,backend,frozen_submitter,capacity,evidence,guard):
        self.backend=backend;self.original=frozen_submitter;self.capacity=capacity;self.evidence=evidence;self.guard=guard
        self.spec=backend.read(backend.OUT/'allocation_plan.json');self.shards={s['id']:s for s in self.spec['main']}
        require(len(self.shards)==180,'Wrong shard registration')
    def scheduler_snapshot(self):
        self.guard.check();c=self.capacity
        regs=c.successful_arrays(self.backend.OUT/'submissions',FREEZE)
        snap=c.scheduler_snapshot(regs,self.shards,FREEZE)
        for aid,info in snap['arrays'].items():
            running=sum(j['own'] and j.get('array_id')==aid and j['state'] in c.ACTIVE for j in snap['jobs'])
            require(info['throttle']>0 and running<=info['throttle'],'Active count exceeds throttle; no unsafe frozen-plan accounting')
            info['comment']=self.original.PREFIX+'/main/'+FREEZE
        return snap
    def build_plan(self,*args,**kwargs):return self.original.build_plan(*args,**kwargs)
    def get_plan(self,mode='main',cap=24):
        require(mode=='main' and cap==24,'Only original main mode and24GPU ceiling are supported')
        complete=[s['id'] for s in self.spec[mode] if all(self.evidence.valid_done(self.backend.OUT/mode/'episodes'/cid,FREEZE) for cid in s['case_ids'])]
        diagnoses=[s['id'] for s in self.spec[mode] if (self.backend.OUT/mode/'shards'/str(s['id'])/'diagnosis_required.json').exists()]
        snap=self.scheduler_snapshot();plan=self.build_plan(self.spec,snap,mode,cap,complete,FREEZE,diagnoses)
        plan.update(frozen=FREEZE,read_only=True,qos_submitted_tasks=sum(j['qos']=='preempt_qos' for j in snap['jobs']))
        return plan
    def submit(self,mode,cap,execute=False):
        if not execute:return self.get_plan(mode,cap)
        self.guard.check();verify_submission_executable();self.evidence.pilot_certificate();directory=self.backend.OUT/'submissions'
        with (directory/'lock').open('ab') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            plan=self.get_plan(mode,cap);records=[]
            path=directory/(str(time.time_ns())+'-'+uuid.uuid4().hex[:8]+'.json')
            for item in plan['arrays']:
                current=self.get_plan(mode,cap)
                allowed=next((a for a in current['arrays'] if a['composition_index']==item['composition_index']),None)
                if allowed is None:continue
                if current['qos_submitted_tasks']+len(allowed['shards'])>100:
                    return dict(read_only=False,records=records,admission_wait='observed_QOS100_submit_limit')
                self.guard.check();verify_submission_executable();check_stop();before=time.time()
                # The command is exactly the frozen planner's command. This
                # adapter neither changes array order nor any worker argument.
                with critical():
                    result=self.original.subprocess.run(allowed['command'],text=True,capture_output=True)
                    record=dict(**allowed,submitted_at=before,returncode=result.returncode,
                                stdout=result.stdout.strip(),stderr=result.stderr.strip(),freeze=FREEZE,mode=mode)
                    records.append(record);self.backend.write(path,dict(records=records,cap=cap,mode=mode))
                check_stop()
                if result.returncode:raise RuntimeError('Submission failed; prior arrays retained: '+result.stderr)
            return dict(read_only=False,records=records)


def controller_class(watch):
    class FastController(watch.Controller):
        def __init__(self,evidence,guard,**kwargs):
            self.evidence=evidence;self.guard=guard;super().__init__(**kwargs)
        def _completed(self,mode,cases,frozen):
            completed=set();failures=[]
            for case in cases:
                key=mode+'/'+case['id'];home=self.out/mode/'episodes'/case['id'];p=home/'DONE.json'
                old=self.state['marker_cache'].get(key)
                if not p.exists():
                    if old:failures.append(self._error('evidence:'+key,ValueError('Previously accepted marker disappeared')))
                    continue
                try:
                    digest=sha(p)
                    require(not old or digest==old['marker_sha256'],'Immutable accepted marker changed')
                    if not self.evidence.valid_done(home,frozen):continue
                    require(sha(p)==digest,'DONE changed during controller acceptance')
                    self.state['marker_cache'][key]=dict(stamp=watch.file_stamp(p),freeze=frozen,marker_sha256=digest)
                    completed.add(case['id'])
                except Exception as error:failures.append(self._error('evidence:'+key,error))
            return completed,failures
        def _authorize(self,frozen,main=False):
            self.guard.check();require(frozen==FREEZE,'Wrong source authorization')
            self.backend.verify_model_certificate()
            if main:self.evidence.pilot_certificate()
        def _finish(self,result,execute):
            result['scheduling_validation']=dict(self.evidence.counts)
            result['admission_source_fingerprint']=self.guard.pin['fingerprint']
            return super()._finish(result,execute)
        def save(self):
            with critical():super().save()
    return FastController


def run():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--make-pin',type=Path);ap.add_argument('--source-pin',type=Path)
    ap.add_argument('--expected-source-fingerprint');ap.add_argument('--execute',action='store_true');ap.add_argument('--once',action='store_true')
    ap.add_argument('--interval',type=int,default=60);args=ap.parse_args()
    if args.make_pin:print(json.dumps(make_pin(args.make_pin)));return 0
    require(args.source_pin and args.expected_source_fingerprint,'Explicit source pin required')
    require(1<=args.interval<=60,'Polling interval must be1..60seconds')
    guard=Guard(args.source_pin,args.expected_source_fingerprint)
    backend,extractor,original,watch,capacity=components();guard.check()
    evidence=Evidence(backend,extractor,guard);submitter=Submitter(backend,original,capacity,evidence,guard)
    lock=None;controller=None
    try:
        if args.execute:
            # Exact same lock as original watch.main; never run two writers.
            lock=(backend.OUT/'controller/lock').open('ab');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        controller=controller_class(watch)(evidence=evidence,guard=guard,backend=backend,submitter=submitter,cap=24)
        while True:
            guard.check();result=controller.step(execute=args.execute);print(json.dumps(result),flush=True)
            if args.once or result['status']=='execution_complete_verified':break
            time.sleep(args.interval)
    except Restart:
        if args.execute and controller is not None:controller.save()
        return 75
    finally:
        if lock:lock.close()
    return 0


def main():
    signal.signal(signal.SIGUSR1,restart);signal.signal(signal.SIGTERM,restart)
    try:
        p=os.getenv('FAST_ADMISSION_READY_FILE')
        if p:Path(p).write_text('handlers-ready\n')
        check_stop();return run()
    except Restart:return 75


if __name__=='__main__':sys.exit(main())
