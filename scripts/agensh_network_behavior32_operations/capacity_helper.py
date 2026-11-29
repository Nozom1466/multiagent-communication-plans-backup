"""Fill existing registered main-v3 arrays without changing frozen execution.

Dry-run by default. The sole optional scheduler mutation is a monotone increase
of ArrayTaskThrottle for an exactly authenticated main array. No submissions,
cancellations, priorities, resources, wall times, or pilot arrays are changed.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import fcntl
import getpass
import hashlib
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
VERSION = ROOT/'scripts/agensh_network_behavior32_v3'
OUT = ROOT/'results/agensh/network_behavior32/main-v3'
PREFIX = 'nb32-main-v3'
ACTIVE = {'RUNNING','COMPLETING','CONFIGURING','SUSPENDED','RESIZING','STAGE_OUT'}
QOS = 'preempt_qos'
STOP = False


class SnapshotUnavailable(RuntimeError):
    """A read-only scheduler observation failed; no stale plan may execute."""


def require(ok, reason):
    if not ok: raise ValueError(reason)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()


def read(path): return json.loads(Path(path).read_text())


def stamp(path):
    s=Path(path).stat()
    return tuple(getattr(s,k) for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns'))


def record(directory, kind, data):
    directory.mkdir(parents=True, exist_ok=True)
    path=directory/(str(time.time_ns())+'-'+uuid.uuid4().hex[:8]+'-'+kind+'.json')
    with path.open('x') as f:
        json.dump(data,f,indent=2,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
    return path


def query(command):
    process=subprocess.run(command,text=True,capture_output=True,check=False)
    if process.returncode:
        raise SnapshotUnavailable('Read-only scheduler query failed: '+process.stderr.strip())
    return process.stdout


def gpu_count(text,nodes):
    entries=re.findall(r'(?:gres/)?gpu(?::([^,:()]+))?:(\d+)',text,re.I)
    require(entries or 'gpu' not in text.lower(),'Unknown GPU resource syntax')
    generic=[int(n) for kind,n in entries if not kind]
    typed=sum(int(n) for kind,n in entries if kind)
    return max(generic+[typed])*max(1,int(nodes))


def qos_limits(raw):
    rows=[line.strip().rstrip('|').split('|') for line in raw.splitlines() if line.strip()]
    require(len(rows)==1 and rows[0][0]==QOS,'Unexpected QoS response')
    _, jobs, submitted, tres=rows[0]
    require((int(jobs),int(submitted),tres)==(24,100,'gres/gpu=24'),'QoS limits changed; review before changing arrays')
    return dict(running_jobs=24,submitted_jobs=100,gpus=24)


def total_tres_gpu(text):
    require(text not in {'','(null)','N/A'},'No total-job GPU allocation evidence')
    values=dict(x.split('=',1) for x in text.split(',') if '=' in x)
    typed=[int(v) for k,v in values.items() if k.startswith('gres/gpu:')]
    generic=int(values['gres/gpu']) if 'gres/gpu' in values else None
    require(generic is None or not typed or generic==sum(typed),'Generic/typed allocation GPUs disagree')
    return generic if generic is not None else sum(typed)


def allocation_headers(raw):
    # --oneliner does not escape newlines inside SubmitLine. Continuation text
    # is not another allocation; an additional actual header remains ambiguous.
    return [line for line in raw.splitlines() if re.match(r'^\s*JobId=\d+(?:_\d+)?(?:\s|$)',line)]


def header_fields(line,before_submitline=False):
    if before_submitline:
        line=re.split(r'\sSubmitLine=',line,maxsplit=1)[0]
    pairs=re.findall(r'(?:^|\s)([A-Za-z][A-Za-z0-9_]*)=(\S+)',line)
    require(len({k for k,v in pairs})==len(pairs),'Duplicate/conflicting allocation metadata fields')
    return dict(pairs)


def bind_other_allocation(job,raw,user):
    lines=allocation_headers(raw);require(len(lines)==1,'Ambiguous unrelated allocation headers')
    # All fields needed for unrelated allocation accounting precede SubmitLine;
    # embedded command tokens must never overwrite those authoritative fields.
    info=header_fields(lines[0],before_submitline=True)
    parts=job['id'].split('_')
    identity=(info.get('JobId')==parts[0]) if len(parts)==1 else (
        info.get('ArrayJobId')==parts[0] and info.get('ArrayTaskId')==parts[1])
    require(identity and info.get('UserId','').split('(')[0]==user,'Unrelated allocation identity changed')
    require(info.get('QOS')==job['qos'],'Unrelated QoS changed during snapshot')
    actual=info.get('AllocTRES','(null)')
    if actual not in {'','(null)','N/A'}:
        job.update(gpu=total_tres_gpu(actual),gpu_count_source='total_job_AllocTRES',allocation_tres=actual)
    else:
        # Configuring/completing allocation metadata may be transient. Reserving
        # the total requested GPUs is conservative; never treat missing as zero.
        requested=info.get('ReqTRES','(null)')
        job.update(gpu=total_tres_gpu(requested),gpu_count_source='conservative_total_job_ReqTRES_fallback',allocation_tres=actual)
    job['allocation_metadata']=raw
    return job


def successful_arrays(directory,frozen):
    arrays={}
    for path in sorted(directory.glob('*.json')):
        data=read(path)
        for item in data.get('records',[]):
            if item.get('mode',data.get('mode'))!='main' or item.get('returncode')!=0: continue
            require(item.get('freeze')==frozen,'Foreign successful main submission freeze')
            hit=re.fullmatch(r'(\d+)(?:;[^\s;]+)?',item.get('stdout',''))
            require(hit is not None,'Successful array lacks exact scheduler ID')
            aid=hit[1]; require(aid not in arrays,'Duplicate successful array registration')
            arrays[aid]=dict(composition_index=item['composition_index'],K=item['K'],shards=item['shards'],
                source=str(path),source_sha256=sha(path))
    return arrays


def parse_jobs(raw,user):
    jobs=[]
    for line in raw.splitlines():
        jid,name,state,gres,nodes,qos,account,owner=line.split('|')
        require(re.fullmatch(r'\d+(?:_\d+)?',jid) is not None,'Queue tasks must be explicitly expanded; unknown identity')
        require(owner==user,'Scheduler returned another user')
        row=dict(id=jid,name=name,state=state,gpu=gpu_count(gres,nodes),qos=qos,account=account,user=owner,own=False)
        hit=re.fullmatch(PREFIX+r'-(pilot|main)-c(\d+)',name)
        if hit:
            task=re.fullmatch(r'(\d+)_(\d+)',jid)
            require(task is not None,'Study array tasks must be fully expanded')
            row.update(own=True,mode=hit[1],composition_index=int(hit[2]),array_id=task[1],shard=int(task[2]))
        jobs.append(row)
    require(len({j['id'] for j in jobs})==len(jobs),'Duplicate queue task')
    return jobs


def authenticate_array(aid,raw,members,registration,shards,frozen,user):
    require(registration is not None,'Array has no successful immutable submission ledger')
    require(all(j['mode']=='main' and j['account']=='cx' and j['qos']==QOS for j in members),'Non-main or foreign allocation')
    ci=registration['composition_index'];k=registration['K'];allowed=set(registration['shards'])
    require(len(allowed)==len(registration['shards']),'Repeated registered array task')
    require(all(s in shards and shards[s]['composition_index']==ci and shards[s]['K']==k for s in allowed),'Ledger differs from frozen allocation')
    require(all(j['shard'] in allowed and j['composition_index']==ci and j['gpu']==k for j in members),'Live task differs from registered shard/K')
    fields=[header_fields(line) for line in allocation_headers(raw)]
    require(fields,'Empty array metadata')
    require(len({info.get('JobId') for info in fields})==len(fields),'Duplicate/conflicting array allocation headers')
    throttles=set()
    for info in fields:
        require(info.get('ArrayJobId')==aid,'Array ID changed')
        require(info.get('JobName')==PREFIX+'-main-c'+str(ci),'Array name changed')
        require(info.get('Comment')==PREFIX+'/main/'+frozen,'Array freeze comment changed')
        require(info.get('UserId','').split('(')[0]==user and info.get('Account')=='cx' and info.get('QOS')==QOS,'Array ownership changed')
        require(info.get('Command')==str(VERSION/'main_worker.sh') and info.get('WorkDir')==str(ROOT),'Array worker path changed')
        require(info.get('Partition')=='preempt' and info.get('TimeLimit')=='04:00:00','Array partition/time changed')
        require(info.get('NumNodes')=='1' and info.get('NumCPUs')=='16','Array host allocation changed')
        tres=dict(v.split('=',1) for v in info.get('ReqTRES','').split(',') if '=' in v)
        require(tres.get('cpu')=='16' and tres.get('mem') in {'160G','163840M'} and tres.get('gres/gpu')==str(k),'Array CPU/memory/GPU request changed')
        require(info.get('TresPerNode','').lower()=='gres/gpu:l40s:'+str(k),'Array GPU type changed')
        if 'ArrayTaskThrottle' in info: throttles.add(int(info['ArrayTaskThrottle']))
    require(len(throttles)<=1,'Inconsistent array throttle metadata')
    throttle=next(iter(throttles)) if throttles else 0
    require(throttle>=0,'Negative throttle')
    return dict(throttle=throttle,K=k,composition_index=ci,registration=registration,raw=raw)


def scheduler_snapshot(registrations,shards,frozen):
    user=getpass.getuser()
    raw=query(['squeue','--user',user,'--noheader','--array','--format=%i|%j|%T|%b|%D|%q|%a|%u'])
    jobs=parse_jobs(raw,user)
    # A completed pilot process can remain briefly in COMPLETING. Reserve its
    # actual GPU/job occupancy as other work; never authenticate or change it.
    for job in jobs:
        if job.get('mode')=='pilot': job['own']=False
        if not job['own'] and job['state'] in ACTIVE:
            bind_other_allocation(job,query(['scontrol','show','job',job['id'],'--oneliner']),user)
    arrays={}
    for aid in sorted({j['array_id'] for j in jobs if j['own']}):
        detail=query(['scontrol','show','job',aid,'--oneliner'])
        arrays[aid]=authenticate_array(aid,detail,[j for j in jobs if j.get('array_id')==aid and j['own']],
            registrations.get(aid),shards,frozen,user)
    qos_raw=query(['sacctmgr','-nP','show','qos','where','name='+QOS,
        'format=Name,MaxJobsPU,MaxSubmitJobsPU,MaxTRESPU'])
    return dict(at=time.time(),jobs=jobs,arrays=arrays,qos_limits=qos_limits(qos_raw),raw_queue=raw,raw_qos=qos_raw)


def plan_capacity(spec,snapshot,completed=(),diagnosed=()):
    """Pure one-increment plan. No scheduler call, inference or outcome filter."""
    jobs=snapshot['jobs'];arrays=snapshot['arrays'];limits=snapshot['qos_limits']
    require(limits==dict(running_jobs=24,submitted_jobs=100,gpus=24),'Unexpected planning limits')
    active={j['shard'] for j in jobs if j['own']}
    completed=set(completed);diagnosed=set(diagnosed)
    committed_gpu=committed_jobs=0;details=[]
    for aid,info in arrays.items():
        members=[j for j in jobs if j['own'] and j['array_id']==aid]
        running=sum(j['state'] in ACTIVE for j in members)
        limit=info['throttle'] or len(members)
        committed=max(running,min(limit,len(members)))
        committed_gpu+=committed*info['K'];committed_jobs+=committed
        details.append(dict(array_id=aid,K=info['K'],composition_index=info['composition_index'],
            throttle=info['throttle'],live_tasks=len(members),running_tasks=running,committed_tasks=committed,
            has_pending=any(j['state']=='PENDING' for j in members),
            diagnosed=any(j['shard'] in diagnosed for j in members)))
    other_gpu=sum(j['gpu'] for j in jobs if not j['own'] and j['state'] in ACTIVE)
    other_qos_jobs=sum(j['qos']==QOS and j['state'] in ACTIVE for j in jobs if not j['own'])
    submitted=sum(j['qos']==QOS for j in jobs)
    gpu_room=max(0,24-other_gpu-committed_gpu)
    running_job_room=max(0,24-other_qos_jobs-committed_jobs)
    submission_room=max(0,100-submitted)
    groups=defaultdict(list)
    for shard in spec['main']:
        if shard['id'] not in active|completed|diagnosed:groups[shard['composition_index']].append(shard)
    new=[dict(composition_index=ci,K=members[0]['K'],tasks=len(members),
        fits_submission_room=len(members)<=submission_room,
        fits_concurrency=members[0]['K']<=gpu_room and running_job_room>0)
        for ci,members in sorted(groups.items())]
    result=dict(at=snapshot['at'],other_running_gpu=other_gpu,own_committed_gpu=committed_gpu,
        other_running_qos_jobs=other_qos_jobs,own_committed_jobs=committed_jobs,
        qos_submitted_tasks=submitted,gpu_headroom=gpu_room,running_job_headroom=running_job_room,
        submitted_job_headroom=submission_room,active_shards=len(active),completed_shards=len(completed),
        diagnosed_shards=sorted(diagnosed),unsubmitted_eligible_shards=sum(g['tasks'] for g in new),
        new_arrays=new,arrays=details,change=None)
    if any(g['fits_submission_room'] and g['fits_concurrency'] for g in new):
        result['status']='defer_to_frozen_submitter';return result
    if new and any(g['fits_submission_room'] for g in new):
        result['status']='retain_capacity_for_new_array';return result
    reason='all_remaining_eligible_shards_already_queued' if not new else 'all_new_full_arrays_exceed_observed_qos_submission_room'
    eligible=[a for a in details if a['throttle']>0 and a['throttle']<a['live_tasks'] and a['has_pending']
        and not a['diagnosed'] and a['K']<=gpu_room and running_job_room>0]
    if not eligible:
        result['status']='no_safe_existing_array_increment';return result
    # Resource-based deterministic fairness, no model outcomes or speed estimates.
    chosen=min(eligible,key=lambda a:(a['committed_tasks']*a['K'],a['composition_index'],int(a['array_id'])))
    new_throttle=max(chosen['throttle'],chosen['running_tasks'])+1
    if new_throttle>chosen['live_tasks']:
        result['status']='no_safe_existing_array_increment';return result
    result.update(status='raise_existing_array',reason=reason,
        change=dict(array_id=chosen['array_id'],old=chosen['throttle'],new=new_throttle,K=chosen['K'],
            command=['scontrol','update','JobId='+chosen['array_id'],'ArrayTaskThrottle='+str(new_throttle)]))
    return result


class Guard:
    def __init__(self,backend,expected_freeze,expected_source):
        self.backend=backend;self.expected_freeze=expected_freeze;self.expected_source=expected_source
        self.bound=None;self.marker_cache={}

    def ready(self):
        if self.bound is not None:
            require(sha(__file__)==self.expected_source,'Helper source changed; stop helper')
            require(all(stamp(p)==old for p,old in self.bound.items()),'Bound source/pilot evidence changed; stop helper')
            return True
        if not (OUT/'pilot_certificate.json').is_file():return False
        require(sha(__file__)==self.expected_source,'Helper source differs from explicit expected SHA')
        frozen=self.backend.verify_freeze()
        require(frozen==self.expected_freeze,'Runtime source freeze differs from expected')
        cert=self.backend.verify_pilot_certificate(frozen)  # once per process, after all80
        freeze=read(OUT/'freeze.json')
        paths=[ROOT/p for p in freeze['files']]+[Path(p) for p in freeze.get('metric_runtime_sources',{})]
        paths += [Path(__file__),OUT/'freeze.json',OUT/'pilot_certificate.json']
        for cid in cert['markers']:
            done=OUT/'pilot/episodes'/cid/'DONE.json';marker=read(done);paths.append(done)
            paths += [done.parent/marker['attempt']/name for name in marker['files']]
        self.bound={str(p):stamp(p) for p in paths}
        return True

    def completed_shards(self,spec):
        """Reuse controller-validated markers, rebinding actual DONE bytes only."""
        state_path=OUT/'controller/state.json'
        if not state_path.exists():return []
        state=read(state_path)
        require(state.get('freeze')==self.expected_freeze,'Controller completion cache has another freeze')
        accepted=set()
        for key,entry in state.get('marker_cache',{}).items():
            if not key.startswith('main/'):continue
            cid=key.split('/',1)[1];require(Path(cid).name==cid,'Unsafe cached case ID')
            path=OUT/'main/episodes'/cid/'DONE.json'
            require(entry.get('freeze')==self.expected_freeze,'Foreign cached completion')
            now=stamp(path);cached=self.marker_cache.get(cid)
            if cached!=(now,entry['marker_sha256']):
                require(sha(path)==entry['marker_sha256'],'Validated DONE changed')
                value=read(path);require(value['id']==cid and value['freeze']==self.expected_freeze,'Foreign DONE identity')
                self.marker_cache[cid]=(now,entry['marker_sha256'])
            accepted.add(cid)
        return [s['id'] for s in spec['main'] if all(cid in accepted for cid in s['case_ids'])]


@contextmanager
def submission_lock():
    with (OUT/'submissions/lock').open('ab') as handle:
        try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            yield False;return
        try:yield True
        finally:fcntl.flock(handle,fcntl.LOCK_UN)


def cycle(guard,spec,directory,execute=False):
    if not guard.ready():return dict(status='waiting_for_full_pilot_certificate')
    shards={s['id']:s for s in spec['main']}
    require(len(shards)==180,'Frozen registration must contain all180 shards')
    with submission_lock() as locked:
        if not locked:return dict(status='submission_lock_busy')
        completed=guard.completed_shards(spec)
        records=[]
        for iteration in range(24):
            if STOP:break
            guard.ready()
            diagnosed=[sid for sid in shards if (OUT/'main/shards'/str(sid)/'diagnosis_required.json').exists()]
            registrations=successful_arrays(OUT/'submissions',guard.expected_freeze)
            snapshot=scheduler_snapshot(registrations,shards,guard.expected_freeze)
            plan=plan_capacity(spec,snapshot,completed,diagnosed)
            if not execute or plan['change'] is None:
                record(directory,'observation',dict(plan=plan,snapshot=snapshot,execute=execute,
                    helper_sha256=guard.expected_source,freeze=guard.expected_freeze))
                return dict(status=plan['status'],changes=records,plan=plan)
            # This fresh snapshot includes exact ownership checks. The shared
            # lock excludes our submitter; Slurm remains authoritative for
            # races with unrelated jobs. Recheck source just before mutation.
            guard.ready();change=plan['change']
            fresh=scheduler_snapshot(registrations,shards,guard.expected_freeze)
            fresh_diagnosed=[sid for sid in shards if (OUT/'main/shards'/str(sid)/'diagnosis_required.json').exists()]
            fresh_plan=plan_capacity(spec,fresh,completed,fresh_diagnosed)
            members=lambda s:sorted(j['id'] for j in s['jobs'] if j.get('array_id')==change['array_id'] and j['own'])
            if fresh_plan['change']!=change or members(fresh)!=members(snapshot):
                record(directory,'stale-plan',dict(before=plan,after=fresh_plan,snapshot=fresh))
                return dict(status='fresh_scheduler_or_diagnosis_changed_no_update',changes=records)
            snapshot=fresh;plan=fresh_plan
            target_shards=[j['shard'] for j in snapshot['jobs'] if j.get('array_id')==change['array_id'] and j['own']]
            if any((OUT/'main/shards'/str(sid)/'diagnosis_required.json').exists() for sid in target_shards):
                return dict(status='target_diagnosis_appeared_no_update',changes=records)
            intent=record(directory,'intent',dict(plan=plan,snapshot=snapshot,
                helper_sha256=guard.expected_source,freeze=guard.expected_freeze,at=time.time()))
            if STOP:
                record(directory,'shutdown-before-update',dict(intent=str(intent),at=time.time(),scheduler_mutation_performed=False))
                return dict(status='shutdown_before_update',changes=records)
            response=subprocess.run(change['command'],text=True,capture_output=True,check=False)
            result=dict(intent=str(intent),intent_sha256=sha(intent),command=change['command'],
                returncode=response.returncode,stdout=response.stdout,stderr=response.stderr,at=time.time())
            if response.returncode==0:
                try:
                    after=scheduler_snapshot(registrations,shards,guard.expected_freeze)
                    observed=after['arrays'].get(change['array_id'])
                    result['post_snapshot']=after
                    after_diagnosed=[sid for sid in shards if (OUT/'main/shards'/str(sid)/'diagnosis_required.json').exists()]
                    result['post_plan']=plan_capacity(spec,after,completed,after_diagnosed)
                    result['requested_throttle_observed']=observed is not None and observed['throttle']==change['new']
                    result['array_no_longer_live']=observed is None
                except Exception as error:
                    result['post_observation_error']=str(error)
            # No rollback/decrease: changes are monotone and do not kill workers.
            record(directory,'result',result);records.append(result)
            if response.returncode:return dict(status='update_failed_preserved_no_retry_this_cycle',changes=records)
            if result.get('post_observation_error') or (not result.get('requested_throttle_observed') and not result.get('array_no_longer_live')):
                return dict(status='post_update_changed_or_unavailable_stop_cycle',changes=records)
            post=result['post_plan']
            if post['other_running_gpu']+post['own_committed_gpu']>24 or post['other_running_qos_jobs']+post['own_committed_jobs']>24:
                return dict(status='observed_capacity_race_stop_cycle_no_rollback',changes=records)
        return dict(status='cycle_bound_or_shutdown',changes=records)


def shutdown(signum,frame):
    global STOP
    STOP=True


def validate_records_path(path):
    destination=Path(path).resolve();allowed=(OUT/'operations/capacity').resolve()
    require(destination==allowed or allowed in destination.parents,
        'Throttle journals must stay under main-v3/operations/capacity, outside scheduler submission ledgers and raw results')
    return destination


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--watch',action='store_true')
    parser.add_argument('--interval',type=int,default=60)
    parser.add_argument('--expected-freeze',required=True)
    parser.add_argument('--expected-source-sha256')
    parser.add_argument('--records',type=Path,required=True)
    args=parser.parse_args()
    args.records=validate_records_path(args.records)
    require(1<=args.interval<=60,'Interval must be1..60 seconds')
    require(re.fullmatch('[0-9a-f]{64}',args.expected_freeze) is not None,'Expected freeze must be a SHA256')
    require(not args.execute or args.expected_source_sha256,'Execute requires explicit helper source SHA')
    expected=args.expected_source_sha256 or sha(__file__)
    sys.path.insert(0,str(VERSION));import main_run
    guard=Guard(main_run,args.expected_freeze,expected)
    spec=read(OUT/'allocation_plan.json')
    require(sha(OUT/'allocation_plan.json')==read(OUT/'freeze.json')['files'][str((OUT/'allocation_plan.json').relative_to(ROOT))],
        'Allocation plan not bound to frozen source')
    signal.signal(signal.SIGUSR1,shutdown)
    record(args.records,'start',dict(at=time.time(),argv=sys.argv,execute=args.execute,
        helper_sha256=expected,freeze=args.expected_freeze,job=os.getenv('SLURM_JOB_ID')))
    while not STOP:
        try:result=cycle(guard,spec,args.records,args.execute)
        except SnapshotUnavailable as error:
            result=dict(status='scheduler_snapshot_unavailable_no_stale_update',error=str(error))
            record(args.records,'snapshot-unavailable',result)
        print(json.dumps(result),flush=True)
        if result.get('plan',{}).get('completed_shards')==180:break
        if not args.watch:break
        until=time.monotonic()+args.interval
        while not STOP and time.monotonic()<until:time.sleep(min(1,until-time.monotonic()))
    if STOP:raise SystemExit(75)


if __name__=='__main__':main()
