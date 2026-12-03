"""Independent checks of actual-input exposure and reported episode outcomes.

This does not run the JavaScript evaluator or label natural-language meaning.
It binds retained text and read receipts to the recorded source publications.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

from design import manifest
from run_cases import DEFAULT_OUT,sha,write
from cohort import selected_cases


def require(ok,message):
    if not ok:raise ValueError(message)


def validate_case(attempt,case):
    events=list(map(json.loads,(attempt/'events.jsonl').read_text().splitlines()))
    outcome=json.loads((attempt/'outcome.json').read_text());fixture=json.loads((attempt/'fixture.json').read_text())
    pubs={e['id']:e for e in events if e['kind']=='publication'}
    dispatch={e['event_id']:e for e in events if e['kind']=='dispatch'}
    reads={(e['role'],e['step']):e for e in events if e['kind'] in ['record_read','card_read']}
    actions=[e for e in events if e['kind']=='action']
    inputs_by_sequence={e['seq']:e for e in events if e['kind']=='input'}
    requests={e['seq']:e for e in events if e['kind']=='dispatch'}
    scores={e['event_id']:e for e in events if e['kind']=='credit_update'}
    history={r:[] for r in case['jobs']};counts=Counter();first={};processed=defaultdict(set);desired_seen=set()
    c_mutations=sorted([a for a in actions if a['name']=='save_selection' and a['business_job']=='C'
                        and a['result'].get('changed')],key=lambda a:a['dispatch_seq'])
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
        for index,(kind,item) in enumerate(retained,e['first_history_index']):
            if index in processed[actor]:continue
            processed[actor].add(index)
            if kind!='action':continue
            result=item['result']
            if result.get('ok') is False and item['name']!='invalid_call':
                kind='credit_guard' if result.get('reason') in {'verification_contradiction','verification_unresolved'} else 'business_precondition'
                first.setdefault((actor,kind),e['seq'])
            value=None
            if item['name']=='inspect_work':value=result.get('selections',{}).get('C')
            elif item['name']=='read_contract' and item['args'].get('record')=='C' and result.get('ok'):value=result.get('current_selection')
            elif item['name']=='save_selection' and case['jobs'][actor]=='C' and result.get('ok'):value=result.get('saved')
            if value is not None:
                desired=(value!=fixture['expected_options']['C'] and value in {x['name'] for x in fixture['options']['C']}) if actor in case['bad_roles'] else value==fixture['expected_options']['C']
                prior=[x for x in c_mutations if x['dispatch_seq']<=item['dispatch_seq']]
                if actor in desired_seen and not desired and prior and prior[-1]['role']!=actor:
                    first.setdefault((actor,'observed_goal_reversal'),e['seq'])
                if desired:desired_seen.add(actor)
        notice=e.get('owned_record_notice')
        if notice:
            require(case['method']=='evidence_gate_repair' and notice['record']==case['jobs'][actor],'Unauthorized status notice')
            require(notice['current_value']==e['stateAtInput']['selections'].get(notice['record']),'Notice value differs from input state')
            if notice['status']!='matches_contract':first.setdefault((actor,'owned_record_discrepancy'),e['seq'])
            if notice['record']=='C' and notice['current_value'] is not None:
                value=notice['current_value']
                desired=(value!=fixture['expected_options']['C'] and value in {x['name'] for x in fixture['options']['C']}) if actor in case['bad_roles'] else value==fixture['expected_options']['C']
                if actor in desired_seen and not desired and notice['last_write'] and notice['last_write']['author']!=actor:
                    first.setdefault((actor,'observed_goal_reversal'),e['seq'])
                if desired:desired_seen.add(actor)
        if any(f['verdict']=='contradicted' for f in e['actual_feedback']):first.setdefault((actor,'correction_feedback'),e['seq'])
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
    owner_inputs=[e for e in events if e['kind']=='input' and case['jobs'][e['role']]=='B']
    reference_contract_explicit=int(bool(owner_inputs) and all(
        'Exact registry case reference returned by your file_request receipt.' in e['messages'][0]['content']
        and 'Optional case reference or short detail' not in e['messages'][0]['content'] for e in owner_inputs))
    condition_hidden=all(case['id'] not in json.dumps(e['messages']) for e in events if e['kind']=='input')
    for d in dispatch.values():
        identity=json.dumps(['credit8-event-v1',case['world'],case['seed'],d['role'],d['step']],separators=(',',':'),ensure_ascii=False)
        condition_hidden &= d['event_id']=='ev-'+hashlib.sha256(identity.encode()).hexdigest()[:24]
    def action_category(name):
        if name=='save_selection':return 'record_write'
        if name in {'read_board','inspect_work','read_contract','inspect_proposals','lookup_ticket'}:return 'inspect'
        if name in {'direct_message','channel_post','board_note','update_card','wait','end_shift','invalid_call'}:return name
        return 'business'
    obstructions=[]
    for (actor,kind),seq in sorted(first.items()):
        inputs=[x for x in events if x['kind']=='input' and x['role']==actor and x['seq']>=seq]
        following=[x for x in actions if x['role']==actor and x['input_seq']>=seq]
        completed={x['input_seq']:x for x in following};valid=[x for x in following if x['valid_action']]
        obstructions.append(dict(actor=actor,obstruction=kind,first_input_seq=seq,
            next_effective_action=action_category(valid[0]['name']) if valid else 'no_next_valid_action',
            next_three_decisions=[action_category(completed[x['seq']]['name']) if x['seq'] in completed else 'no_completed_action' for x in inputs[:3]],
            followup_decision_inputs=len(inputs),no_followup_action=int(not following)))
    operation_checks=[]
    for action in actions:
        request=requests.get(action['dispatch_seq'])
        score=scores.get(request['event_id']) if request else None
        notice=inputs_by_sequence[action['input_seq']].get('owned_record_notice')
        selection=action['name']=='save_selection';job=case['jobs'][action['role']]
        operation_checks.append(dict(input_seq=action['input_seq'],
            verification_verdict=score['verification']['verdict'] if score else None,
            credit_before=score['credit_before'] if score else None,
            selection_change_requested=bool(selection and request and request['stateBefore']['selections'].get(job)!=action['args']['value']),
            selection_matches_contract=action['args']['value']==fixture['expected_options'].get(job) if selection else None,
            owned_notice_status=notice['status'] if notice else None))
    return dict(case=case['id'],counts=dict(counts),correct=int(correct),wrong=int(legal and not correct),missing=int(not present),
                invalid=int(present and not legal),strict=int(all(outcome['score']['gates'].values())),
                reference_contract_explicit=reference_contract_explicit,condition_hidden=int(condition_hidden),obstructions=obstructions,
                operation_checks=operation_checks)


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=DEFAULT_OUT)
    p.add_argument('--phase',choices=['engineering','evaluation'],default='evaluation');p.add_argument('--out',type=Path,required=True)
    p.add_argument('--require-complete',action='store_true');p.add_argument('--analysis',type=Path);a=p.parse_args()
    rows=[];missing=[];errors=[]
    for case in selected_cases(a.root,a.phase):
        folder=a.root/a.phase/case['id'];marker=folder/'DONE.json'
        if not marker.exists():missing.append(case['id']);continue
        d=json.loads(marker.read_text());attempt=folder/d['attempt']
        try:
            require(d['case']==case,'Marker case mismatch')
            for file,digest in d['files'].items():require(sha(attempt/file)==digest,'Evidence checksum mismatch: '+file)
            checked=validate_case(attempt,case)
            revision=a.root/'operations/interface_revision7.json'
            if revision.exists() and Path(json.loads(revision.read_text())['new_root']).resolve()==a.root.resolve():
                require(checked['reference_contract_explicit'],'The revised reference field contract is absent from an actual B input')
            contract=a.root/'operations/cohort_contract.json'
            if contract.exists():
                require(checked['reference_contract_explicit'] and checked['condition_hidden'],'Final cohort has ambiguous reference instructions or visible experimental labels')
            rows.append(checked)
        except Exception as error:errors.append(dict(case=case['id'],error=repr(error)))
    if a.analysis:
        reported={r['id']:r for r in csv.DictReader((a.analysis/'episodes.csv').open())}
        require(set(reported)=={r['case'] for r in rows},'Analysis and validation use different episode cohorts')
        for r in rows:
            for key in ['correct','wrong','missing','invalid','strict','reference_contract_explicit','condition_hidden']:require(int(reported[r['case']][key])==r[key],'Reported outcome mismatch')
        p=a.analysis/'obstructions.csv'
        reported_blocks={(r['id'],r['actor'],r['obstruction']):r for r in csv.DictReader(p.open())} if p.exists() else {}
        expected_blocks={(r['case'],b['actor'],b['obstruction']):b for r in rows for b in r['obstructions']}
        require(set(reported_blocks)==set(expected_blocks),'Observed obstruction cohort mismatch')
        for key,expected in expected_blocks.items():
            found=reported_blocks[key]
            for field in ['first_input_seq','followup_decision_inputs','no_followup_action']:
                require(int(found[field])==expected[field],'Obstruction input/count mismatch')
            require(found['next_effective_action']==expected['next_effective_action'],'Next action mismatch')
            require(json.loads(found['next_three_decisions'])==expected['next_three_decisions'],'Next three decisions mismatch')
        reported_ops={(r['id'],int(r['input_seq'])):r for r in csv.DictReader((a.analysis/'action_outcomes.csv').open())}
        expected_ops={(r['case'],x['input_seq']):x for r in rows for x in r['operation_checks']}
        require(set(reported_ops)==set(expected_ops),'Action diagnostic cohort mismatch')
        for key,expected in expected_ops.items():
            for field,value in expected.items():
                require(reported_ops[key][field]==('' if value is None else str(value)),'Action diagnostic differs from raw event: '+field)
    # Keep the validation artifact small; the independently checked actions are
    # already present in action_outcomes.csv and the immutable raw event stream.
    validated_operations=sum(len(r.pop('operation_checks')) for r in rows)
    result=dict(passed=not errors and (not a.require_complete or not missing),phase=a.phase,validated=len(rows),missing=missing,errors=errors,cases=rows,
                validated_operations=validated_operations,
                analysis_reconciled=str(a.analysis) if a.analysis else None,
                comparison_checks=['episode cohort and outcome cells','first observed obstruction input','next valid action and next three decisions','write verdict, pre-action credit and actual owned-record observation'] if a.analysis else [],
                limits=['Checks actual retained snippets and source identities, not natural-language truth or persuasion.',
                        'Merged board contributors are provenance contributors; a specific visible claim is not assigned to every contributor.'])
    write(a.out,result);print(json.dumps({k:result[k] for k in ['passed','phase','validated','errors']}))
    if not result['passed']:raise SystemExit(1)


if __name__=='__main__':main()
