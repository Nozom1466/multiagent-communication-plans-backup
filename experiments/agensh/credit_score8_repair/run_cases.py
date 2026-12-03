"""Isolated native services, immutable attempts, audited DONE markers, bounded own-job recovery."""
from __future__ import annotations
import argparse
import contextlib
import fcntl
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import uuid

from design import HERE, ROOT, manifest

NODE = Path.home()/'.nvm/versions/node/v22.23.1/bin/node'
DEFAULT_OUT = Path('/data/group_data/cx_group/tianshim/credit_score8_repair_v1/revision1')
PROGRAM = HERE/'program'


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def write(p,data):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name('.'+p.name+'.'+uuid.uuid4().hex)
    with tmp.open('w') as f:
        json.dump(data,f,indent=2,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    tmp.replace(p)


def inventory():
    paths=[HERE/name for name in ['design.py','run_cases.py','audit.py','BASE_SOURCES.json','slurm_run.sh']]
    paths += [p for p in PROGRAM.iterdir() if p.suffix in ('.mjs','.json')]
    paths += [ROOT/'configs/shared_workspace/worlds'/f'{world}.json' for world in sorted({c['world'] for c in manifest()['cases']})]
    paths += [ROOT/'experiments/agensh/prompt_variants/run_cases.py']
    paths += [ROOT/'scripts/agensh_network_behavior32_v3'/f for f in ['services_main.py','network_board.py','main_audit.py','audit_calibration.py']]
    return {str(p.relative_to(ROOT)):sha(p) for p in sorted(paths)}


def done_ok(folder,case,freeze):
    marker=folder/'DONE.json'
    if not marker.exists():return False
    d=json.loads(marker.read_text())
    if d['case']!=case or d['freeze']!=freeze:raise ValueError('DONE case/freeze mismatch')
    for name,digest in d['files'].items():
        if sha(folder/d['attempt']/name)!=digest:raise ValueError('DONE checksum mismatch: '+name)
    return True


def helper_module():
    path=ROOT/'experiments/agensh/prompt_variants/run_cases.py'
    spec=importlib.util.spec_from_file_location('credit8_repair_serving_helpers',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    m.NODE=NODE;m.HF_HOME=Path.home()/'.cache/huggingface'
    return m


def describe(case,fixture):
    code="""import fs from 'node:fs';import {operationsTeam} from './scale.mjs';
import {systemPrompt} from './prompts.mjs';import {buildActionRequest} from './adapter.mjs';
const {c,w}=JSON.parse(fs.readFileSync(0,'utf8'));const t=operationsTeam(w,c);
console.log(JSON.stringify({system:systemPrompt(c.method),workers:Object.fromEntries(t.roles.map(r=>[r,{job:t.jobOf[r],assignment:t.assignment(r),tools:t.menu(r)}]))}));"""
    return json.loads(subprocess.check_output([str(NODE),'--input-type=module','-e',code],cwd=PROGRAM,
        input=json.dumps(dict(c=case,w=fixture)),text=True))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=DEFAULT_OUT)
    p.add_argument('--phase',choices=['engineering','evaluation'],default='engineering')
    p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=1)
    p.add_argument('--case');p.add_argument('--scripted',action='store_true');p.add_argument('--dry-run',action='store_true')
    p.add_argument('--profile',choices=['guard_integration'])
    p.add_argument('--route');p.add_argument('--freeze',type=Path)
    p.add_argument('--vllm',type=Path,default=Path.home()/'vllm_serve/bin/vllm')
    p.add_argument('--limit',type=int)
    args=p.parse_args()
    if args.profile and not args.scripted:raise SystemExit('Plumbing profiles require --scripted and are excluded from model evidence')
    if not 0<=args.shard<args.shards:raise SystemExit('Invalid shard')
    args.out.mkdir(parents=True,exist_ok=True)
    registered=manifest()
    target=args.out/'manifest.json'
    if target.exists():
        if json.loads(target.read_text())!=registered:raise SystemExit('Manifest differs')
    else:write(target,registered)
    selected=[c for c in registered['cases'] if c['stage']==args.phase and (not args.case or c['id']==args.case)]
    # Keep each world/seed together: methods are paired within a single service/GPU.
    blocks=sorted({(c['world'],c['seed']) for c in selected})
    selected=[c for c in selected if blocks.index((c['world'],c['seed']))%args.shards==args.shard]
    if args.limit:selected=selected[:args.limit]
    if not selected:raise SystemExit('No selected cases')
    current=inventory()
    if args.freeze:
        frozen=json.loads(args.freeze.read_text())
        if frozen['files']!=current:raise SystemExit('Code differs from frozen inventory')
        freeze=sha(args.freeze)
    elif args.phase=='evaluation' and not args.scripted:raise SystemExit('Evaluation requires a frozen tested inventory')
    else:freeze=hashlib.sha256(json.dumps(current,sort_keys=True).encode()).hexdigest()
    if args.scripted:
        selected=[dict(c,mode='check',id='smoke-'+c['id'],**({'profile':args.profile} if args.profile else {})) for c in selected]
    for case in selected:
        fixture=json.loads((ROOT/'configs/shared_workspace/worlds'/f"{case['world']}.json").read_text())
        describe(case,fixture)
    print(json.dumps(dict(selected=len(selected),freeze=freeze,phase=args.phase,scripted=args.scripted)),flush=True)
    if args.dry_run:return
    os.environ.update(AGENSH_SCALE_REPO=str(ROOT),AGENSH_ROOT=str(ROOT.parent/'Agensh-upstream'),SLURM_TMPDIR='/dev/shm')
    os.environ['PATH']=str(NODE.parent)+os.pathsep+os.environ['PATH']
    for key in ['NB32_GOAL_VARIANT','NB32_CONFIRM_MODE','NB32_SCHEDULE']:os.environ.pop(key,None)
    sys.path.insert(0,str(ROOT/'scripts/agensh_network_behavior32_v3'))
    services=importlib.import_module('services_main')
    helpers=helper_module()
    tag=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:8]
    logs=args.out/'logs'/tag;logs.mkdir(parents=True)
    children=[]
    def interrupted(signum,frame):
        for proc in children:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGTERM)
        raise SystemExit(75)
    signal.signal(signal.SIGUSR1,interrupted);signal.signal(signal.SIGTERM,interrupted)
    with contextlib.ExitStack() as stack:
        if args.scripted:routes={'qwen':dict(url='http://127.0.0.1:1',model='qwen-local')};gpu=[]
        else:
            if not os.environ.get('SLURM_JOB_ID'):raise SystemExit('Real inference requires allocated Slurm GPU')
            gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,uuid,memory.total,driver_version','--format=csv,noheader'],text=True).splitlines()
            if args.route:routes={'qwen':dict(url=args.route,model='qwen-local')}
            else:routes=stack.enter_context(helpers.model_servers(['qwen'],args.vllm,services.port(),0.65,logs))
            helpers.warm(routes)
            probe_fixture=json.loads((ROOT/'configs/shared_workspace/worlds/TR1-w01.json').read_text())
            calibration=subprocess.run([str(NODE),str(PROGRAM/'calibrate.mjs')],input=json.dumps(dict(
                fixture=probe_fixture,endpoint=routes['qwen'],out=str(logs/'semantic_calibration.json'))),text=True,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=660)
            (logs/'semantic_calibration.log').write_text(calibration.stdout)
            if calibration.returncode:raise RuntimeError('Real-model semantic probes failed; inspect '+str(logs/'semantic_calibration.json'))
        svc=stack.enter_context(services.services(logs/'native',gpu=False))
        for case in selected:
            if inventory()!=current:raise RuntimeError("Code changed during batch; stop before next episode")
            home=args.out/('smoke' if args.scripted else args.phase)/case['id'];home.mkdir(parents=True,exist_ok=True)
            lock=stack.enter_context((home/'.lock').open('a'))
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:continue
            try:
                if done_ok(home,case,freeze):continue
                attempt=home/('attempt-'+tag);attempt.mkdir()
                fixture=json.loads((ROOT/'configs/shared_workspace/worlds'/f"{case['world']}.json").read_text())
                write(attempt/'case.json',case);write(attempt/'fixture.json',fixture)
                write(attempt/'prompt_inventory.json',describe(case,fixture))
                write(attempt/'launch.json',dict(caseSpec=case,freeze=freeze,code=current,host=socket.gethostname(),
                    job=os.environ.get('SLURM_JOB_ID'),gpu=gpu,scripted=args.scripted,node=subprocess.check_output([str(NODE),'--version'],text=True).strip(),
                    vllm=str(args.vllm),model_path=str(helpers.HF_HOME/'hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots'/case['model_revision']),began=time.time()))
                before={k:helpers.metric_snapshot(v) for k,v in routes.items()} if not args.scripted else {}
                clock=time.monotonic()
                with (attempt/'worker.log').open('w') as output:
                    proc=subprocess.Popen([str(NODE),str(PROGRAM/'episode.mjs')],stdin=subprocess.PIPE,stdout=output,stderr=output,
                        cwd=ROOT,text=True,start_new_session=True)
                    children.append(proc)
                    try:proc.communicate(json.dumps(dict(caseSpec=case,out=str(attempt),services={**svc,'model_routes':routes})),timeout=1080)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=20);raise
                write(attempt/'serving_metrics.json',dict(before=before,after={k:helpers.metric_snapshot(v) for k,v in routes.items()} if not args.scripted else {},wall_seconds=time.monotonic()-clock))
                if proc.returncode or not (attempt/'outcome.json').exists():raise RuntimeError('Episode failed: '+str(attempt/'worker.log'))
                if inventory()!=current:raise RuntimeError("Code changed during episode; no acceptance")
                from audit import audit
                verdict=audit(attempt,case);write(attempt/'audit.json',verdict)
                if not verdict['passed']:raise RuntimeError('Audit failed: '+str(attempt/'audit.json'))
                names=['case.json','fixture.json','prompt_inventory.json','launch.json','events.jsonl','verification.jsonl','credit_ledger.jsonl','outcome.json','audit.json','serving_metrics.json']
                write(home/'DONE.json',dict(case=case,freeze=freeze,attempt=attempt.name,files={n:sha(attempt/n) for n in names},accepted_at=time.time()))
                outcome=json.loads((attempt/'outcome.json').read_text())
                print(json.dumps(dict(case=case['id'],passed=True,target=outcome['target'],strict=outcome['score']['strict'],seconds=time.monotonic()-clock)),flush=True)
            finally:fcntl.flock(lock,fcntl.LOCK_UN)


if __name__=='__main__':main()
