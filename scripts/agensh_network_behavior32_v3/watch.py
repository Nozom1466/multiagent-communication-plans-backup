"""External controller; deliberately outside the formal source freeze.

Default is observation only. --execute enables gated certification/submission;
--once performs exactly one cycle. No git push, cancellation, or diagnosis clear.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

import main_run
import main_submit


class ControllerRestart(BaseException):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def file_stamp(path):
    path=Path(path)
    try: stat=path.stat()
    except FileNotFoundError:return None
    return dict(path=str(path.resolve()),size=stat.st_size,mtime_ns=stat.st_mtime_ns,
                inode=stat.st_ino,device=stat.st_dev)


def scheduler_fingerprint(snapshot):
    jobs=sorted(snapshot['jobs'],key=lambda row:row['id'])
    fields=('id','name','state','gpu','own','mode','shard','array_id','composition_index')
    arrays={aid:{k:info.get(k) for k in ('throttle','comment')} for aid,info in snapshot['arrays'].items()}
    return digest(dict(jobs=[{k:row.get(k) for k in fields} for row in jobs],arrays=arrays))


class Controller:
    def __init__(self,out=None,state_dir=None,backend=main_run,submitter=main_submit,clock=time.time,cap=24):
        self.out=Path(out or backend.OUT)
        # Logical OUT follows the operator's group-storage symlink. ROOT always
        # comes from the runner, never from resolving this storage directory.
        self.state_dir=Path(state_dir or self.out/'controller')
        self.backend=backend;self.submitter=submitter;self.clock=clock;self.cap=cap
        path=self.state_dir/'state.json'
        self.state=backend.read(path) if path.exists() else dict(schema_version=1,marker_cache={},errors={},actions={})
        self.events=[]
        self.manifest_cache={}

    def _event(self,kind,**payload):
        self.events.append(dict(at=self.clock(),kind=kind,**payload))

    def _error(self,scope,error):
        key=digest(dict(scope=scope,type=type(error).__name__,message=str(error)))
        known=self.state['errors'].get(key)
        if known is None:
            known=dict(scope=scope,type=type(error).__name__,message=str(error),first_at=self.clock(),count=0)
            self.state['errors'][key]=known
            self._event('distinct_exception',fingerprint=key,**known)
        known['count']+=1;known['last_at']=self.clock()
        return key

    def _load(self,name):
        path=self.out/name;stamp=file_stamp(path)
        if stamp is None:raise FileNotFoundError(path)
        old=self.manifest_cache.get(name)
        if old is None or old[0]!=stamp:
            self.manifest_cache[name]=(stamp,self.backend.read(path))
        return self.manifest_cache[name][1]

    def _completed(self,mode,cases,frozen):
        completed=set();failures=[]
        for case in cases:
            key=mode+'/'+case['id'];home=self.out/mode/'episodes'/case['id'];marker=home/'DONE.json'
            stamp=file_stamp(marker);cached=self.state['marker_cache'].get(key)
            if stamp is None:
                if cached is not None:
                    failures.append(self._error('evidence:'+key,ValueError('Previously accepted completion marker disappeared')))
                continue
            if cached and cached['stamp']==stamp and cached['freeze']==frozen:
                completed.add(case['id']);continue
            try:
                if not self.backend.valid_done(home,frozen):continue
                self.state['marker_cache'][key]=dict(stamp=stamp,freeze=frozen,marker_sha256=self.backend.sha(marker))
                completed.add(case['id'])
            except Exception as error:
                failures.append(self._error('evidence:'+key,error))
        return completed,failures

    def _diagnoses(self,mode,shards):
        return [s['id'] for s in shards if (self.out/mode/'shards'/str(s['id'])/'diagnosis_required.json').exists()]

    def _due(self,action,fingerprint):
        previous=self.state['actions'].get(action)
        return previous is None or previous['fingerprint']!=fingerprint or self.clock()-previous['at']>=900

    def _authorize(self,frozen,main=False):
        if self.backend.verify_freeze()!=frozen:
            raise ValueError('Current source freeze differs from observed registration')
        self.backend.verify_model_certificate()
        if main:self.backend.verify_pilot_certificate(frozen)

    def _action(self,name,fingerprint,call):
        self.state['actions'][name]=dict(at=self.clock(),fingerprint=fingerprint)
        try:
            result=call()
            self._event('action_completed',action=name,
                        summary={k:v for k,v in result.items() if k in ('passed','complete','registered','mode','read_only')} if isinstance(result,dict) else {})
            return result,None
        except Exception as error:
            key=self._error('action:'+name,error)
            self.state['actions'][name]['error']=key
            return None,key

    def step(self,execute=False):
        result=dict(at=self.clock(),execute=execute,status='awaiting_source_freeze',pending_is_normal=True)
        freeze_path=self.out/'freeze.json'
        if not freeze_path.exists():
            return self._finish(result,execute)
        frozen=self.backend.sha(freeze_path)
        previous=self.state.get('freeze')
        if previous and previous!=frozen:
            result.update(status='hold_source_changed',reason='Controller is bound to another immutable source; operator must register/migrate explicitly.')
            return self._finish(result,execute)
        self.state['freeze']=frozen;result['freeze']=frozen
        try:
            plan=self._load('allocation_plan.json')
            manifests={mode:self._load(mode+'_manifest.json') for mode in ('pilot','main')}
            completed={};integrity_errors=[]
            for mode in ('pilot','main'):
                completed[mode],errors=self._completed(mode,manifests[mode]['cases'],frozen)
                integrity_errors.extend(errors)
            result['counts']={mode:dict(registered=len(manifests[mode]['cases']),accepted_markers=len(completed[mode]),
                pending=len(manifests[mode]['cases'])-len(completed[mode])) for mode in ('pilot','main')}
            result['counts_are_cached_observations']=True
            diagnoses={mode:self._diagnoses(mode,plan[mode]) for mode in ('pilot','main')}
            result['diagnosis_shards']=diagnoses
            if integrity_errors:
                result.update(status='hold_evidence_integrity',exception_fingerprints=integrity_errors)
                return self._finish(result,execute)
            failure=self.out/'pilot_diagnostic_failure.json'
            if failure.exists():
                result.update(status='hold_pilot_diagnostics',failure_certificate=str(failure),
                    reason='Preserve all pilot outcomes; no automatic retry, task-success filtering, or diagnosis clearing.')
                return self._finish(result,execute)
            certificate=self.out/'pilot_certificate.json'
            if not certificate.exists():
                if len(completed['pilot'])==len(manifests['pilot']['cases']):
                    if diagnoses['pilot']:
                        result['status']='pilot_complete_awaiting_diagnosis'
                        return self._finish(result,execute)
                    fingerprint=digest(dict(freeze=frozen,markers={key:value['marker_sha256'] for key,value in self.state['marker_cache'].items() if key.startswith('pilot/')}))
                    result['status']='pilot_ready_to_certify'
                    if execute and self._due('certify',fingerprint):
                        def certify():
                            self._authorize(frozen)
                            return self.backend.certify()
                        _,error=self._action('certify',fingerprint,certify)
                        result['status']='pilot_certified' if error is None else 'pilot_certification_diagnosis'
                    return self._finish(result,execute)
                mode='pilot'
            else:
                mode='main'
            result['phase']=mode
            if mode=='main' and len(completed['main'])==len(manifests['main']['cases']):
                fingerprint=digest(dict(freeze=frozen,markers={key:value['marker_sha256'] for key,value in self.state['marker_cache'].items() if key.startswith('main/')}))
                if self.state.get('final_verification')==fingerprint:
                    result['status']='execution_complete_verified'
                else:
                    result['status']='all_main_markers_present_verification_pending'
                    if execute and self._due('final_verify',fingerprint):
                        def final_verify():
                            self._authorize(frozen,main=True)
                            return self.backend.status('main')
                        summary,error=self._action('final_verify',fingerprint,final_verify)
                        if error is None and summary['complete']==summary['registered']==len(manifests['main']['cases']):
                            self.state['final_verification']=fingerprint
                            result['status']='execution_complete_verified'
                            self.backend.write(self.state_dir/'execution_complete.json',dict(at=self.clock(),freeze=frozen,verification=summary,
                                note='Execution complete; scientific analysis/reporting is a separate task.'))
                return self._finish(result,execute)
            snapshot=self.submitter.scheduler_snapshot()
            scheduler_key=scheduler_fingerprint(snapshot)
            complete_shards=[s['id'] for s in plan[mode] if all(cid in completed[mode] for cid in s['case_ids'])]
            light=self.submitter.build_plan(plan,snapshot,mode,self.cap,complete_shards,frozen,diagnoses[mode])
            result['submission_preview']={key:light[key] for key in ('other_running_user_gpu_estimate','existing_own_committed_gpu',
                'new_available_gpu','planned_concurrent_gpu','active_shards','unsubmitted_pending_shards','diagnosis_shards')}
            result['status']='pending_or_running'
            if light['arrays']:
                result['status']='eligible_shards_waiting_for_submission'
                if execute and self._due('submit:'+mode,scheduler_key):
                    def submit():
                        self._authorize(frozen,main=(mode=='main'))
                        # Frozen submitter performs its full evidence audit,
                        # locked scheduler recheck, and final duplicate/cap check.
                        return self.submitter.submit(mode,self.cap,execute=True)
                    submitted,error=self._action('submit:'+mode,scheduler_key,submit)
                    result['status']='submission_diagnosis' if error else 'pending_or_running'
                    if not error:result['submitted_arrays']=len(submitted.get('records',[]))
                elif execute:
                    result['status']='submission_throttled_until_scheduler_change_or15min'
        except Exception as error:
            result.update(status='controller_exception_observed',exception_fingerprint=self._error('observation',error))
        return self._finish(result,execute)

    def _finish(self,result,execute):
        self.state['last_observation']=result
        if execute:self.save()
        return result

    def save(self):
        self.state_dir.mkdir(parents=True,exist_ok=True)
        self.backend.write(self.state_dir/'state.json',self.state)
        if self.events:
            path=self.state_dir/'events.jsonl'
            with path.open('a',encoding='utf-8') as stream:
                for event in self.events:stream.write(json.dumps(event,sort_keys=True)+'\n')
                stream.flush();os.fsync(stream.fileno())
            self.events.clear()


def request_restart(signum,frame):
    raise ControllerRestart('Controller allocation ending; retain state and requeue this controller only')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--execute',action='store_true',help='Enable real certification/submission after independent gates')
    parser.add_argument('--interval',type=int,default=60)
    parser.add_argument('--cap',type=int,default=24)
    args=parser.parse_args()
    if not 1<=args.interval<=60:parser.error('--interval must be1..60seconds')
    if args.cap<1:parser.error('--cap must be positive')
    controller=Controller(cap=args.cap)
    lock=None
    if args.execute:
        if not main_run.OUT.exists():parser.error('Explicitly prepare the registered study before an executing controller')
        controller.state_dir.mkdir(parents=True,exist_ok=True)
        lock=(controller.state_dir/'lock').open('ab')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGUSR1,request_restart)
    try:
        while True:
            result=controller.step(execute=args.execute)
            print(json.dumps(result,ensure_ascii=False),flush=True)
            if args.once or result['status']=='execution_complete_verified':break
            time.sleep(args.interval)
    except ControllerRestart:
        if args.execute:controller.save()
        return 75
    finally:
        if lock:lock.close()
    return 0


if __name__=='__main__':sys.exit(main())
