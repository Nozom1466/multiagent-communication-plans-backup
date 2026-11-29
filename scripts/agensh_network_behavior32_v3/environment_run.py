"""One-shot source-pinned supplemental analysis after formal completion.

No inference, polling, scientific retry, or scheduler submission occurs here.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import fcntl
import hashlib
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
PINNED_FILES=('environment_run.py','environment_worker.sh','environment_figures.py','render_figures.py',
    'analysis_extract.py','environment_features.py','main_audit.py','audit_calibration.py')


class Interrupted(BaseException):pass
def stop(signum,frame):raise Interrupted('Own analysis worker advance/termination signal')
def require(ok,message):
    if not ok:raise ValueError(message)
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def read(path):return json.loads(Path(path).read_text())
def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.partial')
    temp.write_bytes(canonical(value)+b'\n');os.replace(temp,path)
def environment():return dict(python=sys.version,executable=str(Path(sys.executable).resolve()),
    packages={n:importlib.metadata.version(n) for n in ('numpy','matplotlib')})


def make_pin(path):
    require(not Path(path).exists(),'Use a new source pin; never overwrite an accepted version')
    require(Path(__file__).read_bytes()==START_SELF,'Runner source changed during startup')
    body=dict(schema_version=1,files={str((HERE/n).resolve()):sha(HERE/n) for n in PINNED_FILES},environment=environment())
    body['fingerprint']=hashlib.sha256(canonical(body)).hexdigest();write(path,body);return body


def verify_pin(path,expected):
    pin=read(path);body={k:v for k,v in pin.items() if k!='fingerprint'}
    require(pin['fingerprint']==expected==hashlib.sha256(canonical(body)).hexdigest(),'Supplement source fingerprint mismatch')
    require(set(pin['files'])=={str((HERE/n).resolve()) for n in PINNED_FILES},'Source pin lacks required dependency closure')
    require(pin['environment']==environment(),'Supplement interpreter/package version changed')
    require(Path(__file__).read_bytes()==START_SELF,'Runner source changed during startup')
    require(all(sha(p)==h for p,h in pin['files'].items()),'Pinned supplement code changed')
    return pin


def completion_binding(features,registration,certificate):
    features=Path(features).resolve();certificate=Path(certificate).resolve();registration=Path(registration).resolve()
    cert=read(certificate);meta=read(features/'manifest.json');spec=read(registration)
    require(cert.get('mode')=='main' and cert.get('scientific_analysis_complete') is True
        and cert.get('final_content_verification') is True,'Completed formal analysis certificate required')
    require(cert.get('registered_episodes')==12060 and cert.get('completed_episodes')==12060,
        'Formal completion certificate does not cover 12,060 cases')
    require(Path(cert['features']).resolve()==features,'Certificate selects another feature root')
    require(meta.get('scientific_data') is True and meta.get('data_cohort')=='formal_main'
        and meta.get('cohort_complete') is True,'Complete formal feature cohort required')
    require(meta.get('validation',{}).get('full_verify') is True and meta['validation'].get('stat_reused')==0,
        'Final features were not fully content-verified')
    ids=[x['case_id'] for x in meta['cases']];registered=[c['id'] for c in spec['cases']]
    require(len(ids)==len(set(ids))==len(registered)==len(set(registered))==12060 and set(ids)==set(registered),
        'Supplement does not have the exact complete registered case set')
    require(meta['counts']['agents']==385920,'All 32 agents in every registered case are required')
    require(cert['registration_sha256'].get(str(registration))==sha(registration),'Registered manifest differs from completion certificate')
    for name in ('manifest.json','episodes.csv','agents.csv'):
        path=features/name;require(cert['outputs_sha256'].get(str(path))==sha(path),'Certified compact feature changed: '+name)
    require(meta['execution_freeze']==cert['freeze'],'Feature and certificate execution freezes differ')
    return dict(features=str(features),features_manifest_sha256=sha(features/'manifest.json'),
        registered_manifest=str(registration),registered_manifest_sha256=sha(registration),
        analysis_certificate=str(certificate),analysis_certificate_sha256=sha(certificate),execution_freeze=cert['freeze'])


def verify_gallery(path,binding):
    path=Path(path);meta=read(path/'environment_figure_manifest.json')
    require(meta.get('scientific_result') is True and meta.get('engineering_preview') is False
        and meta.get('cohort_complete') is True and meta.get('data_cohort')=='formal_main','Supplement is not a complete formal result')
    require(meta['completed_episodes']==meta['registered_episodes']==12060 and meta['all_agent_seats']==385920,
            'Supplement case/seat denominators differ')
    require(meta['runtime_freezes']==[binding['execution_freeze']],'Supplement execution freeze differs')
    require(meta['features_manifest']==dict(path=str(Path(binding['features'])/'manifest.json'),sha256=binding['features_manifest_sha256']),
            'Supplement consumed another feature snapshot')
    needed={f'env_{n}.csv' for n in ('support','record_reach','next_actions','proposals')}
    needed|={f'env_{n}.csv.gz' for n in ('record_versions','reader_pairs','first_wrong_inputs','proposal_events')}
    needed|={'env_stress_proposals.csv','env_stress_proposal_support.csv','env_stress_proposal_events.csv.gz'}
    needed|={f'env_density_{n}.csv' for n in ('support','record_reach','next_actions')}
    needed|={f'env_density_{n}.csv.gz' for n in ('record_versions','reader_pairs','first_wrong_inputs')}
    require(needed<=set(meta['output_sha256']),'Supplement lacks required evidence outputs')
    stress=meta.get('stress_support',{})
    require(stress.get('registered_episodes')==stress.get('observed_episodes')==180
        and stress.get('registered_bases')==90 and stress.get('agent_episodes')==5760 and stress.get('mask_index')==0,
        'Supplement does not cover the separate matched stress cohort')
    require(all(meta.get('density_support',{}).get(str(m),{}).get('episodes')==n
        and meta['density_support'][str(m)].get('agent_episodes')==32*n
        for m,n in ((0,720),(1,1440),(2,1440),(4,1440),(8,1440))),
        'Supplement does not cover all separately registered main density cases')
    for name,h in meta['output_sha256'].items():
        require(Path(name).name==name and sha(path/name)==h,'Supplement output changed: '+name)
    for name,h in meta['source_sha256'].items():require(sha(name)==h,'Supplement input/source changed: '+name)
    return dict(path=str((path/'environment_figure_manifest.json').resolve()),sha256=sha(path/'environment_figure_manifest.json'))


def run(args):
    verify_pin(args.source_pin,args.expected_source_fingerprint)
    binding=completion_binding(args.features,args.manifest,args.analysis_certificate)
    home=args.out.resolve();require(home!=args.features.resolve() and args.features.resolve() not in home.parents,
        'Supplement output must be separate from feature cache')
    home.mkdir(parents=True,exist_ok=True)
    with (home/'.environment.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return dict(status='another_supplement_worker_is_running')
        done=home/'DONE.json'
        if done.exists():
            marker=read(done)
            require(marker['source_fingerprint']==args.expected_source_fingerprint and marker['binding']==binding,
                    'Existing supplement marker belongs to another source/feature snapshot')
            require(verify_gallery(Path(marker['gallery_manifest']['path']).parent,binding)==marker['gallery_manifest'],
                    'Completed supplement manifest changed')
            return dict(status='completed_supplement_verified',gallery=marker['gallery_manifest']['path'])
        attempt=home/('attempt-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);attempt.mkdir()
        status=dict(started_at=time.time(),source_fingerprint=args.expected_source_fingerprint,binding=binding,
            source_pin=str(args.source_pin.resolve()),source_pin_sha256=sha(args.source_pin),phase='running')
        write(attempt/'launch.json',status);child=None
        try:
            with (attempt/'stdout.log').open('wb') as stdout,(attempt/'stderr.log').open('wb') as stderr:
                child=subprocess.Popen([sys.executable,str(HERE/'environment_figures.py'),'--features',str(args.features),
                    '--manifest',str(args.manifest),'--out',str(attempt/'gallery')],cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True)
                code=child.wait();require(code==0,'Supplement stage failed; preserve attempt and diagnose')
            verify_pin(args.source_pin,args.expected_source_fingerprint)
            require(binding==completion_binding(args.features,args.manifest,args.analysis_certificate),'Completed analysis binding changed during supplement')
            gallery=verify_gallery(attempt/'gallery',binding)
            status.update(phase='complete',finished_at=time.time(),gallery_manifest=gallery);write(attempt/'status.json',status)
            require(not done.exists(),'A supplement completion marker already exists')
            write(done,dict(schema_version=1,source_fingerprint=args.expected_source_fingerprint,binding=binding,
                gallery_manifest=gallery,attempt=attempt.name,completed_at=time.time()))
            return dict(status='supplement_complete',gallery=gallery['path'])
        except BaseException as error:
            if child is not None and child.poll() is None:
                os.killpg(child.pid,signal.SIGTERM)
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
            status.update(phase='interrupted' if isinstance(error,Interrupted) else 'failed_preserved',
                error_type=type(error).__name__,error=str(error),finished_at=time.time());write(attempt/'status.json',status)
            raise


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--make-pin',type=Path)
    for n in ('source-pin','features','manifest','analysis-certificate','out'):parser.add_argument('--'+n,type=Path)
    parser.add_argument('--expected-source-fingerprint');args=parser.parse_args()
    if args.make_pin:
        print(json.dumps(make_pin(args.make_pin)));return 0
    require(all(getattr(args,n) for n in ('source_pin','features','manifest','analysis_certificate','out','expected_source_fingerprint')),
        'All source, complete-analysis, feature and output bindings are required')
    signal.signal(signal.SIGUSR1,stop);signal.signal(signal.SIGTERM,stop)
    try:print(json.dumps(run(args)));return 0
    except Interrupted:return 75


if __name__=='__main__':sys.exit(main())
