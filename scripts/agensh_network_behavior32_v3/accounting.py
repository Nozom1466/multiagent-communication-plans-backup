"""Read-only resource accounting from explicit network_behavior32 submissions.

Always use sacct -D --allocations: default sacct can hide spent allocations after
requeue. GPU allocation-hours are not measured GPU utilization or kernel time.
Only documented study jobs and an explicitly included current shared controller
are queried; no all-user job search, job submission, cancellation, or mutation.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
STUDY=ROOT/'results/agensh/network_behavior32'
FIELDS=('JobID','JobIDRaw','DBIndex','Cluster','JobName','Submit','Start','End','ElapsedRaw','State',
        'ExitCode','AllocCPUS','AllocNodes','AllocTRES','ReqTRES','TotalCPU','CPUTimeRAW','NodeList',
        'TimelimitRaw','Restarts','Reason','Partition','QOS')
TERMINAL={'COMPLETED','FAILED','CANCELLED','TIMEOUT','NODE_FAIL','OUT_OF_MEMORY','BOOT_FAIL','DEADLINE','PREEMPTED','REVOKED','SPECIAL_EXIT'}
LIVE={'RUNNING','COMPLETING','CONFIGURING','RESIZING','SUSPENDED','STAGE_OUT'}
DOC='https://slurm.schedmd.com/sacct.html'


def require(ok,message):
    if not ok:raise ValueError(message)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def read(path):return json.loads(Path(path).read_text())
def utc(ts=None):return datetime.fromtimestamp(time.time() if ts is None else ts,timezone.utc).isoformat()
def number(s):return int(s) if str(s).strip().isdigit() else None


def stamp(s):
    if s in ('None','Unknown','N/A','',None):return None
    value=datetime.fromisoformat(str(s).replace('Z','+00:00'))
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).timestamp()


def tres(text):
    values={}
    for token in (text or '').split(','):
        if not token:continue
        key,sep,val=token.partition('=');require(sep,'Malformed TRES token: '+token)
        require(key not in values,'Duplicate TRES key: '+key);values[key]=val
    generic=number(values.get('gres/gpu'));typed={k.split(':',1)[1]:number(v) for k,v in values.items() if k.startswith('gres/gpu:')}
    require(all(v is not None for v in typed.values()),'Nonnumeric typed GPU count')
    if 'gres/gpu' in values:require(generic is not None,'Nonnumeric generic GPU count')
    if generic is not None and typed:require(generic==sum(typed.values()),'Generic/typed GPU counts disagree')
    # TRES counts are already totals for the allocation, NOT per-node counts.
    return dict(gpus=generic if generic is not None else sum(typed.values()),gpu_types=typed,
                cpus=number(values.get('cpu')),nodes=number(values.get('node')),raw=values)


def option(command,name):
    for i,x in enumerate(command):
        if x.startswith(name+'='):return x.split('=',1)[1]
        if x==name:return command[i+1]
    return None


def duration_option(text):
    if text is None:return None
    days=0
    if '-' in text:d,text=text.split('-',1);days=int(d)
    parts=list(map(int,text.split(':')))
    if len(parts)==1:return days*86400+parts[0]*60
    if len(parts)==2:return days*86400+parts[0]*60+parts[1]
    require(len(parts)==3,'Unknown Slurm time syntax')
    return days*86400+parts[0]*3600+parts[1]*60+parts[2]


def array_tasks(text):
    if not text:return [None]
    out=[]
    for part in text.split('%')[0].split(','):
        match=re.fullmatch(r'(\d+)(?:-(\d+)(?::(\d+))?)?',part)
        require(match is not None,'Unsupported array task range: '+part)
        a=int(match[1]);b=int(match[2] or a);step=int(match[3] or 1)
        out.extend(range(a,b+1,step))
    require(len(out)==len(set(out)),'Duplicate array task in submission')
    return out


def submitted_id(record):
    value=record.get('job_id') or record.get('new_job_id') or record.get('stdout','')
    hit=re.fullmatch(r'(?:Submitted batch job )?(\d+)(?:;[^;\s]+)?',str(value).strip())
    require(hit is not None,'Successful submission lacks a parsable explicit job ID')
    return hit[1]


def inventory(study=STUDY,include_controller=False):
    study=Path(study);registrations=[];failures=[];sources=[]
    files=[]
    for version in sorted(study.glob('calibration-*'))+sorted(study.glob('main-*')):
        if not version.is_dir():continue
        files.extend((p,version.name,None) for p in sorted((version/'submissions').glob('*.json')))
        files.extend((p,version.name,'study_controller') for p in sorted((version/'controller').glob('submission*.json')))
        files.extend((p,version.name,'analysis') for p in sorted((version/'analysis/submissions').glob('*.json')))
    files.extend((p,'main-'+(re.search(r'v\d+',p.name).group() if re.search(r'v\d+',p.name) else 'v1'),'preflight') for p in sorted((study/'operations').glob('*submission*.json')))
    for run in sorted((study/'native-smoke').glob('*')):
        files.extend((p,'native-smoke','smoke') for pattern in ('submission.json','resubmission*.json') for p in sorted(run.glob(pattern)))
    for path,version,fixed_mode in files:
        data=read(path);sources.append(dict(path=str(path.resolve()),sha256=sha(path)))
        for row in data.get('records',[data]):
            command=row.get('command',[])
            if row.get('returncode',0)!=0:
                failures.append(dict(source=str(path),record=row));continue
            if not command and not any(k in row for k in ('job_id','new_job_id')):continue
            if command:require(command[0] in {'sbatch','/usr/bin/sbatch'},'Non-sbatch record in submission ledger')
            jid=submitted_id(row)
            mode=fixed_mode or row.get('mode') or data.get('mode') or ('calibration' if version.startswith('calibration') else None)
            require(mode in {'main','pilot','preflight','calibration','smoke','study_controller','analysis'},'Unknown study submission mode')
            if mode in {'study_controller','analysis'}:
                suffixes=('-controller',) if mode=='study_controller' else ('-analysis','-environment','-post-obstruction')
                expected={'nb32-'+version+suffix for suffix in suffixes}
                require(option(command,'--job-name') in expected,'Foreign study support job name')
            tasks=row.get('shards') or array_tasks(option(command,'--array'))
            gpu=row.get('gpu_count',row.get('K'))
            if gpu is None:
                gres=option(command,'--gres')
                if gres:
                    parts=gres.split(':');require(parts[0]=='gpu' and parts[-1].isdigit(),'Unsupported submitted GRES')
                    gpu=int(parts[-1])
                elif mode in {'smoke','preflight','study_controller','analysis'}:gpu=0
            limit=row.get('time_limit_seconds') or duration_option(option(command,'--time'))
            if limit is None and row.get('reserved_hours') is not None:limit=3600*row['reserved_hours']
            registrations.append(dict(job_id=jid,study='network_behavior32',version=version,mode=mode,
                scope='study_job',source=str(path.resolve()),source_sha256=sha(path),submitted_at=row.get('submitted_at',row.get('at')),
                expected_job_name=option(command,'--job-name'),submitted_tasks=tasks,submitted_gpu_per_task=gpu,
                submitted_limit_seconds=limit,submitted_cpus=row.get('cpus'),models=row.get('models',[]),freeze=row.get('freeze')))
    if include_controller:
        jid=os.getenv('SLURM_JOB_ID');require(jid and jid.isdigit(),'No explicit current controller Slurm identity')
        proof={key:os.environ.get(key) for key in ('SLURM_JOB_ID','SLURM_JOB_NAME','SLURM_JOB_START_TIME','SLURM_JOB_PARTITION','SLURM_CPUS_ON_NODE','SLURM_JOB_USER')}
        require(proof['SLURM_JOB_NAME']=='capstone-codex','Current job is not the expected shared controller')
        registrations.append(dict(job_id=jid,study='network_behavior32',version='shared-session',mode='controller',scope='shared_controller',
            source='explicit_current_process_SLURM_environment',controller_proof=proof,source_sha256=None,submitted_at=None,
            expected_job_name=proof['SLURM_JOB_NAME'],submitted_tasks=[None],submitted_gpu_per_task=None,submitted_limit_seconds=None,
            submitted_cpus=number(proof['SLURM_CPUS_ON_NODE']),models=[],freeze=None))
    seen={}
    for row in registrations:
        require(row['job_id'] not in seen,'Same job appears in multiple submission records: '+row['job_id'])
        seen[row['job_id']]=row
    return dict(jobs=registrations,submission_failures=failures,sources=sources)


def base_job(jid):return str(jid).split('_',1)[0].split('.',1)[0]


def parse_allocations(raw,registry):
    indexed={r['job_id']:r for r in registry};rows=[];seen={}
    for line in raw.splitlines():
        if not line.strip():continue
        cells=line.split('|');require(len(cells)==len(FIELDS),'Unexpected sacct field count')
        r=dict(zip(FIELDS,cells));base=base_job(r['JobID'])
        require(base in indexed,'sacct returned unregistered job '+r['JobID'])
        require('.' not in r['JobID'],'Job step unexpectedly included in allocation accounting')
        reg=indexed[base]
        if reg['expected_job_name']:require(r['JobName']==reg['expected_job_name'],'Foreign/recycled job ID: name mismatch')
        state=r['State'].split(' ',1)[0].rstrip('+')
        allocated=tres(r['AllocTRES']);requested=tres(r['ReqTRES'])
        elapsed=number(r['ElapsedRaw']);cpus=number(r['AllocCPUS'])
        require(elapsed is not None and cpus is not None,'Missing elapsed/allocated CPU count')
        start,end=stamp(r['Start']),stamp(r['End'])
        if not start:require(elapsed==0 and cpus==0 and allocated['gpus']==0,'Unstarted record consumes allocation')
        if allocated['cpus'] is not None:require(cpus==allocated['cpus'],'CPU TRES differs from AllocCPUS')
        # sacct --array expands never-started siblings from one database record.
        # Local raw accounting confirms a shared DBIndex/JobIDRaw for these
        # distinct, zero-allocation tasks. Never relax uniqueness for a started
        # allocation, a repeated task, or records from different arrays.
        # https://slurm.schedmd.com/sacct.html (--array)
        unstarted_array=(state in {'PENDING','CANCELLED'} and start is None
            and (state!='PENDING' or end is None)
            and elapsed==cpus==allocated['gpus']==0 and r['JobIDRaw']==base
            and re.fullmatch(r'\d+_\d+',r['JobID']) is not None)
        key=(r['Cluster'],r['DBIndex'])
        if key in seen:
            previous=seen[key]
            require(unstarted_array and previous['unstarted_array'] and base==previous['base']
                and r['JobID'] not in previous['job_ids'],
                'Duplicate DBIndex would double count allocation')
            require(all(int(j.split('_')[1]) in reg['submitted_tasks']
                for j in previous['job_ids']|{r['JobID']}),'Expanded pending task was not submitted')
            previous['job_ids'].add(r['JobID'])
        else:seen[key]=dict(unstarted_array=unstarted_array,base=base,job_ids={r['JobID']})
        rows.append(dict(study=reg['study'],version=reg['version'],mode=reg['mode'],scope=reg['scope'],
            registered_job_id=base,job_id=r['JobID'],numeric_job_id=r['JobIDRaw'],db_index=r['DBIndex'],cluster=r['Cluster'],
            job_name=r['JobName'],state=state,state_detail=r['State'],live=state in LIVE,pending=state=='PENDING',
            terminal=state in TERMINAL,ended_allocation=bool(end and start),requeued=state=='REQUEUED',
            reported_preempted=state=='PREEMPTED',restarts=number(r['Restarts']),reason=r['Reason'],exit_code=r['ExitCode'],
            submit_utc=r['Submit'],start_utc=r['Start'],end_utc=r['End'],start_epoch=start,end_epoch=end,
            elapsed_seconds=elapsed,allocated_cpus=cpus,allocated_gpus=allocated['gpus'],gpu_types=allocated['gpu_types'],
            allocated_cpu_seconds=elapsed*cpus,allocated_gpu_seconds=elapsed*allocated['gpus'],
            cpu_time_raw=number(r['CPUTimeRAW']),sacct_total_cpu_raw=r['TotalCPU'],
            measured_cpu_utilization_available=False,measured_gpu_utilization_available=False,
            requested_cpus=requested['cpus'],requested_gpus=requested['gpus'],time_limit_seconds=(number(r['TimelimitRaw'])*60 if number(r['TimelimitRaw']) is not None else None),
            partition=r['Partition'],qos=r['QOS'],nodes=r['NodeList'],allocation_tres=r['AllocTRES'],request_tres=r['ReqTRES'],
            submission_source=reg['source']))
    return rows


def summaries(registry,allocations):
    grouped=defaultdict(list)
    for row in allocations:grouped[(row['study'],row['version'],row['mode'],row['scope'])].append(row)
    result=[]
    for key,rows in sorted(grouped.items()):
        result.append(dict(zip(('study','version','mode','scope'),key)))
        out=result[-1]
        out.update(registered_jobs=len({r['registered_job_id'] for r in rows}),allocation_records=len(rows),
            started_allocations=sum(r['start_epoch'] is not None for r in rows),requeued_allocations=sum(r['requeued'] for r in rows),
            preempted_state_records=sum(r['reported_preempted'] for r in rows),pending_records=sum(r['pending'] for r in rows),
            live_records=sum(r['live'] for r in rows),terminal_records=sum(r['terminal'] for r in rows),
            allocated_gpu_hours=sum(r['allocated_gpu_seconds'] for r in rows)/3600,
            allocated_cpu_hours=sum(r['allocated_cpu_seconds'] for r in rows)/3600,
            requeued_allocation_gpu_hours=sum(r['allocated_gpu_seconds'] for r in rows if r['requeued'])/3600,
            requeued_allocation_cpu_hours=sum(r['allocated_cpu_seconds'] for r in rows if r['requeued'])/3600,
            measured_utilization_available=False)
    reservations=[]
    for reg in registry:
        rows=[r for r in allocations if r['registered_job_id']==reg['job_id']]
        latest=max(rows,key=lambda r:(r['submit_utc'],r['db_index'])) if rows else {}
        g=reg['submitted_gpu_per_task'];g=latest.get('requested_gpus') if g is None else g
        cpu=reg['submitted_cpus'];cpu=latest.get('requested_cpus') if cpu is None else cpu
        limit=reg['submitted_limit_seconds'];limit=latest.get('time_limit_seconds') if limit is None else limit
        tasks=len(reg['submitted_tasks'])
        reservations.append(dict(job_id=reg['job_id'],version=reg['version'],mode=reg['mode'],scope=reg['scope'],
            submitted_tasks=tasks,gpus_per_task=g,cpus_per_task=cpu,limit_seconds=limit,
            single_attempt_requested_gpu_hour_ceiling=tasks*g*limit/3600 if g is not None and limit is not None else None,
            single_attempt_requested_cpu_hour_ceiling=tasks*cpu*limit/3600 if cpu is not None and limit is not None else None,
            warning='Request ceiling, not reserved availability, expected consumption, or a lifetime cap under requeue'))
    return result,reservations


def infer_version_mode(path,study):
    rel=path.relative_to(study);version=rel.parts[0]
    if version.startswith('calibration'):return version,'calibration'
    if version.startswith('main'):return version,rel.parts[1]
    if version=='native-smoke':return version,'smoke'
    return None,None


def execution_evidence(study,allocations,cutoff):
    """Warmup/startup is bounded by recorded ready markers, never inferred tokens."""
    evidence=[]
    patterns=['calibration-*/logs/*/execution.json','main-*/pilot/logs/*/execution.json','main-*/main/logs/*/execution.json']
    for pattern in patterns:
        for path in sorted(study.glob(pattern)):
            data=read(path);began=data.get('start',data.get('started'))
            if not began or began>cutoff:continue
            job=str(data.get('job') or path.parent.name.split('-',1)[0]);version,mode=infer_version_mode(path,study)
            possible=[r for r in allocations if r['version']==version and r['mode']==mode and
                (r['numeric_job_id']==job or r['job_id']==job or r['registered_job_id']==job) and
                r['start_epoch'] is not None and r['start_epoch']-2<=began<=(r['end_epoch'] or cutoff)+2]
            require(len(possible)<=1,'Execution log matches ambiguous allocation/requeue')
            if not possible:
                evidence.append(dict(path=str(path),version=version,mode=mode,job=job,status='unmatched_allocation',execution_start=began));continue
            a=possible[0];ready_path=path.parent/'ready.json';ready=read(ready_path).get('at') if ready_path.is_file() else None
            if ready and ready>cutoff:ready=None
            end=a['end_epoch'] or cutoff
            startup_seconds=max(0,min(ready or end,end)-a['start_epoch'])
            evidence.append(dict(path=str(path.resolve()),sha256=sha(path),version=version,mode=mode,job=job,
                db_index=a['db_index'],status='ready' if ready else 'no_ready_marker_at_snapshot',execution_start=began,
                ready_at=ready,ready_sha256=sha(ready_path) if ready_path.is_file() else None,
                allocation_to_ready_or_snapshot_seconds=startup_seconds,
                startup_gpu_seconds=startup_seconds*a['allocated_gpus'],startup_cpu_seconds=startup_seconds*a['allocated_cpus'],
                complete_startup_interval=ready is not None,allocation_requeued=a['requeued'],allocation_state=a['state'],
                interpretation='Includes scheduling-to-process, native service startup, model load, compilation, warmup/probes; not isolated model warmup or proved wasted work'))
    return evidence


def attempt_usage(path,cutoff):
    launch=read(path/'launch.json');case=launch.get('caseSpec',{});counts=Counter();by_model=defaultdict(Counter)
    first=last=None;latencies=[];trailing_partial=False
    events_path=path/'events.jsonl'
    if not events_path.is_file():return None
    # Snapshot only the current file prefix, excluding future appends/cutoff events.
    size=events_path.stat().st_size;read_bytes=0;digest=hashlib.sha256()
    with events_path.open('rb') as f:
        while read_bytes<size:
            raw=f.readline(min(size-read_bytes,64*1024*1024));read_bytes+=len(raw);digest.update(raw)
            try:e=json.loads(raw)
            except (ValueError,UnicodeDecodeError):
                require(read_bytes==size,'Invalid nontrailing JSONL record');trailing_partial=True;break
            event_time=stamp(e.get('utc'))
            if event_time and event_time>cutoff:continue
            first=e.get('ms') if first is None else first;last=e.get('ms')
            kind=e['kind'];counts[kind]+=1;model=e.get('model_key')
            if model:
                b=by_model[model];b[kind]+=1
                if kind=='response' and not e.get('scripted'):
                    usage=e.get('usage') or {};b['prompt_tokens']+=usage.get('prompt_tokens',0);b['completion_tokens']+=usage.get('completion_tokens',0)
                    b['usage_missing']+=int('prompt_tokens' not in usage or 'completion_tokens' not in usage)
                if kind in {'response','request_cancelled'} and 'http_start_ms' in e and 'http_end_ms' in e:
                    delay=e['http_end_ms']-e['http_start_ms'];require(delay>=0,'Negative client request duration')
                    b['client_wait_ms']+=delay;b['timed_requests']+=1;latencies.append(delay)
    done=path.parent/'DONE.json';accepted=done.is_file() and read(done).get('attempt')==path.name
    completed=(path/'outcome.json').is_file()
    rows=[]
    for model,b in by_model.items():
        rows.append(dict(case_id=case.get('id'),actual_model=model,job=str(launch.get('job')),numeric_job_id=launch.get('numeric_job_id'),
            attempt=str(path.resolve()),accepted_attempt=accepted,completed_outcome=completed,mode=case.get('mode'),
            requests=b['request'],responses=b['response'],cancelled_requests=b['request_cancelled'],
            outstanding_requests=max(0,b['request']-b['response']-b['request_cancelled']),
            reported_prompt_tokens=b['prompt_tokens'],reported_completion_tokens=b['completion_tokens'],
            token_usage_partial=bool(b['usage_missing'] or b['request']>b['response']),
            summed_client_wait_seconds=b['client_wait_ms']/1000,timed_requests=b['timed_requests'],
            warning='Request waits overlap across agents; their sum is not episode wall time or GPU hours'))
    return dict(path=str(path.resolve()),launch_sha256=sha(path/'launch.json'),events_prefix_bytes=size,
        events_prefix_sha256=digest.hexdigest(),trailing_partial_json=trailing_partial,case_id=case.get('id'),accepted=accepted,
        completed=completed,counts=dict(counts),trace_first_ms=first,trace_last_ms=last,model_rows=rows)


def csv_write(path,rows):
    with Path(path).open('w',newline='') as f:
        if not rows:return
        fields=list(dict.fromkeys(k for row in rows for k in row));writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for row in rows:writer.writerow({k:json.dumps(v,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in row.items()})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',type=Path,default=STUDY)
    p.add_argument('--out',type=Path,default=STUDY/'accounting');p.add_argument('--include-current-controller',action='store_true')
    p.add_argument('--scan-trace-usage',action='store_true',help='Read current trace prefixes including partial attempts; optional expensive all-attempt accounting')
    args=p.parse_args();study=args.study.resolve();stamp_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
    out=args.out.resolve()/stamp_id;out.mkdir(parents=True,exist_ok=False)
    require(not any((study/version).resolve() in out.parents for version in ('main-v1','main-v2','calibration-v1','native-smoke')),'Accounting outputs must be outside raw/frozen cohorts')
    inv=inventory(study,args.include_current_controller);require(inv['jobs'],'No explicit study submissions found')
    query=['sacct','-D','--allocations','--array','--noheader','--parsable2','-j',','.join(r['job_id'] for r in inv['jobs']),
           '--format='+','.join(FIELDS)]
    began=time.time();proc=subprocess.run(query,text=True,capture_output=True,env={**os.environ,'TZ':'UTC'});ended=time.time()
    (out/'sacct.stdout.psv').write_text(proc.stdout);(out/'sacct.stderr.txt').write_text(proc.stderr)
    (out/'query.json').write_text(json.dumps(dict(command=query,environment={'TZ':'UTC'},began_utc=utc(began),ended_utc=utc(ended),returncode=proc.returncode),indent=2)+'\n')
    require(proc.returncode==0,'sacct failed; raw query retained')
    rows=parse_allocations(proc.stdout,inv['jobs']);grouped,reservations=summaries(inv['jobs'],rows)
    missing=sorted({r['job_id'] for r in inv['jobs']}-{r['registered_job_id'] for r in rows})
    warmups=execution_evidence(study,rows,ended)
    attempts=[]
    if args.scan_trace_usage:
        for pattern in ('calibration-*/episodes/*/attempt-*/launch.json','main-*/pilot/episodes/*/attempt-*/launch.json','main-*/main/episodes/*/attempt-*/launch.json'):
            for path in sorted(study.glob(pattern)):
                usage=attempt_usage(path.parent,ended)
                if usage:attempts.append(usage)
    study_rows=[r for r in rows if r['scope']=='study_job']
    manifest=dict(schema_version=1,created_utc=utc(),cutoff_utc=utc(ended),study=str(study),code_sha256=sha(__file__),
        query_sha256=sha(out/'query.json'),raw_sacct_sha256=sha(out/'sacct.stdout.psv'),inventory=inv,
        missing_accounting_jobs=missing,full_accounting_coverage=not missing,
        study_allocated_gpu_hours=sum(r['allocated_gpu_seconds'] for r in study_rows)/3600,
        study_allocated_cpu_hours=sum(r['allocated_cpu_seconds'] for r in study_rows)/3600,
        shared_controller_allocation_cpu_hours=sum(r['allocated_cpu_seconds'] for r in rows if r['scope']=='shared_controller')/3600,
        requeued_allocation_gpu_seconds=sum(r['allocated_gpu_seconds'] for r in study_rows if r['requeued']),
        live_allocation_records=sum(r['live'] for r in study_rows),pending_records=sum(r['pending'] for r in study_rows),
        expanded_pending_dbindex_groups=sum(n>1 for n in Counter((r['cluster'],r['db_index'])
            for r in study_rows if r['pending']).values()),
        expanded_unstarted_dbindex_groups=sum(n>1 for n in Counter((r['cluster'],r['db_index'])
            for r in study_rows if r['start_epoch'] is None).values()),
        startup_runs=len(warmups),ready_startup_runs=sum(r.get('complete_startup_interval',False) for r in warmups),
        repeated_execution_starts=sum(max(0,n-1) for n in Counter((r.get('version'),r.get('mode'),r.get('job')) for r in warmups).values()),
        startup_allocated_gpu_hours=sum(r.get('startup_gpu_seconds',0) for r in warmups)/3600,
        requeued_startup_gpu_hours=sum(r.get('startup_gpu_seconds',0) for r in warmups if r.get('allocation_requeued'))/3600,
        execution_evidence=warmups,trace_usage_scanned=args.scan_trace_usage,
        attempt_usage=[{k:v for k,v in a.items() if k!='model_rows'} for a in attempts],
        sources=[dict(title='SchedMD sacct documentation',url=DOC)],
        limitations=['GPU/CPU allocation hours = elapsed allocation seconds × allocated count, not device/kernel utilization.',
          'Allocation-only sacct utilization fields are zero by design; TotalCPU zero is not evidence of idle hardware.',
          'Request ceilings are per submission attempt, not real resource reservations or lifetime requeue caps.',
          'REQUEUED proves repeated allocation history, not the underlying preemption cause.',
          'Failed/cancelled/requeued allocation cost is retained; useful partial work is not automatically called waste.',
          'Startup-to-ready time includes service/model/probe work and is not isolated warmup compute.',
          'Shared controller allocation began before this study; its full CPU hours are separate, not attributed study consumption.',
          'Interactive model verification, analysis and report writing share the controller; exclusive per-task CPU usage is unavailable.',
          'Current RUNNING usage is a timestamped partial snapshot, not final cost.',
          'Reported model tokens omit unreturned/aborted generations and unlogged warmup/probe tokens; allocation cost still includes them.'])
    gpu_groups=Counter()
    for row in rows:
        typed=row['gpu_types'] or ({'unspecified':row['allocated_gpus']} if row['allocated_gpus'] else {})
        for kind,count in typed.items():gpu_groups[(row['version'],row['mode'],row['scope'],kind)]+=count*row['elapsed_seconds']
    csv_write(out/'summary_by_gpu_type.csv',[dict(version=k[0],mode=k[1],scope=k[2],gpu_type=k[3],allocated_gpu_hours=v/3600) for k,v in sorted(gpu_groups.items())])
    csv_write(out/'allocations.csv',rows);csv_write(out/'summary_by_mode.csv',grouped);csv_write(out/'request_ceilings.csv',reservations)
    csv_write(out/'startup_intervals.csv',warmups);csv_write(out/'attempt_model_usage.csv',[r for a in attempts for r in a['model_rows']])
    manifest['outputs']={f.name:sha(f) for f in out.glob('*.csv')}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(out=str(out),study_gpu_hours=manifest['study_allocated_gpu_hours'],study_cpu_hours=manifest['study_allocated_cpu_hours'],
        shared_controller_cpu_hours=manifest['shared_controller_allocation_cpu_hours'],requeued_gpu_seconds=manifest['requeued_allocation_gpu_seconds'],
        jobs=len(inv['jobs']),allocations=len(rows),missing=missing,live=manifest['live_allocation_records'])))


if __name__=='__main__':main()
