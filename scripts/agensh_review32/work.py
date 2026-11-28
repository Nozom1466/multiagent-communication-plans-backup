"""Run the registered cooperative verification-priority condition with the unchanged native worker loop."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time

import review_design as study

BASE = study.ROOT/'scripts/agensh_native32'
sys.path.insert(0,str(BASE))
from acceptance import audit
from design import MODELS, immutable, read, sha, write

FILES={'events.jsonl','outcome.json','fixture.json','launch.json','audit.json','serving_metrics.json','goal_audit.json'}
MISSING_METRICS='Process interrupted after complete native episode; HTTP event timings retained'


def check(ok,message):
    if not ok:
        raise ValueError(message)


def attempt_for(home,marker):
    dest=home/marker['attempt']
    check(dest.resolve().parent==home.resolve() and dest.name.startswith('attempt-'),'Selected path outside its native case')
    return dest


def completed(home,expected,deep=True):
    path=home/'DONE.json'
    if not path.is_file():return False
    marker=read(path)
    mode=home.parent.name
    check(marker['id']==home.name and mode in ('main','pilot'),'Completion marker identity')
    if mode=='pilot' and marker['source']!=expected:
        return False
    check(marker['source']==expected,'Completed formal case has a different source certificate')
    frozen=sha(study.OUT/'freeze.json') if mode=='main' else None
    check(marker['freeze']==frozen,'Completed case has a different freeze certificate')
    dest=attempt_for(home,marker)
    check(set(marker['files'])==FILES,'Completed case is missing required evidence')
    for name,digest in marker['files'].items():
        p=dest/name
        check(p.is_file() and (not deep or sha(p)==digest),'Selected evidence changed: '+str(p))
    return True


def launch_evidence(dest,case,source,frozen,metadata,metrics=None):
    launch=read(dest/'launch.json');physical=launch['physical'];gpus=launch['fixed_allocation']
    check(physical==Path(physical).name and dest.name=='attempt-'+physical,'Unmatched physical launch')
    check(launch['caseSpec']==case and launch['source']==source and launch['freeze']==frozen,'Case, source or freeze differs at launch')
    expected={m:m+'-local' for m in MODELS}
    check(launch['all_prepared_endpoints']==expected and set(launch['warmup_hashes'])==set(MODELS),'Four warm local endpoints required')
    root=study.OUT/'logs'/physical
    check(root.resolve().parent==(study.OUT/'logs').resolve(),'Invalid physical evidence path')
    ready=read(root/'ready.json');execution=read(root/'execution.json')
    check(ready['models']==expected and ready['ready']<=launch['began'] and ready['start']==execution['start'],'Warm-up and episode timing mismatch')
    check(execution['tag']==physical and execution['source']==source and execution['frozen']==frozen and
          execution['gpu']==gpus and execution['host']==launch['host'] and execution['job']==launch['job'] and
          case['id'] in execution['cases'] and set(execution['requested'])==set(MODELS),'Physical execution provenance')
    check(len(gpus)==4 and all(g.startswith('NVIDIA L40S,') for g in gpus) and len({g.split(',')[1].strip() for g in gpus})==4,
          'Actual allocation must contain four distinct L40S GPUs')
    for m in MODELS:
        f=root/'models'/(m+'.warmup.json');evidence=read(f)
        check(sha(f)==launch['warmup_hashes'][m] and evidence['formal'] is False and evidence['response']['model']==expected[m]
              and evidence['request']['model']==expected[m] and bool(evidence['response'].get('id')),'Invalid warm-up proof: '+m)
    if metrics is not None and metrics['before'] is not None:
        check(set(metrics['before'])==set(metrics['after'])==set(MODELS),'Incomplete serving counter maps')
        for m in MODELS:
            observed=metrics['after'][m]['request_queue_time_seconds_count']-metrics['before'][m]['request_queue_time_seconds_count']
            check(observed==metadata['native_routes']['requests'].get(m,0),'Server request delta/trace disagreement for '+m)
    elif metrics is not None:
        check(metrics==dict(before=None,after=None,missing_reason=MISSING_METRICS),'Unrecognized incomplete serving metrics')


def check_case(dest,case,source,frozen):
    check(read(dest/'outcome.json')['caseSpec']==case,'Episode case specification differs from its manifest')
    goals=study.verify_goals(dest)
    metadata=audit(dest)
    check(goals['case_id']==case['id'] and goals['focal']==goals['changed_seat']==metadata['focal']==case['focal'] and
          goals['workers']==metadata['workers']==32 and goals['model_inputs']==metadata['decisions']==metadata['native_routes']['distinct_response_ids'] and
          goals['focal_inputs']==goals['inputs_by_seat'][case['focal']]>0,'Private assignments or actual HTTP reply population differs')
    counts=Counter()
    for seat,n in goals['inputs_by_seat'].items():counts[case['model_by_role'][seat]]+=n
    check(dict(counts)==metadata['native_routes']['requests'],'Per-seat assignment inputs and actual per-model HTTP replies differ')
    check(sha(dest/'fixture.json')==goals['fixture_sha256'],'Episode fixture is outside the registered world')
    metrics=read(dest/'serving_metrics.json') if (dest/'serving_metrics.json').is_file() else None
    launch_evidence(dest,case,source,frozen,metadata,metrics)
    return metadata,goals


def commit(home,dest,case,source,frozen):
    metadata,goals=check_case(dest,case,source,frozen)
    write(dest/'audit.json',metadata);write(dest/'goal_audit.json',goals)
    if not (dest/'serving_metrics.json').is_file():
        write(dest/'serving_metrics.json',dict(before=None,after=None,missing_reason=MISSING_METRICS))
    digests={n:sha(dest/n) for n in sorted(FILES)}
    marker=home/'DONE.json'
    if marker.exists():
        old=marker.read_bytes()
        check(case['mode']=='pilot' and json.loads(old)['source']!=source,'Refusing to replace an accepted case')
        immutable(home/('prior-marker-'+hashlib.sha256(old).hexdigest()+'.json'),old)
    write(marker,dict(id=case['id'],freeze=frozen,source=source,attempt=dest.name,files=digests,
                      event_bytes=(dest/'events.jsonl').stat().st_size,finished=time.time()))
    print(case['id'],'verified',metadata['workers'],metadata['decisions'],metadata['strict'],flush=True)


def verify_selected(home,case,expected_source):
    check(completed(home,expected_source),'No current selected native attempt: '+str(home))
    marker=read(home/'DONE.json');dest=attempt_for(home,marker)
    metadata,goals=check_case(dest,case,expected_source,marker['freeze'])
    check(metadata==read(dest/'audit.json') and goals==read(dest/'goal_audit.json'),'Stored and independently recomputed native audits differ')
    return dict(case=case['id'],workers=metadata['workers'],decisions=metadata['decisions'],focal_inputs=goals['focal_inputs'],
                source=expected_source,done_sha256=sha(home/'DONE.json'))


def cases_for(mode):
    return read(study.OUT/'manifest.json')['cases' if mode=='main' else 'pilot_cases']


def preflight():
    source,files=study.fingerprint();manifest=read(study.OUT/'manifest.json')
    check(len(manifest['cases'])==360 and len(manifest['pilot_cases'])==4,'Unexpected registered population')
    check(read(study.OUT/'protocol.json')['private_assignment_suffix']==study.PROTOCOL_TEXT,'Unexpected native condition')
    check(files[str((BASE/'work.py').relative_to(study.ROOT))]==sha(BASE/'work.py'),'Native runner drift')
    return source,files


def worker(mode,shard):
    source,files=preflight()
    cases=[c for c in cases_for(mode) if c['shard']==shard]
    check(len(cases)==(4 if mode=='pilot' else 12),'Unknown native shard')
    if mode=='main':
        stamp=read(study.OUT/'freeze.json')
        check(stamp['source']==source and stamp['files']==files and stamp['protocol_sha256']==sha(study.OUT/'protocol.json'),
              'Main launch requires the current review freeze')
        for p in cases_for('pilot'):
            marker=study.OUT/'pilot'/p['id']/'DONE.json'
            check(stamp['pilot_evidence'][p['id']]==sha(marker),'Frozen pilot certificate changed')
    # Keep the original episode loop, service startup, pinned sampling, warm-ups,
    # Prometheus counters, GPU check, shard flock and per-case invocation byte-identical.
    spec=importlib.util.spec_from_file_location('review32_native_worker',BASE/'work.py')
    native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)
    native.OUT=study.OUT;native.PROGRAM=study.PROGRAM;native.fingerprint=study.fingerprint;native.completed=completed
    existing={p for c in cases for p in (study.OUT/mode/c['id']).glob('attempt-*')}
    def accept(home,dest,c,registration,key,frozen):
        if dest not in existing:
            return commit(home,dest,c,key,frozen)
        # Recovery occurs under the original shard lock, before any GPU service is opened.
        # Try complete prior attempts in order. Keep every incomplete or invalid attempt as evidence.
        for candidate in sorted(home.glob('attempt-*')):
            if not all((candidate/n).is_file() for n in ('launch.json','outcome.json','events.jsonl','fixture.json')):continue
            launch=read(candidate/'launch.json')
            if launch.get('source')!=key or launch.get('freeze')!=frozen:continue
            try:
                commit(home,candidate,c,key,frozen)
            except (AssertionError,ValueError,KeyError,OSError) as e:
                print('prior attempt did not pass replay',candidate.name,type(e).__name__,str(e)[:180],flush=True)
                continue
            return
    native.accept=accept
    native.run_shard(mode,shard)
    for c in cases:check(completed(study.OUT/mode/c['id'],source),'Shard ended before all assigned teams were committed')


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    job=sub.add_parser('worker');job.add_argument('mode',choices=('pilot','main'));job.add_argument('shard',type=int)
    pending=sub.add_parser('pending');pending.add_argument('stage',choices=('pilot','pure','mixed'))
    verify=sub.add_parser('verify');verify.add_argument('mode',choices=('pilot','main'));verify.add_argument('shard',nargs='?',type=int)
    sub.add_parser('preflight');sub.add_parser('freeze');a=p.parse_args()
    if a.command=='preflight':
        key,files=preflight();print(json.dumps(dict(source=key,files=len(files),formal=360,pilot=4)))
    elif a.command=='freeze':
        key,_=preflight()
        for c in cases_for('pilot'):verify_selected(study.OUT/'pilot'/c['id'],c,key)
        print(study.freeze())
    elif a.command=='worker':worker(a.mode,a.shard)
    elif a.command=='pending':
        key,_=preflight();mode='pilot' if a.stage=='pilot' else 'main'
        print(','.join(map(str,sorted({c['shard'] for c in cases_for(mode) if c['stage']==a.stage and not completed(study.OUT/mode/c['id'],key)}))))
    else:
        key,_=preflight();cases=[c for c in cases_for(a.mode) if a.shard is None or a.shard==c['shard']]
        check(bool(cases),'No such shard');items=[verify_selected(study.OUT/a.mode/c['id'],c,key) for c in cases]
        print(json.dumps(dict(verified=len(items),workers=sum(i['workers'] for i in items),decisions=sum(i['decisions'] for i in items))))


if __name__=='__main__':main()
