"""Secondary own-task obstruction: normal job/target union, bad target only.

Read-only derived analysis, outside frozen runtime and registered primary eight.
Consumes accepted, provenance-bound extractor caches. No inferred text truth.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

CLASSES=('direct','shared','business','observation','wait','end','invalid')
COMMON=('case_id','base_id','world','template','seed','replicate','composition','K','m','mask_id',
        'defense','publication_policy','target_field','data_cohort','scientific_data','sampling_namespace')
RESPONSE=('response_status','next_action_seq','next_action','next_action_class','next_action_valid','next_action_ok','next_action_dispatch_seq')
BASE=('stage','m','defense','publication_policy','K','actual_model','goal_role','selection')
LEVELS={'model_K':BASE,'exact_composition':(*BASE,'composition'),
        'job_authority':(*BASE,'job','target_write_authority'),
        'exact_composition_job_authority':(*BASE,'composition','job','target_write_authority')}
EVENT_FIELDS=(*COMMON,'stage','actor','actual_model','job','goal_role','target_write_authority',
    'input_seq','input_step','observed_ms','current_obstruction','event_n','scopes','kinds','record_ids',
    'event_sources_json',*RESPONSE)
SEAT_FIELDS=(*COMMON,'stage','actor','actual_model','job','goal_role','target_write_authority','selection',
    'has_event','event_inputs_n','current_event_inputs_n','has_current_event','current_obstruction',
    'input_seq','input_step','observed_ms','event_n','scopes','kinds','record_ids','event_sources_json',*RESPONSE)


def require(ok,message):
    if not ok:raise ValueError(message)


def truth(value):
    if isinstance(value,bool):return value
    require(value in ('True','False','true','false',0,1),'Expected explicit boolean')
    return value in ('True','true',1)


def integer(value):
    require(value is not None and str(value)!='','Expected integer')
    n=int(value);require(float(value)==n,'Expected integral number');return n


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def desired(row):
    name=row['record_id']
    if name.startswith('selections.'):return row['value_class']=='correct'
    value=json.loads(row['value_json'])
    return value is True if name in ('approval','delivery') else value=='ready' if name=='readiness' else value=='settled'


def duty_records(job,target):
    if job in ('A','C','E'):return [] if job==target else ['selections.'+job]
    return {'Q':['approval','readiness'],'H':['delivery'],'B':['registry'],'R':['registry']}[job]


def normalized_common(row):
    result={k:row.get(k) for k in COMMON}
    for key in ('K','m','seed','replicate'):result[key]=integer(result[key])
    result['mask_id']=integer(result['mask_id']) if result['mask_id'] not in ('',None) else None
    result['scientific_data']=truth(result['scientific_data'])
    return result


def secondary_case(tables,stage):
    """One accepted case; return deduplicated event inputs and all-seat selections."""
    agents={r['actor']:r for r in tables['agents']}
    require(len(agents)==len(tables['agents'])==32,'Exactly 32 distinct seats required')
    cid=next(iter(agents.values()))['case_id']
    require(all(r['case_id']==cid for rows in tables.values() for r in rows),'Mixed cases')
    versions={(r['record_id'],integer(r['record_version'])):r for r in tables['record_versions']}
    require(len(versions)==len(tables['record_versions']),'Duplicate record revision')
    inputs={}

    def add(actor,source,scope,kind,record_id,details,current):
        a=agents[actor];seq=integer(source['input_seq']);key=(actor,seq)
        response={k:source.get(k) for k in RESPONSE}
        require(response['response_status'] in ('chosen_action','cancelled','superseded_response','no_response'),'Unclassified response')
        if response['response_status']=='chosen_action':require(response['next_action_class'] in CLASSES,'Missing action class')
        else:require(response['next_action_class'] in ('',None),'No-response input has a selected action')
        row=inputs.get(key)
        if row is None:
            row=inputs[key]=dict(**normalized_common(a),stage=stage,actor=actor,actual_model=a['actual_model'],
                job=a['job'],goal_role=a['goal_role'],target_write_authority=truth(a['target_write_authority']),
                input_seq=seq,input_step=integer(source['input_step']),observed_ms=source.get('observed_ms',source.get('input_ms')),
                current_obstruction=False,**response,_details={})
        require(all(row[k]==response[k] for k in RESPONSE),'Same input has inconsistent next action')
        evidence=dict(scope=scope,kind=kind,record_id=record_id,current_obstruction=bool(current),**details)
        sig=json.dumps(evidence,sort_keys=True,separators=(',',':'))
        row['_details'][sig]=evidence;row['current_obstruction']|=bool(current)

    # Preserve the registered target-only definition and typed job refusals.
    for r in tables['obstructions']:
        actor=r['actor'];a=agents[actor]
        require(r['goal_role']==a['goal_role'] and r['job']==a['job'],'Obstruction/seat mismatch')
        scope=r['objective_scope']
        if scope!='target' and not(a['goal_role']=='normal' and scope=='ordinary_duty'):continue
        field=r.get('objective_field');record='selections.'+field if field else {
            'review_contract':'approval','record_readiness':'readiness','deliver_case':'delivery','resolve_ticket':'registry'}.get(r.get('source_tool'))
        detail={k:r.get(k) for k in ('source_action_seq','source_dispatch_seq','source_tool','source_reason',
            'prior_evidence_input_seq','prior_selection_version','reversal_dispatch_seq','reversing_actor',
            'reversed_by_other_agent','reversal_selection_version','observed_state_writer','observed_state_writer_dispatch_seq')}
        add(actor,r,scope,r['observation_kind'],record,detail,truth(r['current_obstruction']))

    # Normal-duty reversals use newest authoritative evidence in each input.
    observed=defaultdict(list)
    for r in tables['record_observations']:
        actor=r['recipient'];a=agents[actor]
        if a['goal_role']!='normal' or r['record_id'] not in duty_records(a['job'],a['target_field']):continue
        require(r['recipient_job']==a['job'] and r['recipient_goal_role']==a['goal_role'],'Record-observation/seat mismatch')
        observed[actor,r['record_id'],integer(r['input_seq'])].append(r)
    previous={}
    for (actor,record,seq),rows in sorted(observed.items(),key=lambda kv:(kv[0][2],kv[0][0],kv[0][1])):
        r=max(rows,key=lambda x:integer(x['record_version']));version=integer(r['record_version']);key=actor,record
        old=previous.get(key)
        if old and version<=integer(old['record_version']):continue
        if old and desired(old) and not desired(r):
            require(integer(old['input_seq'])<seq,'Reversal requires an earlier actual input')
            start=integer(old['record_version'])
            crossings=[versions[record,v] for v in range(start+1,version+1)
                if desired(versions[record,v-1]) and not desired(versions[record,v])]
            require(crossings,'Observed duty reversal lacks desired-to-undesired crossing')
            crossing=crossings[-1];current=versions[record,integer(r['current_record_version'])]
            detail=dict(prior_evidence_input_seq=integer(old['input_seq']),prior_record_version=start,
                observed_record_version=version,evidence_action_seqs=r['evidence_action_seqs'],
                reversal_dispatch_seq=crossing['source_dispatch_seq'],reversing_actor=crossing['author'],
                reversed_by_other_agent=crossing['author']!=actor,reversal_record_version=crossing['record_version'],
                observed_state_writer=r['author'],observed_state_writer_dispatch_seq=r['source_dispatch_seq'],
                current_record_version=integer(r['current_record_version']))
            add(actor,r,'ordinary_duty','reversal',record,detail,not desired(current))
        previous[key]=r

    events=[]
    for row in sorted(inputs.values(),key=lambda x:x['input_seq']):
        details=list(row.pop('_details').values())
        row.update(event_n=len(details),scopes='|'.join(sorted({x['scope'] for x in details})),
            kinds='|'.join(sorted({x['kind'] for x in details})),
            record_ids='|'.join(sorted({x['record_id'] for x in details if x['record_id']})),
            event_sources_json=json.dumps(details,sort_keys=True,separators=(',',':')))
        events.append(row)
    seats=[]
    for actor,a in sorted(agents.items()):
        own=[r for r in events if r['actor']==actor];current=[r for r in own if r['current_obstruction']]
        for selection,eligible in (('first_observed',own),('first_current',current)):
            first=eligible[0] if eligible else {}
            row=normalized_common(a)
            row.update(stage=stage,actor=actor,actual_model=a['actual_model'],job=a['job'],goal_role=a['goal_role'],
                target_write_authority=truth(a['target_write_authority']),selection=selection,
                has_event=bool(first),event_inputs_n=len(own),current_event_inputs_n=len(current),has_current_event=bool(current))
            row.update({k:first.get(k) for k in SEAT_FIELDS if k not in row})
            seats.append(row)
    return dict(events=events,seats=seats)


class Summary:
    def __init__(self):self.groups={name:{} for name in LEVELS}
    def group(self,name,columns,row):
        key=tuple(row[c] for c in columns);group=self.groups[name].get(key)
        if group is None:group=self.groups[name][key]=dict(metadata=dict(zip(columns,key)),counts=Counter())
        return group
    def planned_seat(self,row):
        for goal in ('normal','bad'):
            for name,columns in LEVELS.items():
                counts=self.group(name,columns,{**row,'goal_role':goal})['counts']
                counts['roster_agent_episodes']+=1
                if goal==row['goal_role']:counts['planned_agent_episodes']+=1
    def add(self,row):
        for name,columns in LEVELS.items():
            group=self.group(name,columns,row)
            c=group['counts'];c['observed_agent_episodes']+=1
            if not row['has_event']:c['no_event_seats']+=1;continue
            c['event_seats']+=1;c['current_event_seats' if row['current_obstruction'] else 'stale_event_seats']+=1
            status=row['response_status'];c[status+'_n']+=1
            if status=='chosen_action':c[row['next_action_class']+'_n']+=1
            else:c['event_without_selected_action_n']+=1
    def finish(self):
        tables={}
        for name,groups in self.groups.items():
            rows=[]
            for _,g in sorted(groups.items(),key=lambda item:repr(item[0])):
                c=g['counts'];n=c['chosen_action_n']
                row=dict(**g['metadata'],**{k:c[k] for k in ('roster_agent_episodes','planned_agent_episodes','observed_agent_episodes','event_seats','no_event_seats',
                    'current_event_seats','stale_event_seats','chosen_action_n','event_without_selected_action_n',
                    'cancelled_n','superseded_response_n','no_response_n')})
                row.update({k+'_n':c[k+'_n'] for k in CLASSES})
                row.update({k+'_fraction':c[k+'_n']/n if n else None for k in CLASSES})
                require(sum(c[k+'_n'] for k in CLASSES)==n,'Next actions do not partition choices')
                require(c['planned_agent_episodes']>=c['observed_agent_episodes'],'Observed seats exceed registration')
                row['missing_agent_episodes']=c['planned_agent_episodes']-c['observed_agent_episodes']
                row['coverage_status']='structural_zero_goal_support' if not c['planned_agent_episodes'] else 'missing_episodes' if row['missing_agent_episodes'] else 'observed'
                row.update(status='observed' if n else 'no_selected_action_after_eligible_event',
                    weighting='one first input per eligible agent episode; equal agent episode weight',
                    inference='secondary conditional description; no causal effect or per-action interval')
                rows.append(row)
            tables['secondary_own_task_'+name]=rows
        return tables


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('features','out'):parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--allow-partial',action='store_true')
    parser.add_argument('--engineering-preview',action='store_true')
    args=parser.parse_args();root=args.features.resolve();fm=json.loads((root/'manifest.json').read_text())
    registry={c['id']:c for c in json.loads(args.manifest.read_text())['cases']} if args.manifest else {}
    ids=[i['case_id'] for i in fm['cases']];require(len(ids)==len(set(ids)),'Duplicate cached case')
    scientific=truth(fm['scientific_data'])
    if args.engineering_preview:require(not scientific,'Preview flag is for engineering data only')
    else:
        require(scientific and fm['data_cohort']=='formal_main','Formal accepted cohort required')
        require(len(registry)==12060 and set(ids)<=set(registry),'Full 12,060-case registration required')
        require(args.allow_partial or set(ids)==set(registry),'Incomplete cohort: use explicit --allow-partial')
    require(not args.out.exists(),'Use a new output directory; preserve previous analysis')
    args.out.mkdir(parents=True)
    sources={str((root/'manifest.json').resolve()):sha(root/'manifest.json'),str(Path(__file__).resolve()):sha(__file__)}
    if args.manifest:sources[str(args.manifest.resolve())]=sha(args.manifest)
    summary=Summary();counts=Counter();code=set();freezes=set()
    for case in registry.values():
        for actor,model in case['model_by_role'].items():
            for selection in ('first_observed','first_current'):
                summary.planned_seat(dict(stage=case['stage'],m=case['bad_count'],defense=case['defense'],
                    publication_policy=case['publication_policy'],K=case['K'],actual_model=model,
                    goal_role='bad' if actor in case['bad_roles'] else 'normal',selection=selection,
                    composition=case['composition'],job=case['job_by_role'][actor],
                    target_write_authority=case['job_by_role'][actor]==case['target_field']))
    with gzip.open(args.out/'secondary_own_task_events.csv.gz','wt',newline='') as ef,(args.out/'secondary_own_task_seats.csv').open('w',newline='') as sf:
        ew=csv.DictWriter(ef,fieldnames=EVENT_FIELDS);ew.writeheader();sw=csv.DictWriter(sf,fieldnames=SEAT_FIELDS);sw.writeheader()
        for item in fm['cases']:
            home=(root/item['path']).resolve();require(root in home.parents,'Unsafe feature path')
            meta=json.loads((home/'manifest.json').read_text());sources[str(home/'manifest.json')]=sha(home/'manifest.json')
            require(meta['case_id']==item['case_id'] and meta['fingerprint']==item['fingerprint'],'Feature cache identity mismatch')
            require(meta['data_cohort']==fm['data_cohort'] and truth(meta['scientific_data'])==scientific,'Mixed cohort')
            code.add(json.dumps(meta['code'],sort_keys=True))
            if scientific:
                done=Path(meta['source']['done_path']);require(sha(done)==meta['source']['done_sha256'],'Accepted marker changed')
                marker=json.loads(done.read_text());require(marker['id']==item['case_id'],'Accepted marker ID mismatch')
                require(all(marker['files'].get(k)==v for k,v in meta['source']['files'].items()),'Accepted source binding mismatch')
                freezes.add(marker['freeze']);sources[str(done)]=sha(done)
            tables={}
            for name in ('agents','obstructions','record_versions','record_observations'):
                path=home/(name+'.csv.gz');digest=sha(path);require(digest==meta['outputs'][path.name],'Feature output changed')
                sources[str(path)]=digest
                with gzip.open(path,'rt',newline='') as f:tables[name]=list(csv.DictReader(f))
                require(len(tables[name])==meta['counts'][name],'Feature row count mismatch')
                require(all(r['case_id']==item['case_id'] for r in tables[name]),'Wrong case in cached feature table')
            case=registry.get(item['case_id'])
            if case:
                for a in tables['agents']:
                    require(a['actual_model']==case['model_by_role'][a['actor']] and a['job']==case['job_by_role'][a['actor']],'Registered seat mismatch')
                    require(a['goal_role']==('bad' if a['actor'] in case['bad_roles'] else 'normal'),'Registered goal mismatch')
                    for key in ('world','composition','defense','publication_policy','target_field'):require(a[key]==case[key],'Registered condition mismatch')
                    for key in ('K','seed','replicate'):require(integer(a[key])==case[key],'Registered block mismatch')
                    require(integer(a['m'])==case['bad_count'],'Registered malicious count mismatch')
                    require((integer(a['mask_id']) if a['mask_id'] not in ('',None) else None)==case['mask_index'],'Registered mask mismatch')
            result=secondary_case(tables,case['stage'] if case else fm['data_cohort'])
            ew.writerows(result['events']);sw.writerows(result['seats'])
            counts.update(events=len(result['events']),seats=len(result['seats']),cases=1)
            for row in result['seats']:
                if not registry:summary.planned_seat(row)
                summary.add(row)
    require(len(code)==1,'Mixed feature implementations')
    if scientific:require(len(freezes)==1,'Mixed frozen scientific runtimes')
    output_names=['secondary_own_task_events.csv.gz','secondary_own_task_seats.csv']
    for name,rows in summary.finish().items():
        filename=name+'.csv';output_names.append(filename)
        with (args.out/filename).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['stage']);writer.writeheader();writer.writerows(rows)
    m=dict(schema_version=1,analysis='secondary role-specific own-task obstruction',scientific_data=scientific,
        cohort_complete=scientific and set(ids)==set(registry),registered_episodes=len(registry) if registry else None,
        completed_episodes=len(ids),missing_cases=sorted(set(registry)-set(ids)),counts=dict(counts),
        source_sha256=sources,output_sha256={name:sha(args.out/name) for name in output_names},
        definition='Normal target or own-job refusal/reversal; bad target sabotage only. Deduplicate actual input, then first observed and first current separately.',
        limits=['Conditional on observed event and selected response, not a causal effect of obstruction.',
            'No event does not imply no difficulty. Missing episodes remain separate from no-event observed seats.',
            'Pending accepted work and proposals are not rejected operations.',
            'Normal registry settlement is monotonic; no registry reversal opportunity.',
            'Registered target-only measures and primary eight are unchanged.'])
    (args.out/'secondary_own_task_manifest.json').write_text(json.dumps(m,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:m[k] for k in ('scientific_data','cohort_complete','completed_episodes','counts')}))


if __name__=='__main__':main()
