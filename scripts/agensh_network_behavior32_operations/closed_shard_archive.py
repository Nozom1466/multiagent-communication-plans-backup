"""Read-only, restartable packaging of fully accepted, scheduler-closed v3 shards."""
from __future__ import annotations
import argparse
import datetime as dt
import fcntl
from functools import lru_cache
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
REL = Path('results/agensh/network_behavior32/main-v3')
OUT = ROOT / REL
EXPECTED = '9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
OUTBOX = Path('/data/group_data/cx_group/tianshim/network_behavior32_archive_outbox')
STAGING = Path('/data/group_data/cx_group/tianshim/network_behavior32_archive_staging')
HERE = Path(__file__).resolve().parent
ENGINE = ROOT / 'scripts/agensh_network_behavior32_v3/archive.py'
RUNNER = ROOT / 'scripts/agensh_network_behavior32_v3/main_run.py'
EVIDENCE = {'audit.json','events.jsonl','fixture.json','launch.json','outcome.json','serving_metrics.json'}
FIELDS = ['JobIDRaw','JobID','JobName','State','ExitCode','Start','End','ElapsedRaw','NodeList','DBIndex','Submit']
TERMINAL = {'COMPLETED','CANCELLED','PREEMPTED','TIMEOUT','FAILED','NODE_FAIL','OUT_OF_MEMORY','BOOT_FAIL','DEADLINE','REVOKED'}
STOP = False

class NotReady(Exception):
    pass

class ArchiveInterrupted(BaseException):
    """Unwind active hashing/streaming so the worker can requeue before expiry."""
    pass

def check(value, message):
    if not value:
        raise ValueError(message)

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def read(path): return json.loads(Path(path).read_text())
def write(path, value):
    with Path(path).open('x') as f:
        json.dump(value,f,indent=2,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
def utc(): return dt.datetime.now(dt.timezone.utc).isoformat()
def run(argv):
    return subprocess.run(argv,check=True,capture_output=True,text=True,timeout=90,
                          env={**os.environ,'TZ':'UTC'}).stdout

def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def stat(path):
    s=Path(path).stat()
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]

class SourceGuard:
    def __init__(self, expected_source):
        check(sha(__file__)==expected_source,'Watcher source differs from explicit pin')
        check(sha(OUT/'freeze.json')==EXPECTED,'Foreign runtime freeze')
        frozen=read(OUT/'freeze.json')
        self.hashes={str(Path(__file__).resolve()):expected_source,str(ENGINE):sha(ENGINE),str(OUT/'freeze.json'):EXPECTED}
        for n,h in frozen['files'].items():
            self.hashes[str(ROOT/n)]=h;self.hashes[str(OUT/'source'/n)]=h
        for n,h in frozen['metric_runtime_sources'].items():self.hashes[n]=h
        external={str(p):sha(p) for p in sorted((OUT/'source_external').glob('vllm-metrics-*.py'))}
        check(sorted(external.values())==sorted(frozen['metric_runtime_sources'].values()),'Frozen external metric sources differ')
        self.hashes.update(external)
        for n in ('main_manifest.json','pilot_manifest.json','allocation_plan.json'):
            self.hashes[str(OUT/n)]=sha(OUT/n)
        for p,h in self.hashes.items():check(sha(p)==h,'Source hash differs: '+p)
        self.stats={p:stat(p) for p in self.hashes}
        self.pilot_cert=None
    def verify(self):
        check(all(stat(p)==s for p,s in self.stats.items()),'Pinned source changed during watcher lifetime')
    def pilot(self):
        if self.pilot_cert is None:
            if not (OUT/'pilot_certificate.json').exists():raise NotReady('Pilot certificate absent')
            sys.path.insert(0,str(RUNNER.parent))
            runner=module(RUNNER,'closed_archive_main_runner')
            runner.verify_pilot_certificate(EXPECTED)
            self.pilot_cert=sha(OUT/'pilot_certificate.json')
        check(sha(OUT/'pilot_certificate.json')==self.pilot_cert,'Pilot certificate changed')


@lru_cache(maxsize=2)
def registration(mode):
    """One immutable manifest index per mode; allocation plan owns main shards."""
    plan=read(OUT/'allocation_plan.json')[mode]
    check(len(plan)==(180 if mode=='main' else 5),'Unexpected registered shard count')
    check({x['id'] for x in plan}==set(range(len(plan))),'Duplicate or missing registered shard')
    manifest=read(OUT/f'{mode}_manifest.json')
    cases=manifest['cases'];check(len(cases)==(12060 if mode=='main' else 80),'Unexpected registered case count')
    index={c['id']:c for c in cases};check(len(index)==len(cases),'Duplicate registered case ID')
    assigned=[cid for item in plan for cid in item['case_ids']]
    check(len(assigned)==len(set(assigned))==len(index) and set(assigned)==set(index),'Allocation plan is not an exact disjoint case partition')
    for item in plan:
        for cid in item['case_ids']:
            case=index[cid]
            check(case.get('mode')==mode and case['K']==item['K'] and case['models']==item['models'],'Plan/model composition mismatch')
            # Pilot registration has an explicit shard; formal scientific cases do not.
            if 'shard' in case:check(case['shard']==item['id'],'Explicit pilot shard differs from allocation')
    return {item['id']:item for item in plan},index


def registered(mode, shard):
    plans,index=registration(mode)
    check(shard in plans,'Unknown registered shard')
    spec=plans[shard]
    # Identical to frozen main_run.registered_cases lookup; no scientific key added.
    return spec,[index[cid] for cid in spec['case_ids']]


def submissions(mode, spec):
    jobs={};paths=[]
    for path in sorted((OUT/'submissions').glob('*.json')):
        obj=read(path)
        for r in obj.get('records',[]):
            if r.get('mode')!=mode or spec['id'] not in r.get('shards',[]) or r.get('returncode')!=0:continue
            check(r['freeze']==EXPECTED and r['K']==spec['K'] and r['models']==spec['models'] and r['composition_index']==spec['composition_index'],'Foreign shard submission')
            parent=r['stdout'].strip().split(';')[0]
            check(re.fullmatch(r'\d+',parent) is not None,'Invalid submitted array ID')
            task=f"{parent}_{spec['id']}"
            check(task not in jobs,'Duplicate task submission ledger')
            jobs[task]=f"nb32-main-v3-{mode}-c{spec['composition_index']}"
            if path not in paths:paths.append(path)
    if not jobs:raise NotReady('No successful registered submission')
    return jobs,paths


def parse_accounting(text):
    rows=[]
    for line in text.splitlines():
        if not line.strip():continue
        values=line.split('|')
        check(len(values)==len(FIELDS),'Unexpected accounting schema')
        rows.append(dict(zip(FIELDS,values)))
    return rows


def assert_closed(tasks, queue, rows):
    """Task identity is array_parent_index; numeric JobIDRaw may differ."""
    queued={line.split('|',1)[0].strip() for line in queue.splitlines() if line.strip()}
    if queued & set(tasks):raise NotReady('Captured array task remains queued or active')
    selected=[r for r in rows if r['JobID'] in tasks]
    for task,name in tasks.items():
        history=[r for r in selected if r['JobID']==task]
        if not history:raise NotReady('Accounting has no captured task history')
        check(all(r['JobName']==name for r in history),'Accounting task name differs from submission')
        for r in history:
            state=r['State'].split()[0].rstrip('+')
            if state not in TERMINAL|{'REQUEUED'} or r['End'] in ('','Unknown','None'):raise NotReady('Allocation not terminal')
            check(re.fullmatch(r'\d+',r['JobIDRaw']) is not None,'Unknown numeric allocation ID')
        # Requeues preserve old rows; the final allocation must itself be closed.
        latest=max(history,key=lambda r:(r['Submit'],r['Start'],r['End'],int(r['DBIndex'] or 0)))
        if latest['State'].split()[0].rstrip('+')=='REQUEUED':raise NotReady('Requeued task has no final terminal allocation')
    return selected


def is_purged_controller_record(result, task):
    """Recognize only known missing-record replies after queue/accounting checks.

    Array tasks use a different Slurm reply from ordinary purged job IDs. A
    different ID, extra output, other return code, or multiline error is not
    evidence of purging and must retain the scheduler-query hold.
    """
    if result.returncode != 1 or result.stdout != '' or not re.fullmatch(r'\d+(?:_\d+)?', task):
        return False
    messages = (f'Job {task} not found', 'Invalid job id specified',
                'slurm_load_jobs error: Invalid job id specified')
    return result.stderr in {text + ending for text in messages for ending in ('', '\n')}


def scheduler(tasks):
    queue=run(['squeue','--array','-h','-u','tianshim','-o','%i|%T'])
    parents=sorted({x.split('_')[0] for x in tasks})
    acct=run(['sacct','-D','-X','--array','-j',','.join(parents),'-P','-n','-o',','.join(FIELDS)])
    rows=assert_closed(tasks,queue,parse_accounting(acct))
    control=[]
    for task in tasks:
        proc=subprocess.run(['scontrol','--oneliner','show','job',task],capture_output=True,text=True,timeout=30,
                            env={**os.environ,'TZ':'UTC'})
        if proc.returncode:
            # Slurm purges old closed jobs; exact accounting history remains required.
            if not is_purged_controller_record(proc, task):
                raise subprocess.CalledProcessError(proc.returncode,proc.args,proc.stdout,proc.stderr)
            control.append({'task_id':task,'controller_record_purged':True});continue
        headers=[line for line in proc.stdout.splitlines() if line.startswith('JobId=')]
        check(len(headers)==1,'Ambiguous live-controller task record')
        pairs=re.findall(r'(?:^|\s)([A-Za-z][A-Za-z0-9_]*)=([^\s]*)',headers[0].split(' SubmitLine=',1)[0])
        check(len({k for k,v in pairs})==len(pairs),'Duplicate scheduler fields')
        fields=dict(pairs)
        parent,index=task.split('_')
        check(fields.get('ArrayJobId')==parent and fields.get('ArrayTaskId')==index,'Live controller task identity differs')
        if fields.get('JobState') not in TERMINAL:raise NotReady('Live controller task is not terminal')
        control.append({k:fields.get(k) for k in ('JobId','ArrayJobId','ArrayTaskId','JobState','EndTime')})
    return rows,{'queried_utc':utc(),'squeue':queue,'sacct':acct,'controller':control}


def validate_done(home, case):
    marker=read(home/'DONE.json')
    check(marker.get('id')==case['id'] and marker.get('freeze')==EXPECTED,'Foreign DONE')
    check(set(marker.get('files',{}))==EVIDENCE,'Incomplete evidence binding')
    a=marker.get('attempt','')
    check(a==Path(a).name and a.startswith('attempt-'),'Unsafe accepted attempt')
    attempt=home/a
    for name,wanted in marker['files'].items():check(sha(attempt/name)==wanted,'Accepted evidence mismatch: '+str(attempt/name))
    launch=read(attempt/'launch.json')
    expected={**case,'runnable':True,'runtime_status':'frozen','execution_source_freeze':EXPECTED}
    check(launch.get('caseSpec')==expected and launch.get('freeze')==EXPECTED,'Accepted case does not equal registration')
    check(read(attempt/'audit.json').get('passed') is True,'Independent audit did not pass')
    return marker


def collect(mode,spec,cases,tasks,rows,submission_paths):
    ids={c['id'] for c in cases}
    started={r['JobIDRaw'] for r in rows if r['Start'] not in ('','Unknown','None')}
    numeric_tasks={n:{r['JobID'] for r in rows if r['JobIDRaw']==n} for n in started}
    roots=[];done={};accepted={};attempts=[];session_tags=set()
    for case in cases:
        home=OUT/mode/'episodes'/case['id']
        marker=validate_done(home,case);done[case['id']]=sha(home/'DONE.json');accepted[case['id']]=marker['attempt']
        roots.append(home)
        for attempt in sorted(home.glob('attempt-*')):
            check(attempt.is_dir(),'Non-directory attempt')
            tag=attempt.name[len('attempt-'):];numeric=tag.split('-')[0]
            check(numeric in started,'Attempt has no closed numeric allocation')
            if (attempt/'launch.json').exists():
                launch=read(attempt/'launch.json')
                check(launch.get('freeze')==EXPECTED and launch.get('caseSpec',{}).get('id')==case['id'],'Foreign partial attempt')
                check(str(launch.get('numeric_job_id'))==numeric and launch.get('job') in numeric_tasks[numeric],'Attempt task/numeric provenance mismatch')
            session_tags.add(tag)
            attempts.append({'case_id':case['id'],'attempt':attempt.name,'accepted':attempt.name==marker['attempt']})
    logroot=OUT/mode/'logs'
    for path in sorted(logroot.iterdir()) if logroot.exists() else []:
        if not path.is_dir() or path.name.split('-')[0] not in started:continue
        execution=path/'execution.json'
        if execution.exists():
            obj=read(execution)
            if obj.get('mode')==mode and obj.get('shard')==spec['id']:
                check(obj.get('freeze')==EXPECTED and set(obj.get('cases',[]))<=ids,'Foreign session execution')
                check(path.name.split('-')[0] in started,'Session has no captured allocation')
                session_tags.add(path.name)
            elif path.name in session_tags or path.name.split('-')[0] in started:
                raise ValueError('Numeric allocation/session ownership conflict')
        elif path.name.split('-')[0] in started:
            session_tags.add(path.name)
    for tag in sorted(session_tags):
        p=logroot/tag;check(p.is_dir(),'Missing associated session logs');roots.append(p)
    roots.append(OUT/mode/'shards'/str(spec['id']))
    for task in tasks:
        p=OUT/'slurm'/f'{task}.log';check(p.is_file(),'Missing exact task Slurm log');roots.append(p)
    roots+=submission_paths
    roots += [OUT/n for n in ('freeze.json','main_manifest.json','pilot_manifest.json','allocation_plan.json','source','source_external')]
    if mode=='main':roots.append(OUT/'pilot_certificate.json')
    return [p.relative_to(ROOT).as_posix() for p in roots],dict(case_ids=sorted(ids),accepted_done_sha256=done,
        accepted_attempts=accepted,sessions=sorted(session_tags),task_ids=sorted(tasks),numeric_job_ids=sorted(started),
        all_attempts=attempts,scheduler_rows=rows)


def safe_members(roots):
    """Reject symlink escape/cycles and credentials/models/DB before engine traversal."""
    bound=OUT.resolve()
    forbidden={'credentials','id_rsa','id_ed25519','.env','mysql','mariadb','database','databases','weights'}
    for name in roots:
        p=ROOT/name
        check(p.resolve().is_relative_to(bound),'Root escapes version storage')
        paths=[p]
        if p.is_dir():
            for base,dirs,files in os.walk(p,followlinks=False):
                for child in dirs+files:paths.append(Path(base)/child)
        for member in paths:
            check(not member.is_symlink(),'Nested symlink is not archive-authorized: '+str(member))
            rel=member.relative_to(OUT)
            check(not (set(rel.parts)&forbidden),'Forbidden member path: '+str(rel))
            check(member.suffix.lower() not in {'.safetensors','.gguf','.pt','.pth','.sqlite','.db','.pem','.key'},'Forbidden member extension')
            check(member.resolve().is_relative_to(bound),'Member escapes authorized version root')


def validate_sealed(directory):
    seals=list(Path(directory).glob('*.SEALED.json'))
    check(len(seals)==1,'Missing/ambiguous seal')
    seal=read(seals[0]);label=Path(directory).name
    check(seal['label']==label and seal['freeze']==EXPECTED,'Foreign sealed label')
    check(all(seal.get(k) is True for k in ('snapshot_only','archive_verified','closure_verified','source_unchanged')) and seal.get('study_complete') is False,'Invalid sealed completion scope')
    files=seal['files'];check(len({r['file'] for r in files})==len(files),'Duplicate seal filenames')
    for row in files:
        name=row['file'];check(name==Path(name).name and name.startswith(label+'.'),'Unsafe sealed filename')
        p=Path(directory)/name
        check(p.is_file() and not p.is_symlink() and p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],'Sealed file changed: '+name)
    check({p.name for p in Path(directory).iterdir()}=={r['file'] for r in files}|{seals[0].name},'Unlisted sealed file')
    return seal


def package(mode,shard,guard,outbox=OUTBOX,staging=STAGING):
    label=f'large-{mode}-v3-shard-{shard:03d}-{EXPECTED[:12]}'
    final=Path(outbox)/label
    if final.exists():return validate_sealed(final)
    spec,cases=registered(mode,shard)
    if not all((OUT/mode/'episodes'/c['id']/'DONE.json').exists() for c in cases):raise NotReady('Shard not fully accepted')
    guard.verify()
    if mode=='main':guard.pilot()
    # Do not contend with a pending redundant worker: it takes LOCK_EX|NB.
    tasks,ledgerpaths=submissions(mode,spec)
    scheduler(tasks)
    lock=OUT/mode/'shards'/str(shard)/'lock'
    if not lock.exists():raise NotReady('Shard lock absent')
    with lock.open('rb') as held:
        try:fcntl.flock(held,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:raise NotReady('Worker still holds shard lock')
        tasks,ledgerpaths=submissions(mode,spec)
        rows,before_scheduler=scheduler(tasks)
        roots,coverage=collect(mode,spec,cases,tasks,rows,ledgerpaths)
        safe_members(roots)
        attempt=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:10]
        stage=Path(staging)/label/attempt;stage.mkdir(parents=True)
        proof=OUT/'operations/closed-archive-proofs'/label/attempt;proof.mkdir(parents=True)
        proofrel=proof.relative_to(ROOT).as_posix()
        write(proof/'scheduler-before.json',before_scheduler)
        source=dict(schema_version=1,runtime_freeze=EXPECTED,source_sha256=guard.hashes,
            registry_sha256={n.removesuffix('.json'):sha(OUT/n) for n in ('main_manifest.json','pilot_manifest.json','allocation_plan.json')},
            archive_engine_sha256=sha(ENGINE),watcher_sha256=sha(__file__),
            watcher_source=Path(__file__).read_text(),archive_engine_source=ENGINE.read_text())
        write(proof/'source.json',source)
        roots.append(proofrel)
        engine=module(ENGINE,'closed_shard_archive_engine');engine.ROOT=ROOT;engine.DEST=stage
        # Engine independently hashes every source before/after and every decompressed tar member.
        try:
            result=engine.create(label,roots)
            guard.verify()
            tasks_after,ledger_after=submissions(mode,spec)
            check(tasks_after==tasks and ledger_after==ledgerpaths,'Submission history changed while packaging')
            after_rows,after_scheduler=scheduler(tasks)
            check(after_rows==rows,'Scheduler allocation history changed while packaging')
            safe_members(roots)
            members=json.loads(gzip.decompress((stage/(label+'.members.json.gz')).read_bytes()))
            coverage.update(schema_version=1,label=label,mode=mode,shard=shard,freeze=EXPECTED,
                roots=roots,closure_verified=True,source_members_before_sha256=digest(members),source_members_after_equal=True,
                scheduler_before=before_scheduler,scheduler_after=after_scheduler,
                snapshot_only=True,study_complete=False,all_attempt_directories_included=True,
                pilot_certificate_sha256=guard.pilot_cert if mode=='main' else None)
            write(stage/(label+'.coverage.json'),coverage);write(stage/(label+'.source.json'),source)
            seal=dict(schema_version=1,label=label,mode=mode,shard=shard,freeze=EXPECTED,
                case_ids=coverage['case_ids'],accepted_done_digest=digest(coverage['accepted_done_sha256']),
                snapshot_only=True,study_complete=False,archive_verified=True,closure_verified=True,source_unchanged=True,
                sealed_utc=utc(),files=[dict(file=p.name,bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(stage.iterdir())])
            check(not STOP,'Stop requested before sealing')
            write(stage/(label+'.SEALED.json'),seal)
            Path(outbox).mkdir(parents=True,exist_ok=True)
            check(not final.exists(),'Concurrent writer sealed label; retain this staging attempt')
            os.rename(stage,final)
            return validate_sealed(final)
        except BaseException as exc:
            if stage.exists() and not (stage/'FAILED.json').exists():
                write(stage/'FAILED.json',dict(at=utc(),error_type=type(exc).__name__,error=str(exc),raw_preserved=True))
            raise


def on_signal(signum,frame):
    global STOP
    STOP=True
    raise ArchiveInterrupted('Archive allocation ending; preserve incomplete staging')


def _main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-source-sha256',required=True)
    parser.add_argument('--mode',choices=['pilot','main','all'],default='all')
    parser.add_argument('--shard',type=int)
    parser.add_argument('--watch',action='store_true')
    parser.add_argument('--poll-seconds',type=int,default=180)
    args=parser.parse_args()
    check(args.poll_seconds>=30,'Polling interval too short')
    signal.signal(signal.SIGUSR1,on_signal);signal.signal(signal.SIGTERM,on_signal)
    OUTBOX.mkdir(parents=True,exist_ok=True);STAGING.mkdir(parents=True,exist_ok=True)
    # Only one packager; publisher uses sealed directories and never this lock.
    with (STAGING/'watcher.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        guard=SourceGuard(args.expected_source_sha256)
        targets=[(m,s) for m in ('pilot','main') if args.mode in ('all',m) for s in range(5 if m=='pilot' else 180) if args.shard is None or s==args.shard]
        check(targets,'Empty target selection')
        verified=set()
        while not STOP:
            guard.verify();pending=[]
            for mode,shard in targets:
                if STOP:break
                if (mode,shard) in verified:continue
                try:
                    seal=package(mode,shard,guard)
                    verified.add((mode,shard));print(json.dumps(dict(at=utc(),sealed=seal['label'],cases=len(seal['case_ids']))),flush=True)
                except NotReady as exc:pending.append(dict(mode=mode,shard=shard,reason=str(exc)))
                except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
                    pending.append(dict(mode=mode,shard=shard,reason='transient_scheduler_query',error=repr(exc)))
                    print(json.dumps(dict(at=utc(),mode=mode,shard=shard,deferred_scheduler_query=repr(exc))),flush=True)
                except Exception as exc:
                    # A changed accepted source is a hard hold, not a skipped shard.
                    if STOP:return 75
                    print(json.dumps(dict(at=utc(),mode=mode,shard=shard,error=repr(exc))),flush=True);raise
            print(json.dumps(dict(at=utc(),sealed=len(verified),registered=len(targets),pending=len(pending),preview=pending[:6])),flush=True)
            if len(verified)==len(targets):return 0
            if not args.watch:return 3
            for _ in range(args.poll_seconds):
                if STOP:break
                time.sleep(1)
        return 75

def main():
    # Also covers initialization, SourceGuard/pilot verification and polling.
    # package() preserves an interrupted stage; the engine's finally blocks
    # terminate and reap any active compressor/decompressor before we return.
    try:
        return _main()
    except ArchiveInterrupted:
        return 75

if __name__=='__main__':sys.exit(main())
