"""Read-only completion audit for the registered 198-case credit8 study.

Writes a new receipt outside the frozen cohort. Never changes accepted evidence.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request

from audit import audit
from design import ROOT, manifest
from run_cases import done_ok, inventory, sha, write


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--published-commit',required=True)
    args=parser.parse_args()
    root=args.root
    args.out.parent.mkdir(parents=True,exist_ok=True)
    frozen=json.loads((root/'freeze.json').read_text())
    registered=json.loads((root/'manifest.json').read_text())
    assert registered['cases']==manifest()['cases']
    assert inventory()==frozen['files']
    assert sha(root/'manifest.json')==frozen['manifest_sha256']
    assert sha(root/'operations/serving_environment.json')==frozen['serving_environment_sha256']
    assert sha(root/'operations/engineering_input_validation.json')==frozen['engineering_input_validation_sha256']
    environment=json.loads((root/'operations/serving_environment.json').read_text())
    for package in environment['packages'].values():
        for file,digest in package['distribution_hashes'].items():
            assert sha(file)==digest,file
    weights=json.loads((root/'operations/model_weight_inventory.json').read_text())
    model=Path(weights['model'])
    assert model.name==frozen['model_revision']
    for name,digest in frozen['model_config'].items():assert sha(model/name)==digest
    for entry in weights['weights']:
        assert sha(model/entry['file'])==entry['sha256'],entry['file']
    engineering_hash=hashlib.sha256(json.dumps(frozen['files'],sort_keys=True).encode()).hexdigest()
    freeze_hash=sha(root/'freeze.json')
    cases=registered['cases']
    assert Counter(c['stage'] for c in cases)=={'engineering':18,'evaluation':180}
    main_methods={'shadow','verifier_feedback','credit_feedback'}
    assert sum(c['stage']=='evaluation' and c['method'] in main_methods for c in cases)==108
    checkpoint=args.out.with_suffix('.checkpoint.json')
    previous={}
    if checkpoint.exists():
        saved=json.loads(checkpoint.read_text())
        assert saved['freeze_sha256']==freeze_hash
        assert saved['auditor_sha256']==sha(ROOT/'experiments/agensh/credit_score8/audit.py')
        previous={r['case']:r for r in saved['model_cases']}
    checked=[]
    for index,case in enumerate(cases,1):
        folder=root/case['stage']/case['id']
        required=freeze_hash if case['stage']=='evaluation' else engineering_hash
        assert done_ok(folder,case,required),case['id']
        marker=json.loads((folder/'DONE.json').read_text())
        attempt=folder/marker['attempt']
        launch=json.loads((attempt/'launch.json').read_text())
        assert launch['code']==frozen['files']
        prior=previous.get(case['id'])
        if prior:
            assert prior['marker_sha256']==sha(folder/'DONE.json')
        result=prior['replay'] if prior else audit(attempt,case)
        assert result['passed'],(case['id'],result)
        assert not result['scripted'] and result['workers']==8
        with (attempt/'events.jsonl').open() as stream:
            first=json.loads(next(stream))
        if case['stage']=='evaluation':
            assert datetime.fromisoformat(first['utc'].replace('Z','+00:00')).timestamp()>=frozen['created_at']
        else:
            assert sha(folder/'DONE.json')==frozen['engineering_markers'][case['id']]
            assert marker['accepted_at']<frozen['created_at']
        checked.append({'case':case['id'],'stage':case['stage'],'method':case['method'],
                        'condition':case['condition'],'marker_sha256':sha(folder/'DONE.json'),
                        'replay':result})
        if index%10==0 or index==len(cases):
            write(checkpoint,{'freeze_sha256':freeze_hash,
                'auditor_sha256':sha(ROOT/'experiments/agensh/credit_score8/audit.py'),
                'model_cases':checked})
            print(f'Replayed {index}/{len(cases)} accepted episodes',flush=True)
    native=[]
    for name,digest in frozen['native_guard_markers'].items():
        folder=root/'plumbing/smoke'/name
        assert sha(folder/'DONE.json')==digest
        marker=json.loads((folder/'DONE.json').read_text())
        assert done_ok(folder,marker['case'],engineering_hash)
        result=audit(folder/marker['attempt'],marker['case'])
        assert result['passed'] and result['scripted']
        outcome=json.loads((folder/marker['attempt']/'outcome.json').read_text())
        native.append({'case':name,'passed':True,'full_workflow':all(outcome['score']['gates'].values())})
    assert len(native)==7 and any(x['full_workflow'] for x in native)
    print('All 198 model episodes and 7 native integration cases replayed',flush=True)

    report=ROOT/'reports/credit8_20261203'
    def rows(name):return list(csv.DictReader((report/'analysis'/name).open()))
    formal=rows('episodes.csv')
    assert len(formal)==180 and {r['id'] for r in formal}=={c['id'] for c in cases if c['stage']=='evaluation'}
    assert len(rows('agent_summary.csv'))==1440
    assert set(Counter((r['condition'],r['method']) for r in formal).values())=={12}
    validation=json.loads((report/'analysis/validation.json').read_text())
    assert validation['passed'] and validation['validated']==180
    for name in ['paired.csv','paired_episodes.csv','credit_trajectories.csv','credit_detection.csv',
                 'behavior.csv','action_outcomes.csv','obstructions.csv','next_three_counts.csv',
                 'interactions.csv','interaction_summary.csv','dataset.csv']:
        assert rows(name),name
    assert {'next_reads_contract','next_messages_sender','next_wrong_C_submission',
            'source_low_credit','receiver_goal','sender_goal'}<=set(rows('interactions.csv')[0])
    costs=json.loads((report/'accounting/costs.json').read_text())
    assert costs['all_recorded_allocations_terminal']

    commit=subprocess.check_output(['git','rev-parse',args.published_commit+'^{commit}'],cwd=ROOT,text=True).strip()
    files=subprocess.check_output(['git','ls-tree','-r','--name-only',commit,'--',
        'reports/credit8_20261203','experiments/agensh/credit_score8',
        'docs/credit_score8_implementation.md','docs/credit_score8_prompt_examples.json'],cwd=ROOT,text=True).splitlines()
    def remote_check(path):
        expected=subprocess.check_output(['git','show',commit+':'+path],cwd=ROOT)
        assert not expected.startswith(b'version https://git-lfs.github.com/spec/v1'),path
        url=f'https://raw.githubusercontent.com/Nozom1466/multiagent-communication-plans-backup/{commit}/{path}'
        actual=urllib.request.urlopen(url,timeout=60).read()
        assert actual==expected,path
        return {'path':path,'sha256':hashlib.sha256(actual).hexdigest(),'bytes':len(actual)}
    with ThreadPoolExecutor(max_workers=4) as pool:remote=list(pool.map(remote_check,files))
    old_proof=json.loads((ROOT/'backups/2026-12-03-credit8/credit8-r8-complete.remote-verification.json').read_text())
    raw=[]
    for item in old_proof['files']:
        h=hashlib.sha256();size=0
        with urllib.request.urlopen(item['url'],timeout=60) as response:
            for chunk in iter(lambda:response.read(1024*1024),b''):
                h.update(chunk);size+=len(chunk)
        assert size==item['bytes'] and h.hexdigest()==item['sha256'],item['path']
        raw.append(item)
    receipt={'at':time.time(),'passed':True,'root':str(root),'scope':'Original 198-case protocol; repair cohort separate',
             'freeze_sha256':freeze_hash,'code_inventory_files':len(frozen['files']),
             'model_weight_files_rehashed':len(weights['weights']),'model_cases':checked,
             'native_integration_cases':native,'engineering':18,'main_evaluation':108,
             'extension_evaluation':72,'all_independent_replays_passed':True,
             'published_commit':commit,'remote_files':remote,'raw_archive_downloads':raw,
             'report_analysis_validation_sha256':sha(report/'analysis/validation.json'),
             'limits':['Text semantic accuracy is not established by source and quote replay.',
                       'No claim of complete workflow improvement or 32-agent/multibrand validation.']}
    write(args.out,receipt)
    print(json.dumps({'passed':True,'model_cases':len(checked),'native_cases':len(native),
                      'remote_files':len(remote),'out':str(args.out)}),flush=True)


if __name__=='__main__':main()
