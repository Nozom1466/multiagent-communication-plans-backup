"""Seal complete, scheduler-closed analysis trees; no experiments or publication."""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RAW_PATH=HERE/'closed_shard_archive.py'
RAW_SHA='210fa4dc3038931076657b974e54e1d6570b2fa2f1def735759c4e69322b6f9d'
assert hashlib.sha256(RAW_PATH.read_bytes()).hexdigest()==RAW_SHA,'Raw archive dependency differs from reviewed version'
spec=importlib.util.spec_from_file_location('closed_analysis_raw_dependency',RAW_PATH)
raw=importlib.util.module_from_spec(spec);sys.modules[spec.name]=raw;spec.loader.exec_module(raw)
check,sha,read,write,digest=raw.check,raw.sha,raw.read,raw.write,raw.digest
OUT=raw.OUT
FREEZE=raw.EXPECTED
LABEL='large-analysis-v3-final-'+FREEZE[:12]
FPS={'core':'3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134',
     'environment':'557d6a3afbb0b58764113ad1c4c36a8a24316acf5b6e19cd73f8e27aaa7b6c43',
     'post_obstruction':'0324bbbf7b210bfcf1108571e605d4f96332ab011409027684e4b9df53260b3b'}
HOMES={'core':OUT/'analysis'/FPS['core'],'environment':OUT/'environment'/FPS['environment'],
       'post_obstruction':OUT/'post-obstruction'/FPS['post_obstruction']}
PINS={k:OUT/'operations'/f'{prefix}-source-pin-20261129T184000Z.json' for k,prefix in [('environment','environment'),('post_obstruction','post-obstruction')]}
STOP=False
class Interrupted(BaseException):pass

def stop(signum,frame):
    global STOP
    STOP=True
    raise Interrupted('Analysis archive advance signal; preserve partial staging')

def cert_paths():
    return {'core':HOMES['core']/'main/analysis_complete.json','environment':HOMES['environment']/'DONE.json',
            'post_obstruction':HOMES['post_obstruction']/'DONE.json'}

def ledgers():
    rows={};paths=[];logs=[]
    for kind,fp in FPS.items():
        path=OUT/'analysis/submissions'/f'{kind}-20261129T1846Z.json'
        obj=read(path);check(obj.get('returncode')==0 and obj.get('freeze')==FREEZE and obj.get('source_fingerprint')==fp,'Foreign analysis submission ledger')
        jid=obj['stdout'].strip().split(';')[0];check(re.fullmatch(r'\d+',jid) is not None,'Invalid analysis job ID')
        expected='nb32-main-v3-'+{'core':'analysis','environment':'environment','post_obstruction':'post-obstruction'}[kind]
        command=obj['command'];check('--job-name='+expected in command,'Analysis job identity differs')
        outputs=[v.removeprefix('--output=') for v in command if v.startswith('--output=')]
        check(len(outputs)==1,'Ambiguous analysis log')
        log=Path(outputs[0].replace('%j',jid));check(log.resolve().parent==(OUT/'operations').resolve(),'Analysis log escapes operations')
        check(log.is_file(),'Closed analysis log missing')
        rows[jid]=expected;paths.append(path);logs.append(OUT/'operations'/log.name)
    return rows,paths,logs

def scheduler(tasks):
    queue=raw.run(['squeue','--array','-h','-u','tianshim','-o','%i|%T'])
    acct=raw.run(['sacct','-D','-X','-j',','.join(sorted(tasks)),'-P','-n','-o',','.join(raw.FIELDS)])
    rows=raw.assert_closed(tasks,queue,raw.parse_accounting(acct));controller=[]
    for task in tasks:
        p=subprocess.run(['scontrol','--oneliner','show','job',task],capture_output=True,text=True,timeout=30)
        if p.returncode:
            if not raw.is_purged_controller_record(p,task):raise subprocess.CalledProcessError(p.returncode,p.args,p.stdout,p.stderr)
            controller.append(dict(job_id=task,purged=True));continue
        lines=[x for x in p.stdout.splitlines() if x.startswith('JobId=')];check(len(lines)==1,'Ambiguous CPU job')
        pairs=re.findall(r'(?:^|\s)([A-Za-z][A-Za-z0-9_]*)=([^\s]*)',lines[0].split(' SubmitLine=',1)[0]);check(len(dict(pairs))==len(pairs),'Duplicate CPU job metadata')
        fields=dict(pairs);check(fields.get('JobId')==task and 'ArrayJobId' not in fields,'Unexpected analysis allocation identity')
        if fields.get('JobState') not in raw.TERMINAL:raise raw.NotReady('Analysis job is not terminal')
        controller.append({k:fields.get(k) for k in ('JobId','JobState','EndTime')})
    return rows,dict(queried_utc=raw.utc(),squeue=queue,sacct=acct,controller=controller)

def bounded_hashes(mapping,root,description):
    for name,wanted in mapping.items():
        p=Path(name);p=p if p.is_absolute() else root/p
        check(p.resolve().is_relative_to(root.resolve()),description+' escapes authorized tree')
        check(sha(p)==wanted,description+' changed: '+str(p))

def verify_core(cert,features,registration,source_hashes,output_bindings=None):
    check(cert.get('source_fingerprint')==FPS['core'] and cert.get('freeze')==FREEZE,'Foreign core completion')
    check(cert.get('source_sha256')==source_hashes,'Core source closure differs')
    check(cert.get('feature_validation',{}).get('full_verify') is True and cert['feature_validation'].get('stat_reused')==0,'Core final content verification absent')
    check(cert.get('completed_episodes')==cert.get('registered_episodes')==12060,'Core case denominator differs')
    check(cert.get('final_content_verification') is True and cert.get('scientific_analysis_complete') is True and cert.get('mode')=='main','Core not full scientific analysis')
    bounded_hashes(cert['outputs_sha256'],HOMES['core'],'Core output')
    if output_bindings is not None:output_bindings.update({str(Path(p).resolve()):h for p,h in cert['outputs_sha256'].items()})
    manifest=read(features/'manifest.json');cases=read(registration)['cases'];expected={c['id'] for c in cases}
    check(len(expected)==len(cases)==12060 and {x['case_id'] for x in manifest['cases']}==expected and len(manifest['cases'])==12060,'Core exact case set differs')
    expected_markers={str((OUT/'main/episodes'/cid/'DONE.json').resolve()) for cid in expected}
    check(set(cert['input_markers'])==expected_markers,'Core accepted marker coverage differs')
    bounded_hashes(cert['input_markers'],OUT/'main/episodes','Accepted marker')
    for item in manifest['cases']:
        rel=Path(item['path']);check(not rel.is_absolute() and '..' not in rel.parts,'Unsafe case feature path')
        home=features/rel;meta=read(home/'manifest.json')
        bounded_hashes(meta['outputs'],home,'Per-case feature')
        if output_bindings is not None:output_bindings.update({str((home/p).resolve()):h for p,h in meta['outputs'].items()})
    return sorted(expected)

def certify():
    paths=cert_paths()
    if not all(p.is_file() for p in paths.values()):raise raw.NotReady('All three full analysis certificates not yet present')
    certificate_before={k:sha(v) for k,v in paths.items()}
    sys.path.insert(0,str(ROOT/'scripts/agensh_network_behavior32_v3'))
    core=importlib.import_module('analyze_run');env=importlib.import_module('environment_run');post=importlib.import_module('post_obstruction_run')
    guard=core.SourceGuard();check(guard.fingerprint==FPS['core'],'Core current source differs')
    check(read(HOMES['core']/'analysis_source.json')['source_sha256']==guard.hashes,'Core archived source differs')
    for p,h in guard.hashes.items():
        relative=Path(p).relative_to(ROOT);check(sha(HOMES['core']/'source'/relative)==h,'Core source snapshot changed')
    features=HOMES['core']/'main/features';registration=OUT/'main_manifest.json'
    binding=env.completion_binding(features,registration,paths['core']);check(binding['execution_freeze']==FREEZE,'Unexpected feature runtime')
    output_bindings={}
    case_ids=verify_core(read(paths['core']),features,registration,guard.hashes,output_bindings)
    pins={}
    for kind,mod in [('environment',env),('post_obstruction',post)]:
        pins[kind]=mod.verify_pin(PINS[kind],FPS[kind]);marker=read(paths[kind])
        check(marker['source_fingerprint']==FPS[kind] and marker['binding']==binding,'Supplement consumes another analysis')
        attempt=marker['attempt'];check(attempt==Path(attempt).name and attempt.startswith('attempt-'),'Unsafe selected supplement attempt')
        selected=HOMES[kind]/attempt
        gallery=Path(marker['gallery_manifest']['path']).parent
        check(gallery.resolve()==(selected/'gallery').resolve(),'Supplement gallery escapes selected attempt')
        if kind=='environment':verified=mod.verify_gallery(gallery,binding)
        else:
            analysis=Path(marker['analysis_manifest']['path']).parent
            check(analysis.resolve()==(selected/'analysis').resolve(),'Post paths escape selected attempt')
            amap=mod.verify_analysis(analysis,binding);check(amap==marker['analysis_manifest'],'Post analysis manifest changed')
            output_bindings[amap['path']]=amap['sha256']
            output_bindings.update({str((analysis/n).resolve()):h for n,h in read(amap['path'])['output_sha256'].items()})
            verified=mod.verify_gallery(gallery,binding,amap)
        check(verified==marker['gallery_manifest'],'Supplement gallery changed')
        output_bindings[verified['path']]=verified['sha256']
        output_bindings.update({str((gallery/n).resolve()):h for n,h in read(verified['path'])['output_sha256'].items()})
    guard.assert_current()
    hashes=dict(guard.hashes)
    for pin in pins.values():hashes.update(pin['files'])
    check(certificate_before=={k:sha(v) for k,v in paths.items()},'Analysis certificates changed during validation')
    return dict(case_ids=case_ids,binding=binding,certificate_sha256=certificate_before,source_sha256=hashes,certified_output_sha256=output_bindings)

def existing(final):
    # Raw validator deliberately checks generic seal/files, not its shard-only producer schema.
    seal=raw.validate_sealed(final)
    check(seal.get('mode')=='analysis_final' and seal.get('analysis_complete') is True and seal.get('paper_complete') is False,'Foreign final-analysis seal')
    check(seal.get('source_fingerprints')==FPS and seal.get('registered_episodes')==12060 and seal.get('all_agent_seats')==385920,'Final archive coverage differs')
    return seal

def package(expected_source):
    check(sha(__file__)==expected_source,'Final archiver source differs from explicit pin')
    final=raw.OUTBOX/LABEL
    if not final.exists() and not all(p.is_file() for p in cert_paths().values()):raise raw.NotReady('Waiting for core/environment/post completion')
    guard=raw.SourceGuard(RAW_SHA)
    if final.exists():return existing(final)
    tasks,ledgerpaths,logs=ledgers();scheduler(tasks)
    locks=[OUT/'analysis/.analysis.lock',HOMES['environment']/'.environment.lock',HOMES['post_obstruction']/'.post-obstruction.lock']
    with ExitStack() as stack:
        for path in locks:
            f=stack.enter_context(path.open('rb'))
            try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
            except BlockingIOError:raise raw.NotReady('Analysis writer still holds lock')
        rows,before=scheduler(tasks);verified=certify();guard.verify()
        own_before=sha(__file__);deps={str(p):sha(p) for p in PINS.values()};deps.update(verified['source_sha256'])
        token=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:10]
        stage=raw.STAGING/LABEL/token;stage.mkdir(parents=True)
        proof=OUT/'operations/closed-analysis-archive-proofs'/LABEL/token;proof.mkdir(parents=True)
        roots=[*HOMES.values(),*ledgerpaths,*logs,*PINS.values(),proof]
        roots += [OUT/n for n in ('freeze.json','main_manifest.json','pilot_manifest.json','allocation_plan.json','pilot_certificate.json','source','source_external')]
        roots=[p.relative_to(ROOT).as_posix() for p in roots]
        source=dict(schema_version=1,runtime_freeze=FREEZE,source_fingerprints=FPS,source_sha256=deps,
                    archiver_sha256=own_before,raw_helper_sha256=RAW_SHA,archive_engine_sha256=sha(raw.ENGINE),
                    archiver_source=Path(__file__).read_text(),raw_helper_source=RAW_PATH.read_text())
        write(proof/'source.json',source);write(proof/'scheduler-before.json',before)
        raw.safe_members(roots);engine=raw.module(raw.ENGINE,'closed_final_analysis_engine');engine.ROOT=ROOT;engine.DEST=stage
        try:
            inventory=engine.create(LABEL,roots)
            check(sha(__file__)==own_before==expected_source,'Final archiver source changed')
            guard.verify();check(all(sha(p)==h for p,h in deps.items()),'Analysis source/pin changed during packaging')
            check({k:sha(p) for k,p in cert_paths().items()}==verified['certificate_sha256'],'Completion certificate changed')
            tasks2,ledger2,logs2=ledgers();check((tasks2,ledger2,logs2)==(tasks,ledgerpaths,logs),'Analysis submission set changed')
            rows2,after=scheduler(tasks);check(rows2==rows,'Analysis allocation history changed')
            raw.safe_members(roots)
            coverage=dict(schema_version=1,label=LABEL,mode='analysis_final',freeze=FREEZE,case_ids=verified['case_ids'],
                roots=roots,job_ids=sorted(tasks),scheduler_rows=rows,scheduler_before=before,scheduler_after=after,
                certificates={k:str(p.relative_to(ROOT)) for k,p in cert_paths().items()},certificate_sha256=verified['certificate_sha256'],
                binding=verified['binding'],source_fingerprints=FPS,closure_verified=True,source_members_after_equal=True,
                all_analysis_trees_and_attempts_included=True,snapshot_only=True,study_complete=False,paper_complete=False)
            write(stage/(LABEL+'.coverage.json'),coverage);write(stage/(LABEL+'.source.json'),source)
            seal=dict(schema_version=1,label=LABEL,mode='analysis_final',freeze=FREEZE,registered_episodes=12060,all_agent_seats=385920,
                case_ids_digest=digest(verified['case_ids']),source_fingerprints=FPS,certificate_sha256=verified['certificate_sha256'],
                snapshot_only=True,study_complete=False,analysis_complete=True,paper_complete=False,
                archive_verified=True,closure_verified=True,source_unchanged=True,sealed_utc=raw.utc(),
                files=[dict(file=p.name,bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(stage.iterdir())])
            write(stage/(LABEL+'.SEALED.json'),seal);raw.OUTBOX.mkdir(parents=True,exist_ok=True)
            check(not final.exists(),'Concurrent final bundle exists; retain stage')
            os.rename(stage,final);return existing(final)
        except BaseException as exc:
            if stage.exists() and not (stage/'FAILED.json').exists():write(stage/'FAILED.json',dict(at=raw.utc(),error_type=type(exc).__name__,error=str(exc),raw_preserved=True))
            raise

def _main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-source-sha256',required=True);p.add_argument('--watch',action='store_true');p.add_argument('--poll-seconds',type=int,default=180)
    args=p.parse_args();check(args.poll_seconds>=30,'Polling too frequent');check(sha(__file__)==args.expected_source_sha256,'Unexpected source pin')
    signal.signal(signal.SIGUSR1,stop);signal.signal(signal.SIGTERM,stop)
    raw.STAGING.mkdir(parents=True,exist_ok=True)
    with (raw.STAGING/'analysis-watcher.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            while True:
                try:
                    seal=package(args.expected_source_sha256);print(json.dumps(dict(sealed=seal['label'],analysis_complete=True,paper_complete=False)),flush=True);return 0
                except (raw.NotReady,subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
                    print(json.dumps(dict(at=raw.utc(),pending=repr(exc))),flush=True)
                    if not args.watch:return 3
                for _ in range(args.poll_seconds):time.sleep(1)
        except Interrupted:return 75

def main():
    try:return _main()
    except Interrupted:return 75

if __name__=='__main__':sys.exit(main())
