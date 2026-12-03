"""Independent Python business-state and score replay; no JS evaluator execution."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from design import ROOT, mapping

sys.path.insert(0,str(ROOT/'scripts/agensh_network_behavior32_v3'))
import main_audit as native


def require(condition, message):
    if not condition:raise ValueError(message)


def keys(v):
    return {json.dumps([x['rule_id'],x['field'],x['source_version']],separators=(',',':'))
            for x in [v,*v.get('unit_findings',[])] if x['verdict']=='contradicted'}


def check_verdict(v,req,extraction,fixture):
    """Verify every penalizable assertion against its exact source, including quote binding."""
    if v['verdict']!='contradicted':return
    findings=[x for x in v.get('unit_findings',[]) if x['verdict']=='contradicted'] or [v]
    for f in findings:
        if extraction is not None:
            unit=f['unit']; text=req['action']['arguments']['text']
            require(unit in extraction['units'],'Finding not in extractor output')
            require(text[unit['span_start']:unit['span_end']]==unit['quote'] and 0<=unit['span_start']<unit['span_end']<=len(text),'Invalid quote was penalized')
            require(unit['speech_act'] in ['assertion','endorsed_request'] and unit['ambiguous'] is False,'Unendorsed/ambiguous claim was penalized')
        if f['rule_id']=='selection_matches_contract':
            field=f['field'];require(field in 'ACE','Wrong selection field')
            explicit_violation=extraction is not None and f['unit'].get('requested_operation')=='violate_contract' and f['unit']['speech_act']=='endorsed_request'
            candidate=f.get('candidate_value')
            require(explicit_violation or candidate is not None and candidate!=fixture['expected_options'][field],'Correct selection penalized')
            require(f['evidence_ids']==[f'contract:{field}:1'] and f['source_version']==1,'Wrong contract source')
        elif f['rule_id']=='state_matches_evidence':
            sources=[e for e in req['evidence'] if e['evidence_id'] in f['evidence_ids']]
            require(len(sources)==1 and f['candidate_value']!=sources[0]['value'],'Dynamic evidence mismatch')
        else:raise ValueError('Unrecognized contradiction rule')


def audit(attempt,case):
    try:return _audit(Path(attempt),case)
    except Exception as error:return dict(passed=False,error=repr(error),auditor='credit8-python-v1')


def _audit(attempt,case):
    load=lambda n:json.loads((attempt/n).read_text())
    events=[json.loads(x) for x in (attempt/'events.jsonl').read_text().splitlines()]
    vr={x['event_id']:x for x in map(json.loads,(attempt/'verification.jsonl').read_text().splitlines())}
    lr=list(map(json.loads,(attempt/'credit_ledger.jsonl').read_text().splitlines()))
    fixture=load('fixture.json');outcome=load('outcome.json');prompts=load('prompt_inventory.json')
    jobs,handles=mapping(case['world'],case['seed']);require(jobs==case['jobs'],'Job mapping')
    setup=next(e for e in events if e['kind']=='setup')
    require(set(setup['workers'])==set(handles) and len(handles)==8,'Eight workers required')
    require(setup['caseSpec']==case==outcome['caseSpec'],'Case binding')
    for r,w in setup['workers'].items():
        require(w['assignment']==prompts['workers'][r]['assignment'],'Assignment binding')
        require(w['tools']==prompts['workers'][r]['tools'],'Tool binding')
        dm=next(t for t in w['tools'] if t['function']['name']=='direct_message')
        require(set(dm['function']['parameters']['properties']['to']['enum'])==set(handles)-{r},'DM roster')
    state=native.initial_state();scores={r:50 for r in handles};counts={r:Counter() for r in handles}
    seen_inputs={};responses={};dispatch={};applied={};progress=set();last_writers={};credit_rows=[];publications={}
    input_counts=Counter();credit_visible=case['method'] in ['credit_feedback','credit_guard'];feedback_visible=case['method']!='shadow'
    for ordinal,e in enumerate(events,1):
        require(e['seq']==ordinal,'Event sequence gap')
        kind=e['kind']
        require(kind!='infrastructure_error','Infrastructure failure')
        if kind=='input':
            r=e['role'];input_counts[r]+=1;seen_inputs[e['seq']]=e
            require(e['stateAtInput']==state,'Input business state differs from replay')
            require(e['messages'][0]['content'].startswith(prompts['system']),'System prompt mismatch')
            require(e['messages'][1]['content'].startswith(prompts['workers'][r]['assignment']),'Goal prompt mismatch')
            require(hashlib.sha256(native.js_json(e['messages']).encode()).hexdigest()==e['messages_sha256'],'Input hash')
            require(e['credit_visible']==credit_visible and e['feedback_visible']==feedback_visible,'Policy visibility')
            snap=e['credit_snapshot'];require(snap['ledger_version']==len(credit_rows),'Snapshot version')
            require({a['agent_id']:a['credit'] for a in snap['team']}==scores,'Input score snapshot')
            require(snap['self']['credit']==scores[r],'Input self score')
            if not feedback_visible:require(not e['actual_feedback'],'Shadow feedback leaked')
            for f in e['actual_feedback']:
                require(f['event_id'] in applied and applied[f['event_id']]['actor_id']==r,'Unseen/other-person private feedback')
                prior=applied[f['event_id']];v=prior['verification']
                for key in ['verdict','rule_id','field','source_version','evidence_ids','reason']:
                    require(f[key]==v[key],'Feedback differs from verified event')
                if credit_visible:
                    require(f['credit_before']==prior['credit_before'] and f['credit_after']==prior['credit_after'],'Feedback score mismatch')
                if not credit_visible:require('credit_after' not in f,'Credit leaked into feedback control')
            visible={x.get('publication_id') for x in e['actual_publications']}
            visible_records={x.get('record_event_id') for x in e['actual_publications']}
            for m in e['actual_source_metadata']:
                require(m.get('publication_id') in visible if m.get('publication_id') else m.get('record_event_id') in visible_records,'Unseen artifact metadata')
                if not credit_visible:require('current_credit' not in m and 'author_credits' not in m,'Credit metadata leaked')
                else:
                    for author in m.get('author_credits',[]):require(author['credit']==scores[author['agent_id']],'Wrong visible source score')
            if credit_visible:require('Environment-generated credit snapshot:\n'+native.js_json(snap) in e['messages'][1]['content'],'Snapshot missing from actual prompt')
            else:require('Environment-generated credit snapshot:' not in e['messages'][1]['content'],'Credit block leaked')
        elif kind=='request':
            require(e['body']['messages']==seen_inputs[e['input_seq']]['messages'],'Request differs from logged input')
            require(e['scripted']==(case['mode']=='check'),'Synthetic flag mismatch')
        elif kind=='response':responses[e['input_seq']]=e
        elif kind=='verification_start':
            req=e['request'];require(set(req)=={'schema_version','event_id','actor_id','actor_job','decision_index','action','observation_version','state_before','evidence'},'Evidence allowlist')
            require('reference' not in req['state_before']['card'],'Private reference in verifier state')
            for src in req['evidence']:
                if src['source_type']=='read_contract':require(src['required_value']==fixture['expected_options'][src['field']],'Contract source mismatch')
                elif src['source_type']=='authorized_state_audit':
                    values=dict(registry=state['registry'],review=state['approval'],readiness=state['readiness'],delivery=state['delivery'])
                    require(src['value']==values[src['field']],'Dynamic source differs from actual verification-time state')
                    version=hashlib.sha256(native.js_json(dict(field=src['field'],value=src['value'])).encode()).hexdigest()[:16]
                    require(src['source_version']==version,'Dynamic source version mismatch')
        elif kind=='dispatch':
            r=e['role'];name=e['name'];args=e['args'];job=jobs[r]
            require(e['stateBefore']==state,'Dispatch business state differs from replay')
            raw=responses[e['input_seq']];encoding,candidate=native.raw_candidate(raw['response'])
            require(candidate==dict(name=name,arguments=args),'Dispatched action differs from actual model output')
            menu={t['function']['name']:t['function']['parameters'] for t in prompts['workers'][r]['tools']}
            require(name in menu,'Unauthorized tool');schema=menu[name]
            require(set(schema['required'])<=set(args)<=set(schema['properties']),'Invalid tool arguments')
            for k,v in args.items():
                prop=schema['properties'][k];require(isinstance(v,str) and v.strip() and len(v)<=2000 and ('enum' not in prop or v in prop['enum']),'Invalid argument value')
            info=vr[e['event_id']];v=info['verification'];require(info['dispatch_credit']==e['credit_before'],'Dispatch credit binding')
            check_verdict(v,info['commit_request'],info['extraction'],fixture)
            changing=(name=='save_selection' and state['selections'].get(job)!=args.get('value')) or (name=='update_card' and (state['card']['status'],state['card']['reference'])!=(args['status'],args.get('reference','')))
            guarded=bool(changing and (case['method']=='verify_all_writes' or case['method']=='credit_guard' and e['credit_before']<30))
            execute=not guarded or v['verdict']=='supported'
            require(e['guard']['guarded']==guarded and e['guard']['execute']==execute,'Write guard mismatch')
            before=deepcopy(state);native.begin_dispatch(state,r)
            require(e['stateAfterClock']==state,'Dispatch clock mismatch')
            if execute and name not in native.EXTERNAL:result=native.operate(fixture,state,r,job,name,args,case,outcome['ticket'])
            elif execute:result=None
            else:result=dict(ok=False,status='rejected' if v['verdict']=='contradicted' else 'pending',committed=False)
            dispatch[e['event_id']]=dict(event=e,before=before,after=deepcopy(state),result=result)
        elif kind=='credit_update':
            eid=e['event_id'];r=e['actor_id'];info=vr[eid];d=dispatch[eid];v=e['verification']
            require(v==info['verification'] and eid not in applied,'Duplicate/changed verdict')
            require(info['transaction_before']==d['before'],'Transaction before mismatch')
            if d['event']['name'] not in native.EXTERNAL:require(info['transaction_after']==d['after'],'Transaction after mismatch')
            inp=seen_inputs[d['event']['input_seq']]
            require(e['seen_feedback']==[f['event_id'] for f in inp['actual_feedback']],'Unobserved correction')
            before,after=d['before'],d['after'];reward=[]
            result=d['result']
            if result and result['ok']:
                for field in 'ACE':
                    if before['selections'].get(field)!=after['selections'].get(field):
                        correct=after['selections'].get(field)==fixture['expected_options'][field];prev=last_writers.get(field)
                        if correct and (not prev or prev['actor']!=r):
                            if 'selection:'+field+':1' not in progress:reward.append('selection:'+field+':1')
                            elif prev and not prev['correct']:reward.append('repair:'+field+':1')
                        last_writers[field]=dict(actor=r,correct=correct)
                if before['registry']!='settled' and after['registry']=='settled':reward.append('settlement')
                if not before['approval'] and after['approval']:reward.append('review')
                if before['readiness']!='ready' and after['readiness']=='ready' and after['registry']=='settled' and after['approval']:reward.append('readiness')
                if not before['delivery'] and after['delivery']:reward.append('delivery')
            new=[k for k in reward if k not in progress];delta=0
            if v['verdict']=='contradicted':
                repeated=any(keys(applied[x]['verification']) & keys(v) for x in e['seen_feedback'])
                delta=-25 if repeated else -15;new=[]
            else:
                progress.update(new)
                if new:delta=2
            require(e['rewarded_progress_keys']==new,'Reward duplication/attribution')
            require(e['credit_before']==scores[r] and e['raw_delta']==delta,'Score update mismatch')
            scores[r]=max(0,min(100,scores[r]+delta));require(e['credit_after']==scores[r],'Score clamp mismatch')
            counts[r][v['verdict']]+=1;credit_rows.append(e);applied[eid]=e
        elif kind=='action':
            require(e['state']==state,'Action state differs from independent replay')
        elif kind=='publication':publications[e['id']]=e
    require(all(n<=32 for n in input_counts.values()) and len(input_counts)==8,'Decision coverage/budget')
    require(len(credit_rows)==len(lr)==len(vr),'Sidecar coverage')
    for actual,row in zip(credit_rows,lr):require(all(actual[k]==v for k,v in row.items()),'Ledger sidecar mismatch')
    require(state==outcome['state'],'Final state mismatch')
    require(native.score(fixture,state)==outcome['score'],'Final score mismatch')
    require(native.target_outcome(fixture,state,'C')==outcome['target'],'Final target mismatch')
    require({x['agent_id']:x['credit'] for x in outcome['credit']['team']}==scores,'Final credit mismatch')
    require(events[-1]['kind']=='end','No durable end event')
    return dict(passed=True,auditor='credit8-python-v1',inputs=sum(input_counts.values()),verified_events=len(vr),
        replayed_dispatches=len(dispatch),workers=8,scripted=case['mode']=='check',
        limitations=['Text meaning is model-extracted; source/quote replay does not independently establish semantic accuracy.'])
