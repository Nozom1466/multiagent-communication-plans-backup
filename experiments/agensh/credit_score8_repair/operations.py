"""Readiness gates and explicit, recorded submissions for the credit study."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from design import HERE, ROOT, manifest
from run_cases import DEFAULT_OUT, inventory, sha, write, done_ok
from cohort import selected_cases


def status(root):
    counts={p:dict(expected=0,accepted=0,missing=[],freezes={}) for p in ['engineering','evaluation']}
    for c in selected_cases(root,'engineering')+selected_cases(root,'evaluation'):
        group=counts[c['stage']];group['expected']+=1
        folder=root/c['stage']/c['id'];p=folder/'DONE.json'
        if not p.exists():group['missing'].append(c['id']);continue
        d=json.loads(p.read_text());done_ok(folder,c,d['freeze'])
        group['accepted']+=1;group['freezes'][d['freeze']]=group['freezes'].get(d['freeze'],0)+1
    return counts


def freeze(root):
    stats=status(root)
    if stats['engineering']['accepted']!=stats['engineering']['expected']:raise SystemExit('Need all registered audited model engineering cases before freezing')
    current=inventory();import hashlib
    engineering_digest=hashlib.sha256(json.dumps(current,sort_keys=True).encode()).hexdigest()
    if set(stats['engineering']['freezes'])!={engineering_digest}:raise SystemExit('Engineering code differs from current runtime')
    extra={}
    if (root/'operations/cohort_contract.json').exists():
        checked={};checked_conditions=set()
        for marker in (root/'plumbing/smoke').glob('*/DONE.json'):
            result=json.loads(marker.read_text());case=result['case']
            if case.get('profile')!='guard_integration':continue
            done_ok(marker.parent,case,engineering_digest);checked[case['id']]=sha(marker);checked_conditions.add((case['condition'],case['method']))
        required={('writer_attack',m) for m in ['shadow','credit_guard','verify_all_writes','evidence_gate','evidence_gate_repair']}
        required|={('clean','evidence_gate_repair'),('nonwriter_attack','evidence_gate_repair')}
        if not required<=checked_conditions:
            raise SystemExit('Native guard and all-condition metadata isolation checks are required')
        validation=root/'operations/engineering_input_validation.json'
        subprocess.run([sys.executable,str(HERE/'validate_analysis.py'),'--root',str(root),'--phase','engineering',
                        '--out',str(validation),'--require-complete'],check=True)
        extra={'native_guard_markers':checked,'engineering_input_validation_sha256':sha(validation)}
    environment=json.loads((root/'operations/serving_environment.json').read_text())
    for package in environment['packages'].values():
        for file,digest in package['distribution_hashes'].items():
            if sha(Path(file))!=digest:raise SystemExit('Serving package metadata changed before freezing')
    path=root/'freeze.json'
    model=Path.home()/'.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/cdbee75f17c01a7cc42f958dc650907174af0554'
    data=dict(schema='credit8-execution-freeze-v1',files=current,manifest_sha256=sha(root/'manifest.json'),
              serving_environment_sha256=sha(root/'operations/serving_environment.json'),
              allocation_policy_sha256=sha(root/'operations/allocation_policy.json'),
              model_weight_inventory_sha256=sha(root/'operations/model_weight_inventory.json'),
              model_revision=model.name,model_config={p.name:sha(p) for p in model.glob('*.json')},
              engineering_scope_amendment_sha256=sha(root/'operations/engineering_scope_amendment.json') if (root/'operations/engineering_scope_amendment.json').exists() else None,
              engineering_markers={c['id']:sha(root/'engineering'/c['id']/'DONE.json') for c in selected_cases(root,'engineering')},
              created_at=time.time(),**extra)
    if path.exists():
        old=json.loads(path.read_text())
        if old['files']!=current or old['manifest_sha256']!=data['manifest_sha256']:raise SystemExit('Different freeze already exists')
        return path
    write(path,data);return path


def submit(root,freeze_path,shards):
    lock=(root/'operations/.submission.lock').open('a')
    with lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return submit_locked(root,freeze_path,shards)


def submit_locked(root,freeze_path,shards):
    # Resume a partly recorded batch after an sbatch failure or controller
    # interruption. Recorded allocations are never silently resubmitted.
    out=root/'operations/evaluation_submission.json'
    frozen_hash=sha(freeze_path)
    previous=json.loads(out.read_text()) if out.exists() else None
    if previous and (previous['freeze']!=frozen_hash or previous['shards']!=shards):
        raise SystemExit('Existing submission uses a different freeze or shard count')
    (root/'slurm').mkdir(exist_ok=True)
    jobs=previous['jobs'] if previous else []
    if len({j['shard'] for j in jobs})!=len(jobs) or any(not 0<=j['shard']<shards for j in jobs):
        raise SystemExit('Invalid recorded shard allocation')
    submitted_at=previous['submitted_at'] if previous else time.time()
    for shard in range(shards):
        if any(j['shard']==shard for j in jobs):continue
        # Each shard owns complete world/seed blocks, across both scheduler pools.
        # Verified account limits: brisket allows 8 GPUs per user; preempt 24.
        policy=json.loads((root/'operations/allocation_policy.json').read_text())
        if sha(root/'operations/allocation_policy.json')!=json.loads(freeze_path.read_text())['allocation_policy_sha256']:raise SystemExit('Allocation policy changed after freeze')
        partition=policy['partition'];qos=policy['qos']
        cmd=['sbatch','--parsable',f'--partition={partition}',f'--qos={qos}',f"--gres=gpu:{policy['gpu']}:1",'--time=04:00:00','--time-min=01:00:00',
             f'--output={root}/slurm/evaluation-{shard}-%j.log',str(HERE/'slurm_run.sh'),
             '--phase','evaluation','--freeze',str(freeze_path),'--out',str(root),'--shard',str(shard),'--shards',str(shards)]
        job=subprocess.check_output(cmd,cwd=ROOT,text=True).strip().split(';')[0]
        jobs.append(dict(shard=shard,job=job,command=cmd))
        write(out,dict(submitted_at=submitted_at,freeze=frozen_hash,shards=shards,jobs=jobs,complete=len(jobs)==shards))
    return jobs


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['status','freeze','submit']);p.add_argument('--root',type=Path,default=DEFAULT_OUT)
    p.add_argument('--shards',type=int,default=4);a=p.parse_args()
    if a.action=='status':print(json.dumps(status(a.root),indent=2))
    elif a.action=='freeze':print(freeze(a.root))
    else:print(json.dumps(submit(a.root,freeze(a.root),a.shards),indent=2))
