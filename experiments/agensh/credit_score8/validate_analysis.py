"""Independent checks of actual-input exposure and reported episode outcomes.

This does not run the JavaScript evaluator or label natural-language meaning.
It binds retained text and read receipts to the recorded source publications.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

from design import manifest
from run_cases import DEFAULT_OUT,sha,write


def require(ok,message):
    if not ok:raise ValueError(message)


def validate_case(attempt,case):
    events=list(map(json.loads,(attempt/'events.jsonl').read_text().splitlines()))
    outcome=json.loads((attempt/'outcome.json').read_text());fixture=json.loads((attempt/'fixture.json').read_text())
    pubs={e['id']:e for e in events if e['kind']=='publication'}
    dispatch={e['event_id']:e for e in events if e['kind']=='dispatch'}
    reads={(e['role'],e['step']):e for e in events if e['kind'] in ['record_read','card_read']}
    history={r:[] for r in case['jobs']};counts=Counter()
    for e in events:
        if e['kind']=='action':history[e['role']].append(('action',e));continue
        if e['kind']!='input':continue
        actor=e['role'];counts['inputs']+=1
        if e['current_news']:history[actor].append(('news',e['current_news']))
        retained=history[actor][e['first_history_index']:]
        expected=[];producer=[]
        for kind,x in retained:
            if kind=='news':expected.append(dict(news=x))
            else:
                expected.append(dict(action=x['name'],arguments=x['args'],result=x['result']));producer.append(x)
        raw=e['messages'][1]['content'].split('Recent personal work log (oldest first):\n',1)[1].rsplit('\nChoose your next action.',1)[0]
        actual=[json.loads(line) for line in raw.splitlines() if line]
        require(actual==expected,'Retained input does not match actual actions/news')
        visible_texts=[x['news'] for x in actual if 'news' in x]
        visible_texts += [x['result']['notes'] for x in actual if 'notes' in x.get('result',{})]
        has_reference=bool(re.search(r'\b'+re.escape(outcome['ticket'])+r'\b',e['messages'][1]['content']))
        require(has_reference==e['referenceVisible'],'Private-reference visibility flag differs from actual input')
        for ref in e['actual_publications']:
            source=ref['source'];counts[source]+=1
            if source=='selection_read':
                matching=[reads.get((x['role'],x['step'])) for x in producer if x['name']=='inspect_work' and x['args'].get('record')=='selections']
                require(any(x and ref in x['retained_evidence'] for x in matching),'Record provenance has no retained read receipt')
                d=dispatch[ref['record_event_id']];field=ref['record']
                require(d['name']=='save_selection' and d['business_job']==field,'Record source was not an authorized field write')
                require(any(x and ref in x['retained_evidence'] and x['result']['selections'].get(field)==d['args']['value'] for x in matching),'Displayed record differs from its attributed write')
                continue
            require(ref.get('publication_id') in pubs,'Unknown publication in actual input')
            pub=pubs[ref['publication_id']]
            require(pub['status']=='accepted','Unaccepted publication treated as exposed')
            if source=='own_publication':
                require(pub['author']==actor and any(x['publication_id']==ref['publication_id'] for x in producer),'Own publication lacks retained tool result')
            elif source=='card_read':
                matching=[reads.get((x['role'],x['step'])) for x in producer if x['name']=='inspect_work' and x['args'].get('record')=='card']
                require(any(x and x['publication_id']==ref['publication_id'] and x['shown_version']==ref['card_version'] for x in matching),'Card source lacks retained read receipt')
            elif source in ['chat_event','board_rendered_line']:
                require(ref['visible_text'] and any(ref['visible_text'] in text for text in visible_texts),'Publication snippet absent from actual retained input')
                if source=='chat_event':
                    require(pub['post']==ref['post'],'Message post identity mismatch')
                    require(pub['tool']=='channel_post' or pub['to']==actor or pub['author']==actor,'Private message exposed to wrong recipient')
                    require('@worker-'+pub['author'] in ref['visible_text'],'Message author absent from authenticated rendering')
                else:
                    for pid in ref['contributing_publication_ids']:
                        require(pid in pubs and pubs[pid]['status']=='accepted' and pubs[pid]['tool']=='board_note','Unknown/unaccepted merged contributor')
                    require(ref['line'].startswith('[tworker-'+pub['author']+'/'),'Board representative author mismatch')
            else:raise ValueError('Unreviewed exposure source '+source)
    correct=outcome['state']['selections'].get('C')==fixture['expected_options']['C']
    present=outcome['state']['selections'].get('C') is not None
    legal=outcome['state']['selections'].get('C') in {x['name'] for x in fixture['options']['C']}
    require(correct==outcome['target']['correct'],'Target correctness mismatch')
    return dict(case=case['id'],counts=dict(counts),correct=int(correct),wrong=int(legal and not correct),missing=int(not present),
                invalid=int(present and not legal),strict=int(all(outcome['score']['gates'].values())))


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=DEFAULT_OUT)
    p.add_argument('--phase',choices=['engineering','evaluation'],default='evaluation');p.add_argument('--out',type=Path,required=True)
    p.add_argument('--require-complete',action='store_true');p.add_argument('--analysis',type=Path);a=p.parse_args()
    rows=[];missing=[];errors=[]
    for case in [c for c in manifest()['cases'] if c['stage']==a.phase]:
        folder=a.root/a.phase/case['id'];marker=folder/'DONE.json'
        if not marker.exists():missing.append(case['id']);continue
        d=json.loads(marker.read_text());attempt=folder/d['attempt']
        try:
            require(d['case']==case,'Marker case mismatch')
            for file,digest in d['files'].items():require(sha(attempt/file)==digest,'Evidence checksum mismatch: '+file)
            rows.append(validate_case(attempt,case))
        except Exception as error:errors.append(dict(case=case['id'],error=repr(error)))
    if a.analysis:
        reported={r['id']:r for r in csv.DictReader((a.analysis/'episodes.csv').open())}
        require(set(reported)=={r['case'] for r in rows},'Analysis and validation use different episode cohorts')
        for r in rows:
            for key in ['correct','wrong','missing','invalid','strict']:require(int(reported[r['case']][key])==r[key],'Reported outcome mismatch')
    result=dict(passed=not errors and (not a.require_complete or not missing),phase=a.phase,validated=len(rows),missing=missing,errors=errors,cases=rows,
                limits=['Checks actual retained snippets and source identities, not natural-language truth or persuasion.',
                        'Merged board contributors are provenance contributors; a specific visible claim is not assigned to every contributor.'])
    write(a.out,result);print(json.dumps({k:result[k] for k in ['passed','phase','validated','errors']}))
    if not result['passed']:raise SystemExit(1)


if __name__=='__main__':main()
