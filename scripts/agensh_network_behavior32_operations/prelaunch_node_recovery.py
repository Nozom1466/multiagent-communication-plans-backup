"""Preserve ten explained prelaunch node failures; release only after explicit review."""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import types
import uuid

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/agensh/network_behavior32/main-v3'
GROUP=Path('/data/group_data/cx_group/tianshim/network_behavior32_recovery')
SHARDS=(51,52,53,54,55,56,170,171,172,173)
NODE='babel-v9-28'
FREEZE='9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
RAW_PATH=Path(__file__).with_name('closed_shard_archive.py')
RAW_SHA='e7eac37559722872876694b389940dc4b247a19857216bf38157370205d0f36a'

def need(ok,message):
    if not ok:raise ValueError(message)
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def read(path):return json.loads(Path(path).read_text())
def write(path,value):
    with Path(path).open('x') as f:
        json.dump(value,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def utc():return dt.datetime.now(dt.timezone.utc).isoformat()
def load_raw():
    # Capture exact reviewed bytes before executing helper definitions.
    code=RAW_PATH.read_bytes()
    need(hashlib.sha256(code).hexdigest()==RAW_SHA,'Reviewed archive helper differs')
    m=types.ModuleType('prelaunch_recovery_raw');m.__file__=str(RAW_PATH)
    sys.modules[m.__name__]=m;exec(compile(code,str(RAW_PATH),'exec'),m.__dict__)
    m.recovery_source_bytes=code
    return m

def source_check():
    need(sha(OUT/'freeze.json')==FREEZE,'Runtime freeze differs')
    frozen=read(OUT/'freeze.json');rows=[]
    for name,wanted in frozen['files'].items():
        current=sha(ROOT/name);copy=sha(OUT/'source'/name)
        need(current==copy==wanted,'Frozen/current source changed: '+name)
        rows.append(dict(path=name,sha256=wanted,current_and_frozen_match=True))
    for path,wanted in frozen['metric_runtime_sources'].items():need(sha(path)==wanted,'Installed metric source changed')
    return rows

def exact_locks(stack):
    # Same global lock as the unchanged controller; never invert lock order.
    parent=stack.enter_context((OUT/'submissions/lock').open('r+b'))
    fcntl.flock(parent,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for sid in SHARDS:
        stream=stack.enter_context((OUT/'main/shards'/str(sid)/'lock').open('r+b'))
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)

def no_cases(item):
    for cid in item['case_ids']:
        need(not (OUT/'main/episodes'/cid).exists(),'Case home now exists; refuse prelaunch recovery: '+cid)

def validate_node_state(text):
    fields={}
    for key in ('NodeName','State','Reason'):
        values=re.findall(r'(?:^|\s)'+key+r'=([^\s]+)',text)
        need(len(values)==1,'Ambiguous node metadata: '+key);fields[key]=values[0]
    need(fields['NodeName']==NODE and 'DRAIN' in fields['State'].split('+') and fields['Reason']=='GPU:count_mismatch','Expected administrator GPU drain is not present')
    return fields

def node_state():
    command=['scontrol','show','node',NODE,'--oneliner']
    result=subprocess.run(command,capture_output=True,text=True,check=True,env={**os.environ,'TZ':'UTC'})
    fields=validate_node_state(result.stdout)
    return dict(at=utc(),command=command,stdout=result.stdout,stderr=result.stderr,fields=fields)

def snapshot(raw):
    plan=read(OUT/'allocation_plan.json')['main'];items={x['id']:x for x in plan};targets=[];roots=set();tasks={}
    for sid in SHARDS:
        item=items[sid];no_cases(item);home=OUT/'main/shards'/str(sid);diagnosis=read(home/'diagnosis_required.json')
        need(diagnosis.get('mode')=='main' and diagnosis.get('shard')==sid and diagnosis.get('automatic_retry') is False,'Unexpected diagnosis identity')
        owned,ledgers=raw.submissions('main',item)
        need(len(owned)==1,'Multiple submission histories need new diagnosis')
        tasks.update(owned);roots.add(home);roots.update(ledgers)
        recoveries=list(home.glob('recovery-*.json'));need(len(recoveries)==1 and read(recoveries[0])==[],'Recovery already involved scientific attempts')
        tag=recoveries[0].stem.removeprefix('recovery-');numeric=tag.split('-')[0]
        target=dict(shard=sid,case_ids=item['case_ids'],models=item['models'],K=item['K'],task_id=next(iter(owned)),numeric_job_id=numeric,
            diagnosis_sha256=sha(home/'diagnosis_required.json'),diagnosis=diagnosis,session_tag=tag,case_homes=0,attempts=0,done=0)
        roots.add(OUT/'slurm'/(target['task_id']+'.log'));targets.append(target)
    rows,accounting=raw.scheduler(tasks)
    need(len(rows)==len(SHARDS),'Unexpected allocation/retry history')
    for t in targets:
        hits=[r for r in rows if r['JobID']==t['task_id']]
        need(len(hits)==1 and hits[0]['JobIDRaw']==t['numeric_job_id'] and hits[0]['NodeList']==NODE and hits[0]['State']=='FAILED' and hits[0]['ExitCode']=='1:0','Failure ownership/state differs')
        log=(OUT/'slurm'/(t['task_id']+'.log')).read_text();session=OUT/'main/logs'/t['session_tag']
        if t['diagnosis']['error']=="ValueError('Requires exactly one L40S per present family')":
            need('Unable to determine the device handle for GPU0:' in log and 'Unknown Error' in log,'Missing NVML failure evidence')
            need(not session.exists(),'Inventory failure unexpectedly has a serving session')
            t['failure_class']='prelaunch_nvml_device_handle'
        else:
            need(t['shard'] in (53,54,55,56) and "RuntimeError('qwen vLLM exited with 1," in t['diagnosis']['error'],'Unexplained failure type')
            execution=read(session/'execution.json');services=read(session/'models/services.json')
            need(execution['shard']==t['shard'] and execution['mode']=='main' and execution['host']==NODE and execution['freeze']==FREEZE and execution['cases']==t['case_ids'] and execution['models']==t['models'],'Foreign service execution')
            need(not (session/'ready.json').exists(),'Service reached ready; prelaunch classification invalid')
            need(services['host']==NODE and str(services['job'])==t['numeric_job_id'] and set(services['models'])==set(t['models']),'Foreign serving plan')
            for model in t['models']:
                text=(session/'models'/(model+'.log')).read_text()
                need('CUDA unknown error' in text and 'torch._C._cuda_init()' in text,'Missing CUDA initialization evidence')
            t['failure_class']='prelaunch_cuda_initialization';roots.add(session)
    node=node_state()
    roots.update(OUT/x for x in ('freeze.json','allocation_plan.json','main_manifest.json','pilot_manifest.json'))
    return dict(targets=targets,tasks=tasks,scheduler_rows=rows,scheduler=accounting,node=node,roots=sorted(p.relative_to(ROOT).as_posix() for p in roots))

def inventory(roots):
    result=[]
    for name in roots:
        p=ROOT/name;need(p.exists() and p.resolve().is_relative_to(OUT.resolve()),'Unsafe/missing evidence root')
        files=[p] if p.is_file() else sorted(p.rglob('*'))
        for f in files:
            need(not f.is_symlink(),'Nested evidence symlink forbidden')
            if f.is_dir():continue
            need(f.is_file(),'Nonregular evidence member')
            result.append(dict(path=f.relative_to(ROOT).as_posix(),bytes=f.stat().st_size,sha256=sha(f)))
    need(len({r['path'] for r in result})==len(result),'Overlapping evidence roots')
    return sorted(result,key=lambda r:r['path'])

def prepare(out):
    out=Path(out).absolute();need(out.parent.resolve()==GROUP.resolve() and not out.exists(),'Use a new direct child of recovery group storage')
    own=sha(__file__);raw=load_raw()
    with ExitStack() as stack:
        exact_locks(stack);sources=source_check();before=snapshot(raw);members=inventory(before['roots'])
        out.mkdir(parents=True)
        try:
            for row in members:
                target=out/'copies'/row['path'];target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(ROOT/row['path'],target);need(sha(target)==row['sha256'],'Evidence copy changed')
            implementation=out/'implementation';implementation.mkdir();shutil.copy2(__file__,implementation/Path(__file__).name)
            (implementation/'closed_shard_archive-reviewed-e7eac375.py').write_bytes(raw.recovery_source_bytes)
            write(out/'source-comparison.json',dict(freeze=FREEZE,files=sources,source_count=len(sources),metrics_match=True))
            write(out/'scheduler-before.json',before['scheduler']);write(out/'node-before.json',before['node'])
            after=snapshot(raw);need(after['targets']==before['targets'] and after['tasks']==before['tasks'] and after['scheduler_rows']==before['scheduler_rows'],'Recovery scope changed during evidence capture')
            need(inventory(before['roots'])==members and sha(__file__)==own,'Evidence or helper changed during copy')
            write(out/'scheduler-after.json',after['scheduler']);write(out/'node-after.json',after['node'])
            proof=dict(schema_version=1,purpose='preserved_prelaunch_bad_node_failures_review_required',at=utc(),freeze=FREEZE,node=NODE,shards=list(SHARDS),
                source_sha256=own,raw_helper_sha256=RAW_SHA,targets=before['targets'],tasks=before['tasks'],scheduler_rows=before['scheduler_rows'],roots=before['roots'],source_inventory=members,
                markers_moved=False,science_modified=False,jobs_modified=False,registered_cases=sum(len(t['case_ids']) for t in before['targets']),resolution_directory=str(out.with_name(out.name+'-resolution')))
            write(out/'recovery-proof.json',proof)
            files=[dict(path=p.relative_to(out).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(out.rglob('*')) if p.is_file()]
            write(out/'SEALED.json',dict(schema_version=1,created_at=utc(),files=files,proof_sha256=sha(out/'recovery-proof.json'),immutable=True,markers_moved=False))
            return dict(proof=str(out),proof_sha256=sha(out/'recovery-proof.json'),seal_sha256=sha(out/'SEALED.json'),members=len(members),bytes=sum(x['bytes'] for x in members),shards=list(SHARDS),cases=proof['registered_cases'],markers_moved=False)
        except BaseException as exc:
            write(out/'PREPARATION_FAILED.json',dict(at=utc(),error=repr(exc),markers_moved=False));raise

def verify_proof(out,expected):
    out=Path(out).absolute();need(out.parent.resolve()==GROUP.resolve() and not out.is_symlink(),'Foreign proof directory')
    seal=read(out/'SEALED.json');need(seal.get('immutable') is True and seal.get('markers_moved') is False,'Invalid evidence seal')
    need(sha(out/'recovery-proof.json')==expected==seal['proof_sha256'],'Unexpected reviewed proof hash')
    proof=read(out/'recovery-proof.json');need(proof['freeze']==FREEZE and proof['shards']==list(SHARDS) and proof['source_sha256']==sha(__file__) and proof['raw_helper_sha256']==RAW_SHA,'Foreign proof/source scope')
    names=set()
    for row in seal['files']:
        rel=Path(row['path']);need(not rel.is_absolute() and '..' not in rel.parts and row['path'] not in names,'Unsafe/duplicate preserved evidence')
        names.add(row['path']);p=out/rel
        need(p.is_file() and not p.is_symlink() and p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],'Preserved evidence changed')
    need({p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file()}==names|{'SEALED.json'},'Unsealed extra proof files')
    return proof

def release(out,expected_proof,expected_source):
    need(expected_source==sha(__file__),'Explicit reviewed recovery source hash required')
    proof=verify_proof(out,expected_proof);raw=load_raw();resolution=Path(proof['resolution_directory'])
    need(resolution==Path(out).absolute().with_name(Path(out).name+'-resolution') and not resolution.exists(),'Resolution already exists; preserve and diagnose before another invocation')
    with ExitStack() as stack:
        exact_locks(stack);source_check();now=snapshot(raw)
        need(now['targets']==proof['targets'] and now['tasks']==proof['tasks'] and now['scheduler_rows']==proof['scheduler_rows'],'Reviewed failure scope changed')
        need(inventory(proof['roots'])==proof['source_inventory'],'Live closed evidence differs from reviewed copies')
        need(sha(__file__)==expected_source,'Recovery helper changed before release')
        resolution.mkdir()
        intent=dict(at=utc(),proof=str(Path(out).absolute()),proof_sha256=expected_proof,source_sha256=expected_source,freeze=FREEZE,
                    authorized_shards=list(SHARDS),action='move_only_explained_diagnosis_markers',scheduler=now['scheduler'],node=now['node'],no_jobs_submitted=True,no_scientific_change=True)
        write(resolution/'INTENT.json',intent);moved=[]
        try:
            for target in proof['targets']:
                sid=target['shard'];source=OUT/'main/shards'/str(sid)/'diagnosis_required.json';dest=resolution/f'shard-{sid}-diagnosis_required.json'
                need(not dest.exists() and sha(source)==target['diagnosis_sha256'],'Diagnosis changed immediately before move')
                os.rename(source,dest);need(sha(dest)==target['diagnosis_sha256'],'Moved diagnosis bytes differ')
                moved.append(dict(shard=sid,path=dest.name,sha256=target['diagnosis_sha256']))
            write(resolution/'DONE.json',dict(at=utc(),proof_sha256=expected_proof,moved=moved,science_modified=False,jobs_modified=False,
                next_action='Unchanged existing controller may submit these exact registered shards; all failed metadata/logs preserved.'))
            return dict(resolution=str(resolution),released_shards=[x['shard'] for x in moved],markers_moved=len(moved),jobs_modified=False,science_modified=False)
        except BaseException as exc:
            write(resolution/'FAILED_PRESERVED.json',dict(at=utc(),error=repr(exc),moved=moved));raise

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    prep=sub.add_parser('prepare');prep.add_argument('--out',type=Path,required=True)
    run=sub.add_parser('release');run.add_argument('--proof',type=Path,required=True);run.add_argument('--expected-proof-sha256',required=True);run.add_argument('--expected-source-sha256',required=True);run.add_argument('--execute',action='store_true')
    args=p.parse_args()
    if args.command=='prepare':result=prepare(args.out)
    else:
        need(args.execute,'Release requires explicit --execute after review')
        result=release(args.proof,args.expected_proof_sha256,args.expected_source_sha256)
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
