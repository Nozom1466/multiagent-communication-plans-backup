"""Read-only planning by default; actual submission requires submit --execute.

Cap accounting includes other running user jobs and already committed throttles
of this study's arrays. No cancellation, release, or change to another job.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import fcntl
import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

from main_run import OUT,ROOT,HERE,allocation,construct_manifest,read,write,sha,valid_done,verify_freeze,verify_pilot_certificate

PREFIX='nb32-main-v3'
ACTIVE_RUNNING={'RUNNING','COMPLETING','CONFIGURING','SUSPENDED','RESIZING','STAGE_OUT'}


def gpu_count(text,nodes=1):
    if not text or text in ('N/A','(null)','NONE'):
        return 0
    entries=re.findall(r'(?:gres/)?gpu(?::([^,:()]+))?:(\d+)',text,re.I)
    if not entries:
        if 'gpu' in text.lower():
            raise ValueError('Unrecognized GPU resource string: '+text)
        return 0
    generic=[int(n) for kind,n in entries if not kind]
    typed=sum(int(n) for kind,n in entries if kind)
    return max(generic+[typed])*max(int(nodes),1)


def scheduler_snapshot():
    user=os.getenv('USER') or getpass.getuser()
    raw=subprocess.check_output(['squeue','--user',user,'--noheader','--array','--format=%i|%j|%T|%b|%D'],text=True)
    jobs=[]
    for line in raw.splitlines():
        parts=line.strip().split('|')
        if len(parts)!=5:
            raise ValueError('Unexpected scheduler snapshot row')
        jid,name,state,gres,nodes=parts
        row=dict(id=jid,name=name,state=state,gpu=gpu_count(gres,int(nodes)))
        hit=re.fullmatch(PREFIX+r'-(pilot|main)-c(\d+)',name)
        if hit:
            array=re.fullmatch(r'(\d+)_(\d+)',jid)
            if not array:
                raise ValueError('Own active job lacks explicit array task identity: '+jid)
            row.update(own=True,mode=hit.group(1),composition_index=int(hit.group(2)),array_id=array.group(1),shard=int(array.group(2)))
        else:
            row['own']=False
        jobs.append(row)
    arrays={}
    for jid in sorted({j['array_id'] for j in jobs if j['own']}):
        text=subprocess.check_output(['scontrol','show','job',jid,'--oneliner'],text=True)
        throttle=re.search(r'\bArrayTaskThrottle=(\d+)',text)
        comment=re.search(r'\bComment=(\S+)',text)
        arrays[jid]=dict(throttle=int(throttle.group(1)) if throttle else None,
                         comment=comment.group(1) if comment else '',raw=text.strip())
    return dict(at=time.time(),jobs=jobs,arrays=arrays)


def build_plan(spec,snapshot,mode='main',cap=24,completed=None,frozen=None,diagnosis_shards=None):
    completed=set(completed or [])
    diagnosis_shards=set(diagnosis_shards or [])
    jobs=snapshot['jobs']
    active={(j['mode'],j['shard']) for j in jobs if j['own']}
    other=sum(j['gpu'] for j in jobs if not j['own'] and j['state'] in ACTIVE_RUNNING)
    committed=0
    for aid,info in snapshot['arrays'].items():
        members=[j for j in jobs if j.get('array_id')==aid]
        gpu={j['gpu'] for j in members}
        if len(gpu)!=1 or min(gpu)<=0:
            raise ValueError('Own array does not have one fixed GPU size')
        throttle=info['throttle'] or len(members)
        committed+=min(throttle,len(members))*next(iter(gpu))
        if frozen and info['comment'] and not info['comment'].endswith('/'+frozen):
            raise ValueError('Own active array has a different freeze; diagnose instead of duplicating')
    available=max(0,cap-other-committed)
    groups=defaultdict(list)
    for shard in spec[mode]:
        if shard['id'] in completed or shard['id'] in diagnosis_shards or (mode,shard['id']) in active:
            continue
        groups[shard['composition_index']].append(shard)
    order=sorted(groups,key=lambda ci:(-int(len(groups[ci][0]['models'])==4),
                len(groups[ci][0]['models']),ci))
    concurrency=dict.fromkeys(order,0)
    remaining=available
    progress=True
    while progress:
        progress=False
        for ci in order:
            k=groups[ci][0]['K']
            if remaining>=k and concurrency[ci]<len(groups[ci]):
                concurrency[ci]+=1;remaining-=k;progress=True
    arrays=[]
    for ci in order:
        limit=concurrency[ci]
        if not limit:
            continue
        ids=sorted(s['id'] for s in groups[ci]);k=groups[ci][0]['K']
        command=['sbatch','--parsable','--job-name='+PREFIX+'-'+mode+'-c'+str(ci),
                 '--chdir='+str(ROOT),'--time=04:00:00','--gres=gpu:L40S:'+str(k),
                 '--array='+','.join(map(str,ids))+'%'+str(limit),
                 '--comment='+PREFIX+'/'+mode+'/'+(frozen or 'UNFROZEN'),
                 '--output='+str(OUT/'slurm'/'%A_%a.log'),
                 str(HERE/'main_worker.sh'),mode]
        arrays.append(dict(composition_index=ci,models=groups[ci][0]['models'],K=k,shards=ids,
                           max_concurrent_tasks=limit,max_concurrent_gpus=k*limit,command=command))
    return dict(mode=mode,cap=cap,other_running_user_gpu_estimate=other,
                existing_own_committed_gpu=committed,new_available_gpu=available,
                planned_concurrent_gpu=sum(a['max_concurrent_gpus'] for a in arrays),arrays=arrays,
                completed_shards=len(completed),active_shards=sum(m==mode for m,s in active),
                diagnosis_shards=sorted(diagnosis_shards),
                unsubmitted_pending_shards=sum(len(v) for v in groups.values()),
                snapshot_at=snapshot['at'],
                limitation='Snapshot cap is not a scheduler reservation; unrelated pending jobs may start later. Existing own array throttles are reserved conservatively. Re-run planner as arrays finish; no unrelated job is modified.')


def get_plan(mode,cap=24):
    if (OUT/'allocation_plan.json').exists():
        spec=read(OUT/'allocation_plan.json')
    elif mode=='main':
        spec=allocation(construct_manifest())
    else:
        raise ValueError('Register the independent80-case pilot before planning pilot submissions')
    frozen=sha(OUT/'freeze.json') if (OUT/'freeze.json').exists() else None
    completed=[]
    if frozen:
        for shard in spec[mode]:
            if all(valid_done(OUT/mode/'episodes'/cid,frozen) for cid in shard['case_ids']):
                completed.append(shard['id'])
    diagnosis=[s['id'] for s in spec[mode] if (OUT/mode/'shards'/str(s['id'])/'diagnosis_required.json').exists()]
    plan=build_plan(spec,scheduler_snapshot(),mode,cap,completed,frozen,diagnosis)
    plan['frozen']=frozen
    plan['read_only']=True
    return plan


def submit(mode,cap,execute=False):
    if not execute:
        return get_plan(mode,cap)
    frozen=verify_freeze()
    if mode=='main':
        verify_pilot_certificate(frozen)
    directory=OUT/'submissions';directory.mkdir(parents=True,exist_ok=True)
    with (directory/'lock').open('ab') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=get_plan(mode,cap)
        if plan['frozen']!=frozen:
            raise ValueError('Source changed during submission preparation')
        (OUT/'slurm').mkdir(parents=True,exist_ok=True)
        records=[]
        path=directory/(str(time.time_ns())+'-'+uuid.uuid4().hex[:8]+'.json')
        # Entire plan already budgets all arrays together. Scheduler is rechecked
        # before each submission to detect competing submitters/other-user work.
        for item in plan['arrays']:
            current=get_plan(mode,cap)
            allowed=next((a for a in current['arrays'] if a['composition_index']==item['composition_index']),None)
            if allowed is None:
                continue
            command=allowed['command']
            before=time.time()
            result=subprocess.run(command,text=True,capture_output=True)
            record=dict(**allowed,submitted_at=before,returncode=result.returncode,
                        stdout=result.stdout.strip(),stderr=result.stderr.strip(),freeze=frozen,mode=mode)
            records.append(record)
            write(path,dict(records=records,cap=cap,mode=mode))
            if result.returncode:
                raise RuntimeError('Submission failed; already submitted arrays retained: '+result.stderr)
        return dict(read_only=False,records=records)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('plan','submit'),nargs='?',default='plan')
    parser.add_argument('--mode',choices=('pilot','main'),default='main')
    parser.add_argument('--cap',type=int,default=24)
    parser.add_argument('--execute',action='store_true',help='Actually sbatch after all freeze/pilot gates; never default')
    args=parser.parse_args()
    if args.cap<1: parser.error('--cap must be positive')
    if args.execute and args.command!='submit': parser.error('--execute requires submit')
    result=submit(args.mode,args.cap,args.command=='submit' and args.execute)
    print(json.dumps(result,ensure_ascii=False,indent=2))
