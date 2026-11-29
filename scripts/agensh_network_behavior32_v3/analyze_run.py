"""Read-only batch analysis controller; no inference, retries, or submissions.

Only accepted DONE-selected attempts enter features. Partial formal cohorts get
extraction only. Full formal estimates and figures require every registered case.
All code and evidence are bound to a source-versioned analysis directory.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
START_SELF=Path(__file__).read_bytes()
MODULE_FILES=('analyze_run.py','analysis_worker.sh','analysis_extract.py','environment_features.py',
    'analysis_primary.py','analysis_describe.py','analysis_policy.py','analysis_own_task.py','render_figures.py',
    'main_run.py','main_design.py','calibrate.py','main_audit.py','audit_calibration.py')
EXPECTED={'pilot':80,'main':12060}


class AnalysisInterrupted(BaseException):pass


def interrupt(signum,frame):raise AnalysisInterrupted('Analysis worker advance/termination signal')


def require(ok,message):
    if not ok:raise ValueError(message)


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def read(path):return json.loads(Path(path).read_text())


def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.partial')
    tmp.write_bytes(canonical(value)+b'\n');os.replace(tmp,path)


def stamp(path):
    try:s=Path(path).stat()
    except FileNotFoundError:return None
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]


def evidence_stamps(attempt,evidence):
    attempt=Path(attempt).resolve()
    paths=[attempt/name for name in sorted(set(evidence)|{'main_audit.json'})]
    paths += [p/'DONE.json' for p in (attempt,attempt.parent,attempt.parent.parent)]
    return {str(path):stamp(path) for path in paths}


def unique_name():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]


class SourceGuard:
    """Capture before application imports; never re-label old imports as new code."""
    def __init__(self,paths=None):
        paths=paths or [HERE/name for name in MODULE_FILES]+[
            ROOT/'scripts/agensh_handoff32/common.py',ROOT/'scripts/agensh_handoff32/run.py',
            ROOT/'experiments/agensh/network_behavior32/SECONDARY_ROLE_TASK_ADDENDUM.md']
        self.bytes={str(Path(p).resolve()):Path(p).read_bytes() for p in paths}
        if str(Path(__file__).resolve()) in self.bytes:
            require(self.bytes[str(Path(__file__).resolve())]==START_SELF,'Controller source changed during startup')
        self.hashes={p:hashlib.sha256(data).hexdigest() for p,data in self.bytes.items()}
        self.environment=dict(python=sys.version,executable=str(Path(sys.executable).resolve()),
            packages={name:importlib.metadata.version(name) for name in ('numpy','matplotlib')})
        self.fingerprint=hashlib.sha256(canonical(dict(files=self.hashes,environment=self.environment))).hexdigest()
    def assert_current(self):
        require(all(Path(path).is_file() and sha(path)==digest for path,digest in self.hashes.items()),
                'Analysis source changed after capture; preserve this version and start a new worker')
        require(all(importlib.metadata.version(name)==version for name,version in self.environment['packages'].items()),
                'Analysis package versions changed after capture')
    def snapshot(self,home):
        home=Path(home);home.mkdir(parents=True,exist_ok=True)
        for path,data in self.bytes.items():
            relative=Path(path).relative_to(ROOT) if ROOT in Path(path).parents else Path(path).name
            target=home/'source'/relative;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():require(target.read_bytes()==data,'Analysis source snapshot changed')
            else:
                with target.open('xb') as f:f.write(data)
        metadata=dict(fingerprint=self.fingerprint,source_sha256=self.hashes,environment=self.environment)
        target=home/'analysis_source.json'
        if target.exists():require(read(target)==metadata,'Existing analysis version metadata differs')
        else:write(target,metadata)
        self.assert_current()


def validate_bundle(path,filename,complete,expected):
    """Validate the output manifest and all explicitly bound input/output files."""
    meta=read(Path(path)/filename)
    if complete:
        require(meta.get('cohort_complete') is True and meta.get('registered_episodes')==expected
                and meta.get('completed_episodes')==expected,'Analysis bundle is not complete: '+filename)
    require(meta.get('output_sha256'),'Analysis bundle lacks output hashes: '+filename)
    for name,digest in meta['output_sha256'].items():
        require(Path(name).name==name,'Unsafe analysis output binding')
        require(sha(Path(path)/name)==digest,'Analysis output changed: '+name)
    for name,digest in meta['source_sha256'].items():require(sha(name)==digest,'Analysis input/source changed: '+name)
    return meta


class Analyzer:
    def __init__(self,backend,extractor,guard,home,modes=('pilot','main'),allow_partial=False,
                 clock=time.time,expected=None):
        self.backend=backend;self.extractor=extractor;self.guard=guard;self.home=Path(home)
        self.out=Path(backend.OUT);self.modes=tuple(modes);self.allow_partial=allow_partial;self.clock=clock
        self.expected=expected or EXPECTED;self.child=None;self.complete_checked=set();self.complete_stamps={}
        self.frozen=backend.verify_freeze();self.guard.assert_current()
        self.registries={};self.registration_hashes={}
        for mode in ('pilot','main'):
            path=self.out/(mode+'_manifest.json');spec=read(path)
            require(len(spec['cases'])==self.expected[mode],'Unexpected registered cohort size')
            require(len({c['id'] for c in spec['cases']})==len(spec['cases']),'Duplicate registered case')
            require(all(Path(c['id']).name==c['id'] for c in spec['cases']),'Unsafe case ID')
            self.registries[mode]=spec;self.registration_hashes[str(path.resolve())]=sha(path)
        state_path=self.home/'state.json'
        self.state=read(state_path) if state_path.exists() else dict(schema_version=1,freeze=self.frozen,
            source_fingerprint=guard.fingerprint,registration_sha256=self.registration_hashes,markers={},modes={})
        require(self.state['freeze']==self.frozen and self.state['source_fingerprint']==guard.fingerprint
            and self.state['registration_sha256']==self.registration_hashes,'Analysis state belongs to another source or registration')
        self.state.setdefault('verified_attempts',{})
    def save(self):write(self.home/'state.json',self.state)
    def check_sources(self):
        self.guard.assert_current()
        require(self.backend.verify_freeze()==self.frozen,'Frozen runtime changed')
        require(all(sha(p)==h for p,h in self.registration_hashes.items()),'Registered manifest changed')
    def scan(self,mode):
        """Small marker stats/bytes only; never hash raw trajectories during polling."""
        accepted={}
        for case in self.registries[mode]['cases']:
            key=mode+'/'+case['id'];path=self.out/mode/'episodes'/case['id']/'DONE.json';st=stamp(path)
            old=self.state['markers'].get(key)
            if st is None:
                require(old is None,'Previously accepted marker disappeared: '+key);continue
            if old is not None and old['stamp']==st:
                accepted[case['id']]=old;continue
            marker=read(path);digest=sha(path)
            require(old is None or old['sha256']==digest,'Immutable accepted marker changed: '+key)
            require(marker.get('id')==case['id'] and marker.get('freeze')==self.frozen,'Foreign accepted marker')
            attempt=marker.get('attempt','')
            require(Path(attempt).name==attempt and attempt.startswith('attempt-'),'Unsafe accepted attempt')
            require(set(marker.get('files',{}))==self.backend.EVIDENCE,'Incomplete acceptance evidence list')
            item=dict(stamp=st,sha256=digest,path=str(path.resolve()),attempt=str((path.parent/attempt).resolve()))
            self.state['markers'][key]=item;accepted[case['id']]=item
        return accepted
    def due(self,mode,accepted,force=False):
        old=self.state['modes'].get(mode,{})
        if old.get('complete'):return False
        known=set(old.get('extracted_ids',[]));current=set(accepted)
        require(known<=current,'Previously extracted accepted cases disappeared')
        new=len(current-known)
        if not current:return False
        if len(current)==self.expected[mode]:return True
        if not self.allow_partial:return False
        return new>0 and (force or new>=25 or self.clock()-old.get('last_extract_at',0)>=900)
    def verify_accepted(self,mode,accepted,full_verify=True):
        attempts=[]
        for registered in self.registries[mode]['cases']:
            cid=registered['id']
            if cid not in accepted:continue
            marker=self.out/mode/'episodes'/cid/'DONE.json'
            require(sha(marker)==accepted[cid]['sha256'],'Accepted marker changed before extraction')
            attempt=Path(accepted[cid]['attempt']);case=self.backend.derive_execution_case(registered,self.frozen)
            binding=dict(attempt=str(attempt.resolve()),case_sha256=hashlib.sha256(canonical(case)).hexdigest(),
                marker_sha256=accepted[cid]['sha256'],freeze=self.frozen,
                evidence_stamps=evidence_stamps(attempt,self.backend.EVIDENCE))
            prior=self.state['verified_attempts'].get(mode+'/'+cid)
            if full_verify or prior!=binding:
                require(self.backend.valid_done(marker.parent,self.frozen),'Accepted case lost validation')
                require(read(attempt/'launch.json').get('caseSpec')==case,'Accepted launch differs from exact registered case')
                require(read(attempt/'outcome.json').get('caseSpec')==case,'Accepted outcome differs from exact registered case')
                require(binding['evidence_stamps']==evidence_stamps(attempt,self.backend.EVIDENCE),'Accepted evidence changed during validation')
                self.state['verified_attempts'][mode+'/'+cid]=binding
            attempts.append(attempt)
        return attempts
    def command(self,name,args,run):
        self.check_sources();stdout=Path(run)/(name+'.stdout.log');stderr=Path(run)/(name+'.stderr.log')
        with stdout.open('wb') as out,stderr.open('wb') as err:
            self.child=subprocess.Popen([sys.executable,str(HERE/(name+'.py')),*map(str,args)],cwd=ROOT,
                stdout=out,stderr=err,start_new_session=True)
            try:code=self.child.wait()
            except BaseException:
                if self.child.poll() is None:
                    os.killpg(self.child.pid,signal.SIGTERM)
                    try:self.child.wait(timeout=10)
                    except subprocess.TimeoutExpired:os.killpg(self.child.pid,signal.SIGKILL);self.child.wait()
                raise
            finally:self.child=None
        self.check_sources();require(code==0,'Analysis stage failed: '+name+'; preserved logs at '+str(run))
    def pipeline(self,mode,features,run):
        manifest=self.out/(mode+'_manifest.json')
        if mode=='main':
            for module,directory in [('analysis_primary','primary'),('analysis_describe','descriptive'),('analysis_policy','policy')]:
                self.command(module,['--manifest',manifest,'--episodes',features/'episodes.csv','--agents',features/'agents.csv','--out',run/directory],run)
                names={'primary':'primary_manifest.json','descriptive':'behavior_manifest.json','policy':'policy_manifest.json'}
                validate_bundle(run/directory,names[directory],True,self.expected[mode])
        secondary=['--features',features,'--manifest',manifest,'--out',run/'secondary']
        if mode=='pilot':secondary.append('--engineering-preview')
        self.command('analysis_own_task',secondary,run)
        validate_bundle(run/'secondary','secondary_own_task_manifest.json',mode=='main',self.expected[mode])
        plots=['--features',features,'--manifest',manifest,'--secondary',run/'secondary','--out',run/'figures']
        if mode=='main':plots += ['--primary',run/'primary','--descriptive',run/'descriptive','--policy',run/'policy']
        else:plots.append('--engineering-preview')
        self.command('render_figures',plots,run)
        figures=read(run/'figures/figure_manifest.json')
        require(figures['completed_episodes']==self.expected[mode],'Figure cohort incomplete')
        require(figures['scientific_result']==(mode=='main') and figures['engineering_preview']==(mode=='pilot'),'Figure cohort mislabelled')
        require(figures['data_cohort']==('formal_main' if mode=='main' else 'pilot'),'Figure data cohort differs')
        for path,digest in figures['source_sha256'].items():require(sha(path)==digest,'Figure source changed')
        for figure in figures['figures']:
            for artifact in figure['outputs'].values():
                require(sha(run/'figures'/artifact['path'])==artifact['sha256'],'Figure artifact changed')
    def extract_and_finish(self,mode,accepted):
        self.check_sources();modehome=self.home/mode;modehome.mkdir(parents=True,exist_ok=True)
        full=len(accepted)==self.expected[mode]
        run=modehome/'runs'/unique_name();run.mkdir(parents=True)
        status=dict(mode=mode,registered_episodes=self.expected[mode],accepted_episodes=len(accepted),partial=not full,
            phase='validating_accepted_sources',started_at=self.clock(),run=str(run),source_fingerprint=self.guard.fingerprint)
        write(modehome/'progress.json',status);write(run/'input_markers.json',{cid:meta['sha256'] for cid,meta in accepted.items()})
        try:
            attempts=self.verify_accepted(mode,accepted,full_verify=full);self.check_sources()
            status['phase']='extracting';write(modehome/'progress.json',status)
            features=modehome/'features';summary=self.extractor(attempts,features,full_verify=full);self.check_sources()
            featuremeta=read(features/'manifest.json')
            require(featuremeta.get('validation',{}).get('full_verify') is full,'Feature validation mode mismatch')
            require(not full or featuremeta['validation'].get('stat_reused')==0,'Final feature validation reused unchecked content')
            require({c['case_id'] for c in featuremeta['cases']}==set(accepted),'Extracted cases differ from accepted snapshot')
            require(featuremeta['data_cohort']==('pilot' if mode=='pilot' else 'formal_main'),'Extractor mixed cohorts')
            require(featuremeta['counts']['agents']==32*len(accepted),'Incomplete 32-seat feature denominator')
            featuremeta.update(cohort_complete=full,registered_episodes=self.expected[mode],completed_episodes=len(accepted),
                mutable_aggregate=True,partial_aggregate=not full,
                analysis_source_fingerprint=self.guard.fingerprint,execution_freeze=self.frozen)
            write(features/'manifest.json',featuremeta)
            features_manifest_sha256=sha(features/'manifest.json')
            status.update(phase='partial_extraction_complete' if not full else 'full_analysis',extraction=summary)
            write(modehome/'progress.json',status)
            self.state['modes'][mode]=dict(extracted_ids=sorted(accepted),last_extract_at=self.clock(),complete=False)
            self.save()
            if full:
                self.pipeline(mode,features,run);self.check_sources()
                require(sha(features/'manifest.json')==features_manifest_sha256,'Feature index changed during final analysis')
                require(all(sha(meta['path'])==meta['sha256'] for meta in accepted.values()),'Input marker changed during analysis')
                status.update(phase='analysis_complete',finished_at=self.clock());write(run/'status.json',status)
                outputs={str(p.resolve()):sha(p) for p in run.rglob('*') if p.is_file()}
                for name in ('manifest.json','episodes.csv','agents.csv'):outputs[str((features/name).resolve())]=sha(features/name)
                for item in featuremeta['cases']:
                    p=features/item['path']/'manifest.json';outputs[str(p.resolve())]=sha(p)
                certificate=dict(schema_version=1,mode=mode,source_fingerprint=self.guard.fingerprint,freeze=self.frozen,
                    scientific_analysis_complete=mode=='main',engineering_analysis_complete=mode=='pilot',
                    registered_episodes=self.expected[mode],completed_episodes=len(accepted),completed_at=self.clock(),
                    final_content_verification=True,feature_validation=featuremeta['validation'],
                    input_markers={meta['path']:meta['sha256'] for meta in accepted.values()},
                    registration_sha256=self.registration_hashes,source_sha256=self.guard.hashes,
                    outputs_sha256=outputs,features=str(features.resolve()),run=str(run.resolve()),
                    no_inference_or_retries=True,notes='Analysis completion only; paper writing and goal completion are separate.')
                require(not (modehome/'analysis_complete.json').exists(),'Completion certificate already exists')
                write(modehome/'analysis_complete.json',certificate)
                self.state['modes'][mode].update(complete=True,certificate_sha256=sha(modehome/'analysis_complete.json'))
                self.complete_checked.add(mode);self.complete_stamps[mode]=stamp(modehome/'analysis_complete.json')
            else:
                status['finished_at']=self.clock();write(run/'status.json',status)
            write(modehome/'progress.json',status);self.save()
            return status
        except BaseException as error:
            status.update(phase='interrupted' if isinstance(error,AnalysisInterrupted) else 'failed_preserved',
                exception_type=type(error).__name__,error=str(error),finished_at=self.clock())
            write(run/'status.json',status);write(modehome/'progress.json',status);self.save();raise
    def check_complete(self,mode,accepted):
        path=self.home/mode/'analysis_complete.json'
        if not path.exists():
            require(not self.state['modes'].get(mode,{}).get('complete'),'Analysis completion certificate disappeared')
            return False
        old_digest=self.state['modes'].get(mode,{}).get('certificate_sha256')
        if mode in self.complete_checked and stamp(path)==self.complete_stamps[mode]:return True
        require(old_digest is None or sha(path)==old_digest,'Immutable analysis completion certificate changed')
        cert=read(path)
        require(cert['source_fingerprint']==self.guard.fingerprint and cert['freeze']==self.frozen,'Foreign analysis certificate')
        require(cert['mode']==mode and cert['registered_episodes']==self.expected[mode]
                and cert['completed_episodes']==self.expected[mode] and len(accepted)==self.expected[mode],'Incomplete certificate')
        require(cert['scientific_analysis_complete']==(mode=='main') and cert['engineering_analysis_complete']==(mode=='pilot'),'Certificate cohort mislabelled')
        require(cert.get('final_content_verification') is True and cert.get('feature_validation',{}).get('full_verify') is True,
                'Certificate lacks final full-content verification')
        require(cert['input_markers']=={x['path']:x['sha256'] for x in accepted.values()},'Certificate marker selection mismatch')
        require(cert['source_sha256']==self.guard.hashes and cert['registration_sha256']==self.registration_hashes,'Certificate source mismatch')
        for p,h in cert['outputs_sha256'].items():require(sha(p)==h,'Certified output changed: '+p)
        features=Path(cert['features']);fm=read(features/'manifest.json')
        require(fm.get('validation',{}).get('full_verify') is True and fm['validation'].get('stat_reused')==0,'Final features lack full verification')
        for item in fm['cases']:
            home=features/item['path'];meta=read(home/'manifest.json')
            for name,h in meta['outputs'].items():require(sha(home/name)==h,'Certified per-case feature changed')
        self.complete_checked.add(mode);self.complete_stamps[mode]=stamp(path)
        self.state['modes'].setdefault(mode,{}).update(complete=True,certificate_sha256=sha(path))
        return True
    def step(self,force=False):
        self.check_sources();result={}
        for mode in self.modes:
            accepted=self.scan(mode)
            if self.check_complete(mode,accepted):result[mode]=dict(phase='analysis_complete',accepted=len(accepted));continue
            if self.due(mode,accepted,force):result[mode]=self.extract_and_finish(mode,accepted)
            else:result[mode]=dict(phase='waiting_for_accepted_cases',accepted=len(accepted),registered=self.expected[mode])
        self.save();write(self.home/'latest.json',dict(at=self.clock(),modes=result))
        return all(mode in self.complete_checked for mode in self.modes),result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group();action.add_argument('--once',action='store_true');action.add_argument('--watch',action='store_true')
    parser.add_argument('--mode',choices=('pilot','main','both'),default='both')
    parser.add_argument('--allow-partial',action='store_true',help='Extract accepted partial cohorts; never estimate or plot partial formal data')
    parser.add_argument('--poll-seconds',type=float,default=60)
    args=parser.parse_args();require(1<=args.poll_seconds<=60,'Polling interval must be 1 to 60 seconds')
    guard=SourceGuard();backend=importlib.import_module('main_run');extractor=importlib.import_module('analysis_extract').extract_batch
    guard.assert_current();out=Path(backend.OUT);lockhome=out/'analysis';lockhome.mkdir(parents=True,exist_ok=True)
    with (lockhome/'.analysis.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps(dict(status='analysis_lock_busy',out=str(out))));return 0
        home=lockhome/guard.fingerprint;guard.snapshot(home)
        modes=('pilot','main') if args.mode=='both' else (args.mode,)
        analyzer=Analyzer(backend,extractor,guard,home,modes,args.allow_partial)
        signal.signal(signal.SIGUSR1,interrupt);signal.signal(signal.SIGTERM,interrupt)
        try:
            while True:
                complete,status=analyzer.step(force=not args.watch)
                print(json.dumps(dict(source_fingerprint=guard.fingerprint,complete=complete,modes=status)),flush=True)
                if complete or not args.watch:return 0
                time.sleep(args.poll_seconds)
        except AnalysisInterrupted as error:
            analyzer.save();write(home/'worker_interrupted.json',dict(at=time.time(),reason=str(error),partial_outputs_preserved=True))
            return 75
        except Exception as error:
            analyzer.save();write(home/'worker_failure.json',dict(at=time.time(),type=type(error).__name__,reason=str(error),
                action='Stop and diagnose; no automatic inference or scientific rerun.'))
            raise


if __name__=='__main__':sys.exit(main())
