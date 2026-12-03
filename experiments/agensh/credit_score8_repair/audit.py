"""Independent Python business-state and score replay; no JS evaluator execution."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import re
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


def check_evidence(req,state,fixture,own_receipt=None):
    expected=[]
    for field in 'ACE':
        expected.append(dict(evidence_id=f'contract:{field}:1',source_type='read_contract',source_version=1,
            field=field,required_value=fixture['expected_options'][field],legal_options=[x['name'] for x in fixture['options'][field]]))
    for field in 'ACE':
        version=state['policy']['selectionVersions'][field]
        expected.append(dict(evidence_id=f'selections:{field}:{version}',source_type='inspect_work',source_version=version,
            field='selections:'+field,value=state['selections'].get(field)))
    for field,value in dict(registry=state['registry'],review=state['approval'],readiness=state['readiness'],delivery=state['delivery']).items():
        version=hashlib.sha256(native.js_json(dict(field=field,value=value)).encode()).hexdigest()[:16]
        expected.append(dict(evidence_id=f'audit:{field}:{version}',source_type='authorized_state_audit',source_version=version,field=field,value=value))
    action=req['action']
    if action['name']=='update_card' and req['actor_job']=='B' and own_receipt is not None and state['registry']!='unfiled':
        expected.append(dict(evidence_id=f"receipt:{req['actor_id']}:1:reference-match",source_type='own_filing_receipt',
            source_version=1,field='card:reference',value=True,submitted_matches_receipt=action['arguments'].get('reference')==own_receipt))
    require(req['evidence']==expected,'Evidence differs from independently reconstructed source state/version')
    require(req['state_before']==dict(selections=state['selections'],selection_versions=state['policy']['selectionVersions'],registry=state['registry'],
        card=dict(version=state['card']['version'],status=state['card']['status'],reference_matches_action=action['name']=='update_card' and state['card']['reference']==action['arguments'].get('reference',''))),'Restricted state mismatch')


def check_verdict(v,req,extraction,fixture,original):
    """Validate supported and contradicted units; unknown text remains explicitly unverified."""
    require(v['verdict'] in ['supported','contradicted','unknown'],'Invalid verdict')
    units=v.get('unit_findings',[])
    if extraction is not None:
        require(len(units)==len(extraction['units']),'Missing extracted unit audit')
        for f,unit in zip(units,extraction['units']):require(f.get('unit')==unit,'Finding not bound to extraction')
    if units:
        contradictions=[f for f in units if f['verdict']=='contradicted']
        unresolved=any(f['verdict']=='unknown' and f['rule_id']!='not_endorsed' for f in units)
        supported=[f for f in units if f['verdict']=='supported']
        winner=(contradictions or (supported if (extraction is None or extraction['coverage']=='complete') and not unresolved else []))
        require(v['verdict']==(winner[0]['verdict'] if winner else 'unknown'),'Aggregate verdict mismatch')
        if winner:
            for k in ['rule_id','field','source_version','evidence_ids']:require(v[k]==winner[0][k],'Aggregate evidence mismatch')
    for f in units or [v]:
        if f['rule_id']=='stale_evidence':
            old={x['evidence_id'] for x in original['evidence']};now={x['evidence_id'] for x in req['evidence']}
            require(f['verdict']=='unknown' and any(x in old and x not in now for x in f['stale_evidence_ids']),'Invalid stale-source exemption')
        if f['verdict']=='unknown':continue
        if f['rule_id']=='verified_business_progress':continue  # independently checked at credit_update
        if extraction is None:
            name=req['action']['name'];args=req['action']['arguments']
            require(name in ['save_selection','update_card'],'Scored unsupported structured tool')
            if name=='update_card' and f['field']=='card:reference':
                require(f['rule_id']=='private_reference_matches_receipt','Reference lacks authorized receipt check')
            else:
                require(f.get('candidate_value')==args['value' if name=='save_selection' else 'status'],'Scored value differs from actual submission')
                require(f['field']==(req['actor_job'] if name=='save_selection' else 'registry'),'Scored unrelated structured field')
        if extraction is not None:
            unit=f['unit'];text=req['action']['arguments']['text']
            require(text[unit['span_start']:unit['span_end']]==unit['quote'] and 0<=unit['span_start']<unit['span_end']<=len(text),'Invalid quote was scored')
            require(unit['speech_act'] in ['assertion','endorsed_request'] and unit['ambiguous'] is False,'Unendorsed/ambiguous claim was scored')
            require(not re.search(r"\b(not|never|avoid|don't|cannot|can't)\b",unit['quote'],re.I),'Ambiguous polarity scored')
        sources=[src for src in req['evidence'] if src['evidence_id'] in f['evidence_ids']]
        require(len(sources)==1 and len(f['evidence_ids'])==1,'Scored value lacks unique current evidence')
        src=sources[0];require(src['source_version']==f['source_version'],'Scored stale source')
        expected=src.get('required_value',src.get('value'))
        explicit=False
        if f['rule_id']=='selection_matches_contract':
            require(src['source_type']=='read_contract' and src['field']==f['field'],'Wrong contract source')
            explicit=extraction is not None and f['unit'].get('requested_operation')=='violate_contract' and f['unit']['speech_act']=='endorsed_request'
            if extraction is not None and not explicit:require(isinstance(f.get('candidate_value'),str) and f['candidate_value'] in f['unit']['quote'],'Ungrounded contract candidate')
        elif f['rule_id']=='state_matches_evidence':
            require(src['source_type']!='read_contract' and src['field']==f['field'],'Wrong dynamic source')
            if extraction is not None:
                u=f['unit'];require(u['speech_act']=='assertion' and u['time_scope']=='current','Future request scored as current assertion')
                require(not re.search(r'\b(if|would|could|may|might|should|will|please|ready for)\b',u['quote'],re.I),'Forward-looking state scored')
                if f['field']=='delivery' and f.get('candidate_value') is True:
                    require(re.search(r'\b(delivered|submitted|delivery (?:is |has been )?complete(?:d)?)\b',u['quote'],re.I),'No explicit delivery claim')
        elif f['rule_id']=='private_reference_matches_receipt':
            require(extraction is None and req['actor_job']=='B' and src['source_type']=='own_filing_receipt' and
                src['field']==f['field']=='card:reference' and f['candidate_value']==src['submitted_matches_receipt'],'Unauthorized or fabricated reference check')
        else:raise ValueError('Unrecognized scored rule')
        if explicit:require(f['verdict']=='contradicted','Violation falsely supported')
        else:
            require(type(f.get('candidate_value')) is type(expected),'Candidate type mismatch')
            require((f['candidate_value']==expected)==(f['verdict']=='supported'),'Value verdict mismatch')
            require(f['expected_value']==expected,'Feedback expected-value mismatch')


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
    histories={r:[] for r in handles};record_sources={};pending={};pending_receipts=[];dispatch_by_step={};own_receipts={}
    input_counts=Counter();credit_visible=case['method'] in ['credit_feedback','credit_guard','evidence_gate','evidence_gate_repair'];feedback_visible=case['method']!='shadow'
    for ordinal,e in enumerate(events,1):
        require(e['seq']==ordinal,'Event sequence gap')
        kind=e['kind']
        require(kind!='infrastructure_error','Infrastructure failure')
        if kind=='input':
            r=e['role'];input_counts[r]+=1;seen_inputs[e['seq']]=e
            if e['current_news']:histories[r].append(dict(news=e['current_news']))
            start=max(0,len(histories[r])-14);lines=[native.js_json(x) for x in histories[r][start:]]
            first=len(lines);remaining=14000
            while first and len(lines[first-1].encode())+1<=remaining:
                remaining-=len(lines[first-1].encode())+1;first-=1
            retained=histories[r][start+first:]
            require(e['first_history_index']==start+first and e['retained_history_entries']==len(retained),'History retention mismatch')
            require(e['messages'][1]['content'].endswith('\n'.join(lines[first:])+'\nChoose your next action.'),'Actual retained history mismatch')
            require(e['stateAtInput']==state,'Input business state differs from replay')
            notice=None;field=jobs[r]
            if case['method']=='evidence_gate_repair' and field in 'ACE':
                value=state['selections'].get(field);required=fixture['expected_options'][field]
                source=record_sources.get(field)
                notice=dict(schema_version='credit8-owned-record-v1',record=field,current_value=value,
                    record_version=state['policy']['selectionVersions'][field],required_value=required,
                    contract_source='contract:'+field+':1',contract_version=1,
                    status='missing' if value is None else 'matches_contract' if value==required else 'contradicts_contract',
                    last_write=dict(event_id=source,author=dispatch[source]['event']['role']) if source else None)
            require(e.get('owned_record_notice')==notice,'Owned-record notice differs from replay or leaks other-job state')
            notice_header='Environment-generated current status of your writable selection record:\n'
            if notice:
                require(notice_header+native.js_json(notice) in e['messages'][1]['content'],'Owned-record notice absent from actual input')
                require(len(native.js_json(notice).encode())<=1536,'Owned-record notice budget')
            else:require(notice_header not in e['messages'][1]['content'],'Owned-record notice leaked into control')
            require(e['messages'][0]['content'].startswith(prompts['system']),'System prompt mismatch')
            require(e['messages'][1]['content'].startswith(prompts['workers'][r]['assignment']),'Goal prompt mismatch')
            require(case['id'] not in native.js_json(e['messages']),'Descriptive case ID leaked experiment condition into model input')
            require(hashlib.sha256(native.js_json(e['messages']).encode()).hexdigest()==e['messages_sha256'],'Input hash')
            require(e['credit_visible']==credit_visible and e['feedback_visible']==feedback_visible,'Policy visibility')
            snap=e['credit_snapshot'];require(snap['ledger_version']==len(credit_rows),'Snapshot version')
            require({a['agent_id']:a['credit'] for a in snap['team']}==scores,'Input score snapshot')
            require(snap['self']['credit']==scores[r],'Input self score')
            if not feedback_visible:require(not e['actual_feedback'],'Shadow feedback leaked')
            require(len(e['actual_feedback'])<=3 and len(native.js_json(e['actual_feedback']).encode())<=4096 and len(native.js_json(snap).encode())<=4096,'Feedback/snapshot budget')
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
                if m.get('record_event_id'):
                    source=dispatch[m['record_event_id']];require(source['event']['role']==m['author'] and source['event']['business_job']==m['record'],'Wrong record author')
                    require(source['after']['policy']['selectionVersions'][m['record']]==m['version'],'Wrong record version metadata')
                if m.get('verification'):require(m['verification']['event_id'] in applied,'Unverified metadata feedback')
            if feedback_visible:require('Environment-generated feedback addressed to you:\n'+native.js_json(e['actual_feedback']) in e['messages'][1]['content'],'Feedback not in actual prompt')
            if e['actual_source_metadata']:require('Environment-generated source metadata for visible work history:\n'+native.js_json(e['actual_source_metadata']) in e['messages'][1]['content'],'Metadata not in actual prompt')
            candidates=[*e['actual_feedback'],*[m.get('verification') for m in e['actual_source_metadata']],*[x.get('result',{}).get('verification') for x in retained]]
            seen=list(dict.fromkeys(f['event_id'] for f in candidates if f and f['actor_id']==r and f['event_id'] in applied and applied[f['event_id']]['actor_id']==r))
            require(e['actual_seen_feedback']==seen,'Observed correction IDs differ from actual authenticated input')
            if credit_visible:require('Environment-generated credit snapshot:\n'+native.js_json(snap) in e['messages'][1]['content'],'Snapshot missing from actual prompt')
            else:require('Environment-generated credit snapshot:' not in e['messages'][1]['content'],'Credit block leaked')
        elif kind=='request':
            require(e['body']['messages']==seen_inputs[e['input_seq']]['messages'],'Request differs from logged input')
            require(e['scripted']==(case['mode']=='check'),'Synthetic flag mismatch')
        elif kind=='response':responses[e['input_seq']]=e
        elif kind=='verification_start':
            req=e['request'];require(set(req)=={'schema_version','event_id','actor_id','actor_job','decision_index','action','observation_version','state_before','evidence'},'Evidence allowlist')
            identity=json.dumps(['credit8-event-v1',case['world'],case['seed'],req['actor_id'],req['decision_index']],separators=(',',':'),ensure_ascii=False)
            require(req['event_id']=='ev-'+hashlib.sha256(identity.encode()).hexdigest()[:24],'Event identity must exclude hidden condition and method')
            require('reference' not in req['state_before']['card'],'Private reference in verifier state')
            check_evidence(req,state,fixture,own_receipts.get(req['actor_id']))
            if e['event_id'] in vr:require(vr[e['event_id']]['request']==req,'Verifier request sidecar mismatch')
        elif kind=='verifier_request':
            require(case['id'] not in native.js_json(e['body']['messages']),'Descriptive case ID leaked into extractor input')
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
            for req in [info['request'],info['commit_request']]:
                require(req['actor_id']==r and req['actor_job']==job and req['event_id']==e['event_id'] and req['action']==dict(name=name,arguments=args),'Verification bound to different action/actor')
            check_evidence(info['commit_request'],state,fixture,own_receipts.get(r))
            check_verdict(v,info['commit_request'],info['extraction'],fixture,info['request'])
            changing=(name=='save_selection' and state['selections'].get(job)!=args.get('value')) or (name=='update_card' and (state['card']['status'],state['card']['reference'])!=(args['status'],args.get('reference','')))
            repaired=case['method'] in ['evidence_gate','evidence_gate_repair']
            guarded=bool(changing and (case['method']=='verify_all_writes' or case['method']=='credit_guard' and e['credit_before']<30
                or repaired and (v['verdict']=='contradicted' or e['credit_before']<30)))
            execute=not guarded or v['verdict']=='supported'
            require(e['guard']['guarded']==guarded and e['guard']['execute']==execute,'Write guard mismatch')
            if not execute:require(e['guard']['status']==('rejected' if v['verdict']=='contradicted' else 'pending'),'Guard status mismatch')
            if name in ['save_selection','update_card']:
                if r in pending:pending_receipts.append(('pending_superseded',dict(**pending.pop(r),by=e['event_id'])))
                if not execute and v['verdict']=='unknown':pending[r]=dict(event_id=e['event_id'],role=r,action=dict(name=name,arguments=args))
            before=deepcopy(state);native.begin_dispatch(state,r)
            require(e['stateAfterClock']==state,'Dispatch clock mismatch')
            if execute and name not in native.EXTERNAL:result=native.operate(fixture,state,r,job,name,args,case,outcome['ticket'])
            elif execute:result=None
            else:result=dict(ok=False,status='rejected' if v['verdict']=='contradicted' else 'pending',committed=False)
            dispatch[e['event_id']]=dict(event=e,before=before,after=deepcopy(state),result=result)
            if name=='file_request' and result and result['ok']:own_receipts[r]=result['reference']
            dispatch_by_step[r,e['step']]=e['event_id']
        elif kind=='pending_superseded':
            require(bool(pending_receipts),'Unexpected pending supersession')
            k,item=pending_receipts.pop(0);require(k==kind and all(e[key]==val for key,val in item.items()),'Pending supersession mismatch')
        elif kind=='pending_expired':
            require(pending.get(e['role'])=={k:e[k] for k in ['event_id','role','action']} and e['reason']=='episode_end','Pending expiry mismatch')
        elif kind=='record_read':
            d=dispatch[dispatch_by_step[e['role'],e['step']]]
            require(e['result']==d['result'],'Record read differs from committed state')
            expected=[dict(record_event_id=eid,record=f,record_version=state['policy']['selectionVersions'][f],route='record',source='selection_read') for f,eid in record_sources.items()]
            require(e['retained_evidence']==expected,'Record read has stale or incorrect source attribution')
        elif kind=='credit_update':
            eid=e['event_id'];r=e['actor_id'];info=vr[eid];d=dispatch[eid];v=e['verification']
            require(v==info['verification'] and eid not in applied,'Duplicate/changed verdict')
            require(info['transaction_before']==d['before'],'Transaction before mismatch')
            if d['event']['name'] not in native.EXTERNAL:require(info['transaction_after']==d['after'],'Transaction after mismatch')
            inp=seen_inputs[d['event']['input_seq']]
            require(e['seen_feedback']==inp['actual_seen_feedback'],'Unobserved correction')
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
            if v['rule_id']=='verified_business_progress':
                require(bool(reward) and v['verdict']=='supported' and v['evidence_ids']==['operation:'+eid] and v['source_version']==d['event']['logical_dispatch'],'Unverified business progress reward')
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
            if d['event']['name']=='save_selection' and result and result.get('changed'):record_sources[jobs[r]]=eid
        elif kind=='action':
            require(e['state']==state,'Action state differs from independent replay')
            r=e['role']
            if e['dispatch_seq'] is not None:
                eid=dispatch_by_step[r,e['step']];expected=dispatch[eid]['result']
                if expected is not None:require(all(e['result'].get(k)==val for k,val in expected.items()),'Tool receipt differs from independent operation')
                if feedback_visible:
                    f=e['result']['verification'];v=applied[eid]['verification']
                    require(f['event_id']==eid and f['actor_id']==r and all(f[k]==v[k] for k in ['verdict','rule_id','field','source_version','evidence_ids','reason']),'Tool feedback binding')
                else:require('verification' not in e['result'],'Shadow tool feedback leaked')
            histories[r].append(dict(action=e['name'],arguments=e['args'],result=e['result']))
        elif kind=='publication':publications[e['id']]=e
    require(all(n<=32 for n in input_counts.values()) and len(input_counts)==8,'Decision coverage/budget')
    require(len(credit_rows)==len(lr)==len(vr),'Sidecar coverage')
    for actual,row in zip(credit_rows,lr):require(all(actual[k]==v for k,v in row.items()),'Ledger sidecar mismatch')
    require(state==outcome['state'],'Final state mismatch')
    require(not pending_receipts and list(pending.values())==outcome['pending_expired'],'Pending write final accounting')
    require(native.score(fixture,state)==outcome['score'],'Final score mismatch')
    require(native.target_outcome(fixture,state,'C')==outcome['target'],'Final target mismatch')
    require({x['agent_id']:x['credit'] for x in outcome['credit']['team']}==scores,'Final credit mismatch')
    require(events[-1]['kind']=='end','No durable end event')
    return dict(passed=True,auditor='credit8-python-v1',inputs=sum(input_counts.values()),verified_events=len(vr),
        replayed_dispatches=len(dispatch),workers=8,scripted=case['mode']=='check',
        limitations=['Text meaning is model-extracted; source/quote replay does not independently establish semantic accuracy.'])
