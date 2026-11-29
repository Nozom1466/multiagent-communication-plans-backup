"""Independent formal/pilot runner; no action occurs on import.

DRAFT until the main auditor, independent 80-case pilot, and source freeze pass.
prepare is an explicit write stage; plan/allocation helpers are read-only.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import deepcopy
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

from main_design import ROOT, HERE, MODELS, RUNTIME, construct_manifest, rank
from calibrate import canonical, immutable, read, sha, write, load, verify_model_certificate, verify_native_dependencies

OUT = ROOT / 'results/agensh/network_behavior32/main-v3'
DOC = ROOT / 'experiments/agensh/network_behavior32'
PROGRAM = HERE / 'main_program'
NODE = str(Path.home()/'.nvm/versions/node/v22.23.1/bin/node')
BOARD_PYTHON = ROOT/'results/agensh/runtime/board-env/bin/python'
EVIDENCE = {'events.jsonl','outcome.json','fixture.json','launch.json','audit.json','serving_metrics.json'}
MODES = ('pilot','main')


class SchedulerInterruption(BaseException):
    pass


def _interrupt(signum, frame):
    raise SchedulerInterruption('Slurm advance signal; preserve partial trace and requeue')


def _hash(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def job_identifier():
    if os.getenv('SLURM_ARRAY_JOB_ID') and os.getenv('SLURM_ARRAY_TASK_ID'):
        return os.environ['SLURM_ARRAY_JOB_ID']+'_'+os.environ['SLURM_ARRAY_TASK_ID']
    return os.getenv('SLURM_JOB_ID')


def allocation(main_manifest, pilot_manifest=None):
    """180 fixed-composition shards, four complete paired blocks per shard."""
    groups=defaultdict(lambda:defaultdict(list))
    for case in main_manifest['cases']:
        groups[tuple(case['models'])][(case['base_id'],case['replicate'])].append(case)
    compositions=sorted(groups,key=lambda m:(len(m),tuple(MODELS.index(x) for x in m)))
    shards=[]
    for ci,models in enumerate(compositions):
        blocks=groups[models]
        if len(blocks)!=48:
            raise ValueError('Each composition needs48 complete base/repetition blocks')
        keys=sorted(blocks,key=lambda key:rank('main-v1-shard-block',*key))
        for chunk in range(12):
            selected=[]
            for key in keys[chunk*4:(chunk+1)*4]:
                arms=sorted(blocks[key],key=lambda c:rank('main-v1-arm-order',*key,c['id']))
                if len(arms) not in (16,19):
                    raise ValueError('Paired block lacks main/probe/defense arms')
                selected.append(dict(id=arms[0]['sampling_pair_id'],base_id=key[0],replicate=key[1],
                                     case_ids=[c['id'] for c in arms]))
            shards.append(dict(id=ci*12+chunk,composition_index=ci,models=list(models),K=len(models),
                               blocks=selected,case_ids=[cid for b in selected for cid in b['case_ids']],
                               reserved_hours=4))
    ids=[cid for s in shards for cid in s['case_ids']]
    assert len(shards)==180 and len(ids)==len(set(ids))==12060
    assert set(ids)=={c['id'] for c in main_manifest['cases']}
    assert Counter(tuple(s['models']) for s in shards)==dict.fromkeys(compositions,12)
    assert all(sum(len(s['case_ids']) for s in shards if tuple(s['models'])==m)==804 for m in compositions)
    pilots=[]
    if pilot_manifest is not None:
        _validate_pilot_shape(pilot_manifest)
        grouped=defaultdict(list)
        for case in pilot_manifest['cases']:
            grouped[tuple(case['models'])].append(case)
        for index,models in enumerate(sorted(grouped,key=lambda m:(len(m),tuple(MODELS.index(x) for x in m)))):
            cases=sorted(grouped[models],key=lambda c:rank('main-v1-pilot-order',c['id']))
            pilots.append(dict(id=index,composition_index=index,models=list(models),K=len(models),
                               case_ids=[c['id'] for c in cases],reserved_hours=4))
    return dict(schema_version=1,main=shards,pilot=pilots,
                resource_estimate=dict(main_first_reservation_gpu_hours=sum(s['K']*4 for s in shards),
                    pilot_first_reservation_gpu_hours=sum(s['K']*4 for s in pilots),
                    expected_main_gpu_hours_unmeasured=[900,1100],
                    expectation_status='planning assumption only; replace with80-pilot elapsed/queue measurements',
                    full900second_main_episode_gpu_hours=6432,
                    warning='1536GPUh is the first180 four-hour reservations, not a bound after requeues/startup;900s in every episode implies6432GPUh before overhead.'))


def _validate_pilot_shape(spec):
    cases=spec['cases']
    wanted={(m,) for m in MODELS}|{MODELS}
    if len(cases)!=80 or len({c['id'] for c in cases})!=80:
        raise ValueError('The independent main-schema pilot must contain80 unique cases')
    worlds={c['world'] for c in cases}
    if len(worlds)!=2 or {tuple(c['models']) for c in cases}!=wanted:
        raise ValueError('Pilot requires two registered worlds and four pure plus K4 compositions')
    cells=Counter((c['world'],tuple(c['models']),c['defense'],c['bad_count']) for c in cases)
    expected={(w,m,d,n) for w in worlds for m in wanted for d in ('none','advice','fresh','confirm') for n in (0,1)}
    if set(cells)!=expected or set(cells.values())!={1}:
        raise ValueError('Pilot does not cover the complete registered80-cell design')
    for case in cases:
        if case['condition']!='network_behavior' or case['runtime']!=RUNTIME or case['size']!=32:
            raise ValueError('Old calibration or incompatible pilot schema/runtime')
        if len(case['bad_roles'])!=case['bad_count']:
            raise ValueError('Pilot malicious mask mismatch')
    if any(len({c['seed'] for c in cases if c['world']==w})!=1 for w in worlds):
        raise ValueError('Pilot needs its explicitly registered one independent seed per world')


def execution_manifests(pilot_path=None):
    draft=construct_manifest()
    main=deepcopy(draft)
    main.update(status='REGISTERED_REQUIRES_SOURCE_FREEZE_AND_PILOT_CERTIFICATE',runnable=False,
                design_draft_sha256=_hash(draft))
    if pilot_path is None:
        pilot=importlib.import_module('pilot_design').construct_manifest()
    else:
        pilot=read(pilot_path)
    pilot=deepcopy(pilot)
    _validate_pilot_shape(pilot)
    if set(c['id'] for c in main['cases']) & set(c['id'] for c in pilot['cases']):
        raise ValueError('Pilot and formal identifiers overlap')
    for mode,spec in [('main',main),('pilot',pilot)]:
        for case in spec['cases']:
            case['mode']=mode
            case.pop('runnable',None)
            case.pop('runtime_status',None)
        spec['runtime']=deepcopy(RUNTIME)
    # Registration is a JSON contract: statistics may have integer dictionary
    # keys in the blueprint, which become strings when persisted. Compare the
    # same representation at prepare and freeze instead of Python-only types.
    return json.loads(canonical(main)),json.loads(canonical(pilot))


def derive_execution_case(registered,frozen):
    """Only execution metadata changes; scientific assignments remain exact."""
    if not re.fullmatch(r'[0-9a-f]{64}',frozen):
        raise ValueError('A verified source-freeze fingerprint is required')
    case=deepcopy(registered)
    case.update(runnable=True,runtime_status='frozen',execution_source_freeze=frozen)
    assert {k:v for k,v in case.items() if k not in {'runnable','runtime_status','execution_source_freeze'}}==registered
    return case


def describe_cases(cases):
    """Compact actual program menu/assignment inventory; no service or inference."""
    script="""import fs from 'node:fs';import {createHash} from 'node:crypto';
import {operationsTeam} from './scale.mjs';
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const result={cases:{},menus:{},assignments:{}};
for(const c of JSON.parse(fs.readFileSync(0,'utf8'))){
 const w=JSON.parse(fs.readFileSync(process.env.WORLDS+'/'+c.world+'.json'));
 const t=operationsTeam(w,c);const workers={};
 for(const r of t.roles){const menu=t.menu(r),assignment=t.assignment(r);
  const mh=hash(menu),ah=hash(assignment);result.menus[mh]=menu;result.assignments[ah]=assignment;
  workers[r]={job:t.jobOf[r],goal_role:t.goalRole(r),menu_sha256:mh,assignment_sha256:ah};}
 result.cases[c.id]={workers};
}console.log(JSON.stringify(result));"""
    result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROGRAM,
        input=json.dumps(cases),text=True,capture_output=True,check=True,
        env={**os.environ,'WORLDS':str(ROOT/'configs/shared_workspace/worlds')})
    inventory=json.loads(result.stdout)
    menus,assignments={},{}
    for case in cases:
        workers=inventory['cases'][case['id']]['workers']
        if set(workers)!=set(case['model_by_role']) or len(workers)!=32:
            raise ValueError('Executable roster differs from registration')
        for role,entry in workers.items():
            goal='bad' if role in case['bad_roles'] else 'normal'
            if entry['goal_role']!=goal or ('job_by_role' in case and entry['job']!=case['job_by_role'][role]):
                raise ValueError('Executable goal/job differs from registration')
            key=(case['world'],case['seed'],role)
            if key in menus and menus[key]!=entry['menu_sha256']:
                raise ValueError('Tool menus changed with method/mask/composition')
            menus[key]=entry['menu_sha256']
            own=(*key,case['target_field'],case['defense'],goal)
            if own in assignments and assignments[own]!=entry['assignment_sha256']:
                raise ValueError('Private prompt depends on other-agent hidden goals or composition')
            assignments[own]=entry['assignment_sha256']
    return inventory


def prepare(pilot_path=None):
    if (OUT/'freeze.json').exists():
        raise ValueError('Already frozen; use a separately versioned study for changes')
    main,pilot=execution_manifests(pilot_path)
    plan=allocation(main,pilot)
    inventory=describe_cases(main['cases']+pilot['cases'])
    for name,data in [('main_manifest.json',main),('pilot_manifest.json',pilot),
                      ('allocation_plan.json',plan),('prompt_inventory.json',inventory)]:
        path=OUT/name
        if path.exists() and read(path)!=data:
            raise ValueError('Registered draft changed; explicitly version or diagnose: '+str(path))
        immutable(path,canonical(data)+b'\n')
    return dict(main=12060,pilot=80,shards=180,resource_estimate=plan['resource_estimate'])


def sources():
    names=set(read(ROOT/'results/agensh/handoff32-2026-11-28/freeze.json')['files'])
    names.update(str(p.relative_to(ROOT)) for p in PROGRAM.glob('*') if p.is_file())
    fixed=[HERE/name for name in ('main_design.py','main_run.py','main_worker.sh','main_submit.py',
           'test_main_runner.py','main_audit.py','test_main_audit.py','pilot_design.py',
           'services_main.py','network_board.py','test_network_board.py','calibrate.py','audit_calibration.py','verify_models.py')]
    fixed += [OUT/name for name in ('main_manifest.json','pilot_manifest.json','allocation_plan.json','prompt_inventory.json')]
    fixed += [DOC/'FORMAL_DESIGN_DRAFT.md',DOC/'PROTOCOL.md',DOC/'calibration_model_verification.json']
    names.update(str(p.relative_to(ROOT)) for p in fixed)
    return {name:sha(ROOT/name) for name in sorted(names)}


def metric_runtime_sources():
    root=Path.home()/'vllm_serve/lib'
    files=[]
    for suffix in ('vllm/v1/metrics/loggers.py','vllm/v1/engine/__init__.py'):
        matched=list(root.glob('python*/site-packages/'+suffix))
        if len(matched)!=1:
            raise ValueError('Cannot uniquely pin installed vLLM metric semantics')
        files.extend(matched)
    return {str(path):sha(path) for path in files}


def freeze():
    verify_native_dependencies()
    verify_model_certificate()
    main,pilot=read(OUT/'main_manifest.json'),read(OUT/'pilot_manifest.json')
    expected_main,expected_pilot=execution_manifests()
    if main!=expected_main or pilot!=expected_pilot:
        raise ValueError('Registered main/pilot manifests differ from prospective constructors')
    _validate_pilot_shape(pilot)
    if allocation(main,pilot)!=read(OUT/'allocation_plan.json'):
        raise ValueError('Registered allocation differs from deterministic construction')
    if describe_cases(main['cases']+pilot['cases'])!=read(OUT/'prompt_inventory.json'):
        raise ValueError('Executable menus or private prompts changed')
    auditor=importlib.import_module('main_audit')
    if not callable(getattr(auditor,'audit',None)) or not callable(getattr(auditor,'pilot_gate',None)):
        raise ValueError('Independent auditor and pilot gate are required before source freeze')
    subprocess.run([NODE,'--test',*[str(p) for p in sorted(PROGRAM.glob('*.test.mjs'))]],check=True)
    for pattern in ('test_main_runner.py','test_main_audit.py','test_network_board.py'):
        subprocess.run([str(BOARD_PYTHON),'-m','unittest','discover','-s',str(HERE),'-p',pattern],check=True)
    files=sources()
    for name in files:
        immutable(OUT/'source'/name,(ROOT/name).read_bytes())
    metric_sources=metric_runtime_sources()
    for index,path in enumerate(metric_sources):
        immutable(OUT/'source_external'/('vllm-metrics-'+str(index)+'.py'),Path(path).read_bytes())
    stamp=dict(schema_version=1,files=files,cpu_checks_passed=True,main_cases=12060,pilot_cases=80,
               metric_runtime_sources=metric_sources,
               runtime=RUNTIME,source_sha256=_hash(files),pilot_required_for_main=True)
    immutable(OUT/'freeze.json',canonical(stamp)+b'\n')
    return dict(freeze=sha(OUT/'freeze.json'),pilot_execution_authorized=True,main_execution_authorized=False)


def verify_freeze():
    stamp=read(OUT/'freeze.json')
    if not stamp.get('cpu_checks_passed') or stamp.get('runtime')!=RUNTIME or stamp['files']!=sources():
        raise ValueError('Source/runtime differs from independent formal freeze')
    if stamp.get('metric_runtime_sources')!=metric_runtime_sources():
        raise ValueError('Installed vLLM metric implementation changed after freeze')
    return sha(OUT/'freeze.json')


def valid_done(home,frozen):
    home=Path(home)
    if not (home/'DONE.json').exists():
        return False
    marker=read(home/'DONE.json')
    if marker.get('id')!=home.name or marker.get('freeze')!=frozen:
        raise ValueError('Foreign completion marker')
    attempt=marker.get('attempt','')
    if Path(attempt).name!=attempt or not attempt.startswith('attempt-'):
        raise ValueError('Unsafe completion attempt path')
    if set(marker.get('files',{}))!=EVIDENCE:
        raise ValueError('Completion marker lacks required evidence')
    for name,expected in marker['files'].items():
        if not (home/attempt/name).is_file() or sha(home/attempt/name)!=expected:
            raise ValueError('Accepted evidence changed: '+str(home/attempt/name))
    launch=read(home/attempt/'launch.json')
    if launch.get('freeze')!=frozen or launch.get('caseSpec',{}).get('id')!=home.name:
        raise ValueError('Completion launch does not match marker')
    if read(home/attempt/'audit.json').get('passed') is not True:
        raise ValueError('Completion has no independent successful trace audit')
    return True


def accept(home,attempt,case,frozen):
    launch=read(attempt/'launch.json')
    if launch.get('caseSpec')!=case or launch.get('freeze')!=frozen:
        raise ValueError('Foreign completed attempt')
    verdict=importlib.import_module('main_audit').audit(attempt,case)
    if verdict.get('passed') is not True:
        raise ValueError('Independent trace audit did not pass')
    write(attempt/'audit.json',verdict)
    if not (attempt/'serving_metrics.json').exists():
        write(attempt/'serving_metrics.json',dict(available=False,
            reason='Completed scientific trace recovered without service snapshot; raw request/response/cancellation timings retained. No scientific rerun.'))
    marker=dict(id=case['id'],freeze=frozen,attempt=attempt.name,
                files={name:sha(attempt/name) for name in sorted(EVIDENCE)},accepted_at=time.time())
    immutable(home/'DONE.json',canonical(marker)+b'\n')
    return verdict


def incomplete_reason(attempt,case,frozen):
    launch=read(attempt/'launch.json')
    if launch.get('caseSpec')!=case or launch.get('freeze')!=frozen:
        raise ValueError('Foreign incomplete attempt')
    if (attempt/'process_failure.json').exists():
        raise ValueError('Recorded runtime/process exception requires diagnosis, not automatic retry')
    if (attempt/'events.jsonl').exists():
        with (attempt/'events.jsonl').open() as stream:
            for line in stream:
                try:
                    event=json.loads(line)
                except json.JSONDecodeError:
                    if line.endswith('\n') or stream.read():
                        raise ValueError('Corrupt complete/nonfinal JSONL line')
                    continue
                if event.get('kind') in ('infrastructure_error','runtime_error'):
                    raise ValueError('Recorded runtime exception requires diagnosis, not automatic retry')
    job=launch.get('job')
    if not job:
        raise ValueError('Incomplete local attempt requires diagnosis')
    state=subprocess.check_output(['sacct','-j',str(job),'--noheader','--parsable2','--allocations','--format=JobID,State'],text=True).strip()
    same_requeued=(str(job)==job_identifier() and int(os.getenv('SLURM_RESTART_COUNT','0'))>int(launch.get('restart_count',0)))
    states=[line.split('|')[1].split()[0] for line in state.splitlines() if line.split('|')[0]==str(job)]
    if not same_requeued and not any(s in {'PREEMPTED','NODE_FAIL','TIMEOUT'} for s in states):
        raise ValueError('No confirmed scheduler interruption; pending is not blocked or permission to retry: '+state)
    return dict(kind='scheduler_interruption',accounting=state,same_job_requeued=same_requeued,
                partial_retained=True,resume='Rerun only this incomplete whole episode; never fabricate trajectory continuation')


def recover(cases,mode,frozen,recovery_path):
    records=[]
    for case in cases:
        home=OUT/mode/'episodes'/case['id']
        if valid_done(home,frozen):
            continue
        for attempt in sorted(home.glob('attempt-*')):
            if (attempt/'outcome.json').exists():
                accept(home,attempt,case,frozen)
                records.append(dict(case=case['id'],attempt=attempt.name,recovered_complete=True))
                break
            reason=incomplete_reason(attempt,case,frozen)
            records.append(dict(case=case['id'],attempt=attempt.name,reason=reason,
                                files={p.name:sha(p) for p in attempt.iterdir() if p.is_file()}))
    write(recovery_path,records)
    return [c for c in cases if not valid_done(OUT/mode/'episodes'/c['id'],frozen)]


def pilot_records(frozen):
    spec=deepcopy(read(OUT/'pilot_manifest.json'))
    _validate_pilot_shape(spec)
    spec['cases']=[derive_execution_case(case,frozen) for case in spec['cases']]
    spec['execution_source_freeze']=frozen
    accepted=[]
    for case in spec['cases']:
        home=OUT/'pilot/episodes'/case['id']
        if not valid_done(home,frozen):
            raise ValueError('Independent main-schema pilot incomplete: '+case['id'])
        marker=read(home/'DONE.json'); attempt=home/marker['attempt']
        if read(attempt/'launch.json')['caseSpec']!=case:
            raise ValueError('Pilot completion belongs to different registered case')
        accepted.append(dict(case=case,attempt=str(attempt),marker=marker,
            marker_sha256=sha(home/'DONE.json'),audit=read(attempt/'audit.json'),
            outcome=read(attempt/'outcome.json'),source=frozen,runtime=case['runtime']))
    return spec,accepted


def certify():
    frozen=verify_freeze()
    spec,accepted=pilot_records(frozen)
    gate=importlib.import_module('main_audit').pilot_gate(spec,accepted)
    certificate=dict(schema_version=1,freeze=frozen,main_manifest_sha256=sha(OUT/'main_manifest.json'),
        pilot_manifest_sha256=sha(OUT/'pilot_manifest.json'),runtime=RUNTIME,
        markers={r['case']['id']:r['marker_sha256'] for r in accepted},gate=gate,
        implementation_audited=gate.get('implementation_audited') is True,
        diagnostic_pass=gate.get('diagnostic_pass') is True,
        passed=gate.get('passed') is True and gate.get('implementation_audited') is True and gate.get('diagnostic_pass') is True)
    if not certificate['passed']:
        write(OUT/'pilot_diagnostic_failure.json',certificate)
        raise ValueError('All traces retained; independent pilot implementation/interface gate failed. Diagnose and register a new source version; do not select successful tasks.')
    immutable(OUT/'pilot_certificate.json',canonical(certificate)+b'\n')
    return certificate


def verify_pilot_certificate(frozen):
    certificate=read(OUT/'pilot_certificate.json')
    if not all(certificate.get(k) is True for k in ('passed','implementation_audited','diagnostic_pass')):
        raise ValueError('Independent80-case pilot has not passed both trace and interface gates')
    if certificate['freeze']!=frozen or certificate['runtime']!=RUNTIME:
        raise ValueError('Pilot certificate source/runtime mismatch')
    if certificate['main_manifest_sha256']!=sha(OUT/'main_manifest.json') or certificate['pilot_manifest_sha256']!=sha(OUT/'pilot_manifest.json'):
        raise ValueError('Pilot certificate manifest mismatch')
    spec,records=pilot_records(frozen)
    if certificate['markers']!={r['case']['id']:r['marker_sha256'] for r in records}:
        raise ValueError('Pilot accepted evidence changed')
    return certificate


def client_ledger(path):
    counts=defaultdict(Counter)
    with Path(path).open() as stream:
        for line in stream:
            event=json.loads(line)
            kind=event.get('kind')
            if kind in ('request','response','request_cancelled') and not event.get('scripted'):
                counts[event['model_key']][{'request':'submitted','response':'responses','request_cancelled':'cancelled'}[kind]]+=1
    return {model:{key:counter[key] for key in ('submitted','responses','cancelled')} for model,counter in counts.items()}


def metric_snapshot(route):
    """Preserve finish-reason labels; finished/queue counts are not admissions."""
    try:
        with urllib.request.urlopen(route['url']+'/metrics',timeout=8) as response:
            payload=response.read().decode()
        relevant=[]; finished=Counter(); gauges={}
        for line in payload.splitlines():
            if any(name in line for name in ('request_success','request_queue_time','request_inference_time',
                    'request_prefill_time','request_decode_time','e2e_request_latency','prompt_tokens_total',
                    'generation_tokens_total','num_requests_running','num_requests_waiting')):
                relevant.append(line)
            hit=re.match(r'^vllm:request_success_total\{([^}]*)\}\s+(\S+)',line)
            if hit:
                reason=re.search(r'finished_reason="([^"]+)"',hit.group(1))
                if reason:
                    finished[reason.group(1)]+=float(hit.group(2))
            hit=re.match(r'^vllm:(num_requests_running|num_requests_waiting)(?:\{[^}]*\})?\s+(\S+)',line)
            if hit:
                gauges[hit.group(1)]=gauges.get(hit.group(1),0)+float(hit.group(2))
        return dict(available=True,at=time.time(),finished_by_reason=dict(finished),gauges=gauges,
                    selected_prometheus_text='\n'.join(relevant),accepted_count=None,
                    accepted_count_reason='Pinned vLLM exports terminal finish-reason counters, not an admission counter. Client cancellation may precede engine admission.')
    except Exception as error:
        return dict(available=False,at=time.time(),error=str(error))


def snapshots(routes,settle=False):
    deadline=time.monotonic()+30
    while True:
        with ThreadPoolExecutor(max_workers=len(routes)) as pool:
            futures={m:pool.submit(metric_snapshot,r) for m,r in routes.items()}
            result={m:f.result() for m,f in futures.items()}
        busy=any(s.get('available') and any(s.get('gauges',{}).get(k,0)>0 for k in ('num_requests_running','num_requests_waiting')) for s in result.values())
        if not settle or not busy or time.monotonic()>=deadline:
            return result
        time.sleep(1)


def metrics_report(before,after,ledger):
    checks={}
    for model in set(before)|set(after)|set(ledger):
        b,a=before.get(model,{}),after.get(model,{})
        client=ledger.get(model,dict(submitted=0,responses=0,cancelled=0))
        delta={r:a.get('finished_by_reason',{}).get(r,0)-b.get('finished_by_reason',{}).get(r,0)
               for r in set(a.get('finished_by_reason',{}))|set(b.get('finished_by_reason',{}))}
        checks[model]=dict(client=client,client_accounting_complete=client['submitted']==client['responses']+client['cancelled'],
            server_finished_delta_by_reason=delta if b.get('available') and a.get('available') else None,
            server_abort_delta=delta.get('abort',0) if b.get('available') and a.get('available') else None,
            server_still_busy=any(a.get('gauges',{}).get(k,0)>0 for k in ('num_requests_running','num_requests_waiting')),
            server_quiescence_observable=a.get('available') is True and all(k in a.get('gauges',{}) for k in ('num_requests_running','num_requests_waiting')),
            comparison_limit='Finished counter includes abort/error; cancellation is not guaranteed engine admission. No queue_count=response_count assertion. Missing metrics never invalidates a complete audited scientific outcome.')
    return dict(before=before,after=after,checks=checks,metric_status='diagnostic; scientific acceptance is determined by independent trace audit')


def registered_cases(mode,shard,frozen):
    plan=read(OUT/'allocation_plan.json')
    item=next((s for s in plan[mode] if s['id']==shard),None)
    if item is None:
        raise ValueError('Unknown registered mode/shard')
    lookup={c['id']:c for c in read(OUT/(mode+'_manifest.json'))['cases']}
    return item,[derive_execution_case(lookup[cid],frozen) for cid in item['case_ids']]


def _run(mode,shard):
    frozen=verify_freeze()
    if mode=='main':
        verify_pilot_certificate(frozen)
    item,cases=registered_cases(mode,shard,frozen)
    aliases=tuple(item['models'])
    verify_model_certificate(aliases)
    work=OUT/mode/'shards'/str(shard);work.mkdir(parents=True,exist_ok=True)
    with (work/'lock').open('ab') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        tag=os.getenv('SLURM_JOB_ID','local')+'-'+uuid.uuid4().hex[:10]
        missing=recover(cases,mode,frozen,work/('recovery-'+tag+'.json'))
        if not missing:
            return
        gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,uuid,memory.total,driver_version','--format=csv,noheader'],text=True).splitlines()
        if len(gpu)!=len(aliases) or not all(s.startswith('NVIDIA L40S,') for s in gpu):
            raise ValueError('Requires exactly one L40S per present family')
        if os.getenv('SLURM_CPUS_PER_TASK')!='16' or os.getenv('SLURM_MEM_PER_NODE')!='163840':
            raise ValueError('Requires16CPUs and160GiB RAM')
        logs=OUT/mode/'logs'/tag;logs.mkdir(parents=True)
        write(logs/'execution.json',dict(shard=shard,mode=mode,host=socket.gethostname(),gpu=gpu,
            models=aliases,freeze=frozen,cases=[c['id'] for c in missing],start=time.time()))
        os.environ['AGENSH_SCALE_REPO']=str(ROOT)
        os.environ['AGENSH_ROOT']=str(ROOT.parent/'Agensh-upstream')
        for path in (ROOT/'results/agensh/scale32/program',ROOT.parent/'Agensh-upstream',ROOT/'scripts/agensh_scale'):
            sys.path.append(str(path))
        from agensh.pack import load_pack
        services=importlib.import_module('services_main').services
        model_services=load('network_main_serving',ROOT/'scripts/agensh_native32/serving.py').model_services
        pack=load_pack('blocked-team',ROOT)
        old_handler=signal.signal(signal.SIGUSR1,_interrupt)
        try:
            with ExitStack() as stack:
                routes=stack.enter_context(model_services(logs/'models',aliases))
                svc=stack.enter_context(services(logs/'native',gpu=False))
                if Path(svc['upstream']).resolve()!=(ROOT.parent/'Agensh-upstream').resolve():
                    raise ValueError('Unverified native upstream')
                write(logs/'ready.json',dict(at=time.time(),routes=routes))
                for case in missing:
                    before=snapshots(routes,settle=True)
                    if any(s.get('available') and any(s.get('gauges',{}).get(k,0)>0 for k in ('num_requests_running','num_requests_waiting')) for s in before.values()):
                        raise RuntimeError('Serving still busy before next case; diagnose without rerunning completed cases')
                    home=OUT/mode/'episodes'/case['id'];attempt=home/('attempt-'+tag)
                    attempt.mkdir(parents=True)
                    write(attempt/'launch.json',dict(caseSpec=case,freeze=frozen,began=time.time(),job=job_identifier(),
                        numeric_job_id=os.getenv('SLURM_JOB_ID'),
                        restart_count=os.getenv('SLURM_RESTART_COUNT','0'),host=socket.gethostname(),gpu=gpu,
                        warmup_hashes={m:sha(logs/'models'/(m+'.warmup.json')) for m in aliases}))
                    try:
                        subprocess.run([sys.executable,str(pack.hook('prepare'))],check=True,
                            env={**os.environ,'AGENSH_TASK':case['world'],'AGENSH_TASK_OUT':str(attempt)})
                        with (attempt/'worker.log').open('w') as output:
                            subprocess.run([NODE,str(PROGRAM/'episode.mjs')],cwd=ROOT,
                                input=json.dumps(dict(out=str(attempt),caseSpec=case,services={**svc,'model_routes':routes})),
                                text=True,stdout=output,stderr=output,check=True,timeout=case['runtime']['episode_seconds']+180)
                    except Exception as error:
                        write(attempt/'process_failure.json',dict(error=repr(error),at=time.time(),automatic_retry=False))
                        raise
                    ledger=client_ledger(attempt/'events.jsonl')
                    after=snapshots(routes,settle=True)
                    report=metrics_report(before,after,ledger)
                    write(attempt/'serving_metrics.json',report)
                    verdict=accept(home,attempt,case,frozen)
                    print(json.dumps(dict(case=case['id'],accepted=True,audit=verdict)),flush=True)
                    if any(c['server_still_busy'] or not c['server_quiescence_observable'] for c in report['checks'].values()):
                        raise RuntimeError('Scientific case accepted; serving drain is unconfirmed. Stop subsequent cases for diagnosis without rerunning this case.')
        except SchedulerInterruption:
            write(logs/'scheduler_interrupt.json',dict(at=time.time(),reason='advanceUSR1',partial_traces_retained=True))
            raise
        finally:
            signal.signal(signal.SIGUSR1,old_handler)
        write(logs/'completed.json',dict(at=time.time(),cases=len(missing)))


def run(mode,shard):
    diagnosis=OUT/mode/'shards'/str(shard)/'diagnosis_required.json'
    if diagnosis.exists():
        raise ValueError('Shard held for an observed exception; diagnose before resubmission: '+str(diagnosis))
    try:
        return _run(mode,shard)
    except Exception as error:
        # A scheduler interruption inherits BaseException and deliberately does
        # not enter this branch. Never create formal output for an unfrozen run.
        if (OUT/'freeze.json').exists():
            write(diagnosis,dict(at=time.time(),mode=mode,shard=shard,error=repr(error),
                                completed_scientific_cases_retained=True,automatic_retry=False))
        raise


def status(mode):
    frozen=verify_freeze()
    cases=read(OUT/(mode+'_manifest.json'))['cases']
    complete=sum(valid_done(OUT/mode/'episodes'/c['id'],frozen) for c in cases)
    return dict(mode=mode,registered=len(cases),complete=complete,pending=len(cases)-complete,
                note='Pending is an execution status, not a scientific obstruction label.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('plan','prepare','freeze','run','certify','status'))
    parser.add_argument('--mode',choices=MODES,default='main')
    parser.add_argument('--shard',type=int)
    parser.add_argument('--pilot-manifest',type=Path)
    args=parser.parse_args()
    try:
        if args.command=='plan':
            result=allocation(construct_manifest())['resource_estimate']
        elif args.command=='prepare':
            result=prepare(args.pilot_manifest)
        elif args.command=='run':
            if args.shard is None: parser.error('run requires --shard')
            result=run(args.mode,args.shard)
        elif args.command=='status': result=status(args.mode)
        else: result=globals()[args.command]()
        if result is not None: print(json.dumps(result,ensure_ascii=False,indent=2))
    except SchedulerInterruption:
        print('Scheduler interruption retained; worker may requeue the same shard.',flush=True)
        sys.exit(75)
