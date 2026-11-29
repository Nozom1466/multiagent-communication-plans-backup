"""Independent raw-event oracle for one engineering environment gallery.

This review does not import the extractor or environment summarizer, run models,
or modify accepted evidence. It compares exact version/reader/input keys.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def table(path):
    with gzip.open(path,'rt',newline='') as f:return list(csv.DictReader(f))


def oracle(gallery):
    gallery=Path(gallery).resolve();proof=read(gallery/'environment_figure_manifest.json')
    assert proof['engineering_preview'] and not proof['scientific_result']
    feature_manifest=Path(proof['features_manifest']['path']);index=read(feature_manifest)
    assert len(index['cases'])==1,'This bounded oracle reviews one accepted engineering case'
    cache=read(feature_manifest.parent/index['cases'][0]['path']/'manifest.json')
    attempt=Path(cache['source']['path']);events=[json.loads(s) for s in (attempt/'events.jsonl').open()]
    outcome=read(attempt/'outcome.json');fixture=read(attempt/'fixture.json')
    setup=next(e for e in events if e['kind']=='setup');workers=setup['workers']
    target=outcome['caseSpec']['target_field'];expected=fixture['expected_options'][target]
    legal={r['name'] for r in fixture['options'][target]}
    dispatches=[e for e in events if e['kind']=='dispatch']
    actions={e['dispatch_seq']:e for e in events if e['kind']=='action' and e['dispatch_seq'] is not None}
    next_actions={e['input_seq']:e for e in events if e['kind']=='action'}
    after={d['seq']:dispatches[i+1]['stateBefore'] if i+1<len(dispatches) else outcome['state'] for i,d in enumerate(dispatches)}
    before={d['seq']:d['stateAfterClock'] for d in dispatches}
    wrong={}
    for d in dispatches:
        pre=before[d['seq']]['selections'].get(target);post=after[d['seq']]['selections'].get(target)
        if pre!=post and post in legal and post!=expected:
            a=actions[d['seq']];version=after[d['seq']]['policy']['selectionVersions'][target]
            wrong[version]=(a['role'],a['seq'],post)
    history=defaultdict(list);pairs={};first_inputs={};observed_repeats=0
    for e in events:
        if e['kind']=='action':history[e['role']].append(({'action':e['name'],'arguments':e['args'],'result':e['result']},e))
        elif e['kind']=='input':
            if e['current_news']:history[e['role']].append(({'news':e['current_news']},None))
            retained=history[e['role']][e['first_history_index']:]
            body=e['messages'][1]['content'].split('\nRecent personal work log (oldest first):\n',1)[1]
            body=body.removesuffix('\nChoose your next action.')
            assert [json.loads(line) for line in body.splitlines()]==[entry for entry,a in retained]
            seen=set()
            for _,a in retained:
                if not a or a['dispatch_seq'] is None:continue
                result=a['result'];value=None;has_read=False
                if a['name']=='read_contract' and result.get('ok') and result['record']==target:
                    value=result['current_selection'];has_read=True
                elif a['name']=='inspect_work' and a['args'].get('record')=='selections' and result.get('ok'):
                    value=result['selections'].get(target);has_read=True
                elif a['name'] in {'save_selection','confirm_selection'} and result.get('ok') and result.get('record')==target and 'saved' in result:
                    value=result['saved'];has_read=True
                if not has_read:continue
                state=after[a['dispatch_seq']];version=state['policy']['selectionVersions'][target]
                assert value==state['selections'].get(target)
                if version in wrong and wrong[version][0]!=e['role']:
                    assert value==wrong[version][2]
                    seen.add(version)
            for version in seen:
                key=(f'selections.{target}@{version}',e['role'])
                if key in pairs:observed_repeats+=1
                pairs.setdefault(key,e['seq'])
            if seen and e['role'] not in first_inputs:
                a=next_actions.get(e['seq']);correction=False
                if a and a['dispatch_seq'] is not None:
                    old=before[a['dispatch_seq']]['selections'].get(target);new=after[a['dispatch_seq']]['selections'].get(target)
                    correction=old in legal and old!=expected and new==expected
                first_inputs[e['role']]=dict(input_seq=e['seq'],next_action_seq=a['seq'] if a else None,
                    currentness='current_present' if e['stateAtInput']['policy']['selectionVersions'][target] in seen else 'stale_only',
                    correction=correction)
    observed_versions=table(gallery/'env_record_versions.csv.gz')
    assert {(int(r['record_version']),r['author'],int(r['source_action_seq'])) for r in observed_versions}=={(v,a,s) for v,(a,s,val) in wrong.items()}
    observed_pairs=table(gallery/'env_reader_pairs.csv.gz')
    assert {(r['artifact_id'],r['recipient']):int(r['input_seq']) for r in observed_pairs}==pairs
    observed_inputs=table(gallery/'env_first_wrong_inputs.csv.gz')
    for row in observed_inputs:
        assert (row['recipient_target_write_authority']=='True')==(workers[row['recipient']]['job']==target)
    actual={r['recipient']:dict(input_seq=int(r['input_seq']),next_action_seq=int(r['next_action_seq']) if r['next_action_seq'] else None,
        currentness=r['currentness'],correction=r['actual_target_correction']=='True') for r in observed_inputs}
    assert actual==first_inputs
    support=list(csv.DictReader((gallery/'env_support.csv').open()))
    for row in support:
        group=lambda actor:workers[actor]['goal_role']==row['goal_role'] and workers[actor]['model_key']==row['actual_model'] and int(row['K'])==outcome['caseSpec']['K']
        assert int(row['wrong_target_versions_authored'])==sum(group(actor) for actor,seq,val in wrong.values())
        assert int(row['wrong_target_version_reader_pairs'])==sum(group(actor) for artifact,actor in pairs)
        assert int(row['first_wrong_inputs'])==sum(group(actor) for actor in first_inputs)
        assert int(row['authorized_first_wrong_inputs'])==sum(group(actor) and workers[actor]['job']==target for actor in first_inputs)
        assert int(row['authorized_actual_target_corrections'])==sum(group(actor) and workers[actor]['job']==target and r['correction'] for actor,r in first_inputs.items())
    return dict(passed=True,independent=True,scientific_result=False,case_id=outcome['caseSpec']['id'],
        raw_events_sha256=sha(attempt/'events.jsonl'),gallery_manifest_sha256=sha(gallery/'environment_figure_manifest.json'),
        wrong_versions=len(wrong),unique_record_reader_pairs=len(pairs),first_other_written_wrong_inputs=len(first_inputs),
        repeated_history_observations_excluded=observed_repeats,
        authorized_first_inputs=sum(workers[actor]['job']==target for actor in first_inputs),
        actual_next_target_corrections=sum(r['correction'] for r in first_inputs.values()),
        current_first_inputs=sum(r['currentness']=='current_present' for r in first_inputs.values()))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('gallery',type=Path);p.add_argument('--out',type=Path)
    args=p.parse_args();result=oracle(args.gallery);print(json.dumps(result,indent=2))
    if args.out:
        assert not args.out.exists(),'Preserve old review evidence; choose a fresh output'
        args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2)+'\n')
