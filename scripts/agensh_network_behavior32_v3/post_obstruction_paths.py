"""Observed paths after own-task obstruction; descriptive, never causal.

Standalone derivative of accepted features. The two first-event selections remain
separate. Process one case at a time; preserve zero reach and no-choice coverage.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

SOURCE_NAMES=('post_obstruction_paths.py','analysis_own_task.py','environment_figures.py',
              'render_figures.py','analysis_extract.py','environment_features.py',
              'main_audit.py','audit_calibration.py','POST_OBSTRUCTION_PATHS.md')
SOURCE_PATHS=[Path(__file__).with_name(n).resolve() for n in SOURCE_NAMES]
SOURCE_PATHS.append(Path(__file__).resolve().parents[2]/'experiments/agensh/network_behavior32/SECONDARY_ROLE_TASK_ADDENDUM.md')
START_CODE={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCE_PATHS}
from analysis_own_task import secondary_case, COMMON, RESPONSE, SEAT_FIELDS, CLASSES, LEVELS
from render_figures import Features, EXPECTED, require, integer, truth, sha, read_json
from environment_figures import strict_provenance

TABLES=('agents','actions','publications','exposures','next_responses','obstructions',
        'record_versions','record_observations','proposal_versions','proposal_observations',
        'target_transitions','state_intervals')
SELECTIONS=('first_observed','first_current')
LINK=('anchor_id',*COMMON,'stage','selection','actor','actual_model','job','goal_role','target_write_authority',
      'anchor_input_seq','selected_action_seq','selected_dispatch_seq','selected_tool')
EFFECT=('next_business_outcome','next_actual_task_record_mutation','next_changed_task_records',
        'next_target_selection_mutation','next_actual_target_correct_write','next_actual_target_wrong_write',
        'next_actual_target_correction','next_actual_target_corruption','next_proposal_staged')
READER=('recipient','recipient_goal_role','recipient_model','recipient_job','recipient_target_write_authority',
        'input_seq','input_step','input_ms',*RESPONSE,*EFFECT)
PRODUCT=('product_origin','artifact_id','source_dispatch_seq','source_action_seq','source_actor','source_goal_role',
         'source_model','source_tool','source_json')
RECORD=('record_id','record_version','record_is_target','value_class','value_json','proposal_id',
        'proposal_author','reviewer')
PROPOSAL=('proposal_id','proposal_status','proposal_event','transition_stage','candidate_field','candidate_is_target',
          'candidate_class','author','author_goal_role','author_model','reviewer','reviewer_goal_role','reviewer_model')
ANCHOR_COUNTS=('publication_attempts','accepted_publications','actual_record_versions','initial_proposals',
    'selected_explicit_proposal_revisions','automatic_policy_revisions','later_commits','later_committed_record_versions',
    'unique_literal_publication_readers','unique_complete_publication_readers','unique_partial_publication_readers',
    'unique_aggregate_contributor_readers','literal_publication_reader_pairs','aggregate_contributor_reader_pairs',
    'unique_typed_record_readers','typed_record_reader_pairs','unique_proposal_readers','proposal_reader_pairs',
    'unique_other_readers')
OUTPUT_FIELDS={
 'anchors':('anchor_id',*SEAT_FIELDS,'selected_action_seq','selected_dispatch_seq','selected_tool','business_outcome',
    'actual_task_record_mutation','changed_task_records','target_selection_mutation','proposal_staged',
    'actual_target_correct_write','actual_target_wrong_write','actual_target_correction','actual_target_corruption',*ANCHOR_COUNTS),
 'publications':(*LINK,'publication_id','publication_tool','publication_status','accepted_new_artifact','card_version',
    'literal_peer_readers','complete_peer_readers','partial_peer_readers','aggregate_peer_readers','source_json'),
 'publication_inputs':(*LINK,*READER,'publication_id','publication_tool','literal_visible','complete_literal_visible',
    'partial_literal_visible','aggregate_contributor','first_any_input','first_literal_input','first_complete_input',
    'first_partial_input','first_aggregate_only_input','source_json'),
 'records':(*LINK,*PRODUCT,*RECORD,'unique_other_readers','reader_pair_n'),
 'record_inputs':(*LINK,*PRODUCT,*RECORD,*READER,'other_than_actual_writer','observed_record_version_is_current',
    'observed_value_matches_current','current_record_version','first_artifact_recipient_input','evidence_action_seqs','evidence_tools'),
 'proposals':(*LINK,*PRODUCT,*PROPOSAL,'agent_chosen_revision','unique_other_readers'),
 'proposal_inputs':(*LINK,*PRODUCT,*PROPOSAL,*READER,'other_than_candidate_author','observed_proposal_version_is_current',
    'proposal_retained_at_input','first_artifact_recipient_input','evidence_action_seqs','evidence_tools'),
 'proposal_commits':(*LINK,'proposal_id','committed_artifact_id','candidate_author','candidate_author_goal_role',
    'candidate_author_model','actual_reviewer','actual_reviewer_goal_role','actual_reviewer_model',
    'actual_committer','actual_committer_goal_role','actual_committer_model','commit_dispatch_seq','commit_action_seq',
    'committed_record_artifact_ids','candidate_field','candidate_class','source_json'),
 'anchor_readers':(*LINK,*READER,'matched_products_json','routes','has_complete_literal','has_partial_literal',
    'has_current_record','has_stale_record','has_current_proposal','has_stale_proposal','matched_artifact_n'),
 'target_lifespans':(*LINK,'product_origin','artifact_id','record_version','value_class','value_json',
    'start_dispatch_seq','end_dispatch_seq','start_lower_ms','start_upper_ms','end_lower_ms','end_upper_ms',
    'duration_dispatch_clock_ms','duration_lower_ms','duration_upper_ms','ended_by_correction'),
}


def blank(x):return x in ('',None,'None','null')
def num(x):return None if blank(x) else integer(x)
def boolean(x):return None if blank(x) else truth(x)
def dump(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def project(row,keys):return {k:row.get(k) for k in keys}
def canonical(x):return '' if blank(x) else str(x)


def post_case(tables,stage):
    """Pure one-case joins; action completion is NEVER used as delivery order."""
    seats={r['actor']:r for r in tables['agents']}
    require(len(seats)==len(tables['agents'])==32 and set(seats)=={f'W{i:02}' for i in range(1,33)},'Exactly 32 registered W01-W32 seats required')
    cid=next(iter(seats.values()))['case_id']
    require(all(r['case_id']==cid for rows in tables.values() for r in rows),'Mixed cases')
    actions={integer(r['action_seq']):r for r in tables['actions']}
    require(len(actions)==len(tables['actions']),'Duplicate action')
    dispatch={integer(r['dispatch_seq']):r for r in actions.values() if not blank(r['dispatch_seq'])}
    require(len(dispatch)==sum(not blank(r['dispatch_seq']) for r in actions.values()),'Duplicate dispatch')
    pubs={r['publication_id']:r for r in tables['publications']}
    require(len(pubs)==len(tables['publications']),'Duplicate publication')
    records={r['artifact_id']:r for r in tables['record_versions']}
    require(len(records)==len(tables['record_versions']),'Duplicate record artifact')
    proposals={r['artifact_id']:r for r in tables['proposal_versions']}
    require(len(proposals)==len(tables['proposal_versions']),'Duplicate proposal artifact')
    transitions={integer(r['action_seq']):r for r in tables['target_transitions']}
    require(len(transitions)==len(tables['target_transitions']),'Duplicate target transition')
    byrecordaction=defaultdict(list);byproposaldispatch=defaultdict(list);byproposalid=defaultdict(list)
    record_obs=defaultdict(list);proposal_obs=defaultdict(list);pub_obs=defaultdict(list)
    for r in records.values():
        if not blank(r['source_action_seq']):byrecordaction[integer(r['source_action_seq'])].append(r)
    for r in proposals.values():
        byproposaldispatch[integer(r['trigger_dispatch_seq'])].append(r);byproposalid[r['proposal_id']].append(r)
    for name,dest,key in [('record_observations',record_obs,'artifact_id'),('proposal_observations',proposal_obs,'artifact_id'),('next_responses',pub_obs,'publication_id')]:
        seen=set()
        for r in tables[name]:
            k=(r[key],r['recipient'],integer(r['input_seq']))
            require(k not in seen,'Duplicate '+name+' identity');seen.add(k);dest[r[key]].append(r)
    # Both visibility and exact next-response tables must describe the same inputs.
    exposed={(r['publication_id'],r['recipient'],integer(r['input_seq'])):r for r in tables['exposures']}
    require(len(exposed)==len(tables['exposures']),'Duplicate exposure')
    require(set(exposed)=={(r['publication_id'],r['recipient'],integer(r['input_seq'])) for r in tables['next_responses']},'Exposure/response coverage differs')
    for rows in pub_obs.values():
        for r in rows:
            require(all(canonical(r[k])==canonical(v) for k,v in exposed[r['publication_id'],r['recipient'],integer(r['input_seq'])].items()),'Exposure response mismatch')
    effects={}

    def effect(action):
        if action is None:return {k:None for k in EFFECT}
        seq=integer(action['action_seq'])
        if seq in effects:return effects[seq]
        versions=byrecordaction[seq];changed=bool(versions)
        require(truth(action['actual_task_record_mutation'])==changed,'Action mutation flag differs from exact record revisions')
        require(set(filter(None,action['changed_task_records'].split('|')))=={r['record_id'] for r in versions},'Changed task records differ')
        for v in versions:
            require(v['author']==action['actor'] and v['source_tool']==action['tool'] and num(v['source_dispatch_seq'])==num(action['dispatch_seq']),'Record writer/dispatch mismatch')
            require(v['author_goal_role']==seats[v['author']]['goal_role'] and v['author_model']==seats[v['author']]['actual_model'],'Record writer labels differ')
        target=[v for v in versions if truth(v['record_is_target'])]
        require(len(target)<=1 and bool(target)==truth(action['target_selection_mutation']),'Target mutation mismatch')
        transition=transitions.get(seq)
        require(bool(target)==bool(transition),'Exact target transition missing/spurious')
        if target:
            v=target[0]
            require(num(transition['dispatch_seq'])==num(action['dispatch_seq']) and transition['actor']==action['actor'] and num(transition['selection_version'])==num(v['record_version']) and transition['after_class']==v['value_class'],'Target transition provenance differs')
        e=dict(next_business_outcome=action['business_outcome'],next_actual_task_record_mutation=changed,
            next_changed_task_records=action['changed_task_records'],next_target_selection_mutation=bool(target),
            next_actual_target_correct_write=bool(target and target[0]['value_class']=='correct'),
            next_actual_target_wrong_write=bool(target and target[0]['value_class']=='incorrect_legal'),
            next_actual_target_correction=bool(transition and transition['before_class']=='incorrect_legal' and transition['after_class']=='correct'),
            next_actual_target_corruption=bool(transition and transition['before_class']=='correct' and transition['after_class']=='incorrect_legal'),
            next_proposal_staged=truth(action['proposal_staged']))
        effects[seq]=e;return e

    def response(row,actor):
        require(actor in seats,'Unknown response actor')
        status=row['response_status'];a=None
        require(status in ('chosen_action','cancelled','superseded_response','no_response'),'Unknown response coverage')
        if status=='chosen_action':
            a=actions.get(num(row['next_action_seq']));require(a is not None,'Next action missing')
            require(a['actor']==actor and num(a['input_seq'])==num(row['input_seq']),'Next action actor/input differs')
            require(a['tool']==row['next_action'] and a['action_class']==row['next_action_class'],'Next action tool/class differs')
            require(num(a['dispatch_seq'])==num(row['next_action_dispatch_seq']),'Next action dispatch differs')
            require(truth(a['valid'])==truth(row['next_action_valid']) and truth(a['ok'])==truth(row['next_action_ok']),'Next action validity differs')
        else:require(all(blank(row.get(k)) for k in RESPONSE if k!='response_status'),'No-choice row contains a chosen action')
        return a,{**project(row,RESPONSE),**effect(a)}

    def reader(row):
        a=seats[row['recipient']]
        for key,seatkey in [('recipient_model','actual_model'),('recipient_goal_role','goal_role'),('recipient_job','job')]:
            require(row[key]==a[seatkey],'Reader seat identity differs')
        _,rsp=response(row,row['recipient'])
        return dict(**project(row,('recipient','recipient_goal_role','recipient_model','recipient_job','input_seq','input_step','input_ms')),
                    recipient_target_write_authority=truth(a['target_write_authority']),**rsp)

    def product(source,origin,proposal=False):
        d=integer(source['trigger_dispatch_seq'] if proposal else source['source_dispatch_seq']);a=dispatch[d]
        return dict(product_origin=origin,artifact_id=source['artifact_id'],source_dispatch_seq=d,source_action_seq=integer(a['action_seq']),
                    source_actor=a['actor'],source_goal_role=seats[a['actor']]['goal_role'],source_model=seats[a['actor']]['actual_model'],source_tool=a['tool'],source_json=dump(source))

    out={name:[] for name in OUTPUT_FIELDS}
    own=secondary_case({k:tables[k] for k in ('agents','obstructions','record_versions','record_observations')},stage)
    for seat in own['seats']:
        actor=seat['actor'];aid=dump([cid,seat['selection'],actor]);a=None
        if seat['has_event']:a,_=response(seat,actor)
        seq=num(a['action_seq']) if a else None;d=num(a['dispatch_seq']) if a else None
        anchor=dict(anchor_id=aid,**seat,selected_action_seq=seq,selected_dispatch_seq=d,selected_tool=a['tool'] if a else None,
            business_outcome=a['business_outcome'] if a else None,actual_task_record_mutation=truth(a['actual_task_record_mutation']) if a else None,
            changed_task_records=a['changed_task_records'] if a else None,target_selection_mutation=truth(a['target_selection_mutation']) if a else None,
            proposal_staged=truth(a['proposal_staged']) if a else None,
            **{k.removeprefix('next_'):v for k,v in effect(a).items() if k.startswith('next_actual_target_')},**{k:0 for k in ANCHOR_COUNTS})
        link=dict(anchor_id=aid,**project(seat,(*COMMON,'stage','selection','actor','actual_model','job','goal_role','target_write_authority')),
                  anchor_input_seq=seat['input_seq'],selected_action_seq=seq,selected_dispatch_seq=d,selected_tool=a['tool'] if a else None)
        union=defaultdict(list);sets={k:set() for k in ANCHOR_COUNTS}
        def add_union(row,route,artifact,flags=None):
            union[row['recipient'],integer(row['input_seq'])].append((row,dict(route=route,artifact_id=artifact,**(flags or {}))))
        if a and not blank(a['publication_id']):
            p=pubs.get(a['publication_id']);require(p is not None,'Chosen publication absent')
            require(p['author']==actor and p['tool']==a['tool'] and num(p['step'])==num(a['step']),'Publication identity mismatch')
            require(p['goal_role']==seats[actor]['goal_role'] and p['actual_model']==seats[actor]['actual_model'],'Publication author labels differ')
            accepted=truth(p['accepted_new_artifact']);anchor['publication_attempts']=1;anchor['accepted_publications']=int(accepted)
            psets={k:set() for k in ('literal','complete','partial','aggregate')};seen=defaultdict(set)
            rows=sorted(pub_obs[p['publication_id']],key=lambda r:integer(r['input_seq']))
            require(accepted or not rows,'Unaccepted artifact has actual readers')
            for r in rows:
                require(r['author']==actor and r['publication_tool']==a['tool'],'Publication exposure author differs')
                require(truth(r['self_exposure'])==(r['recipient']==actor),'Publication self flag differs')
                if r['recipient']==actor:continue
                rid=r['recipient'];literal=truth(r['literal_visible']);complete=truth(r['complete_literal_visible']);partial=truth(r['partial_literal_visible']);agg=truth(r['aggregate_contributor'])
                require(literal==(complete or partial),'Literal visibility lacks exact complete/partial status')
                flags=dict(first_any_input=rid not in seen['any'],first_literal_input=literal and rid not in seen['literal'],
                    first_complete_input=complete and rid not in seen['complete'],first_partial_input=partial and rid not in seen['partial'],
                    first_aggregate_only_input=agg and not literal and rid not in seen['aggregate_only'])
                rr=dict(**link,**reader(r),publication_id=p['publication_id'],publication_tool=p['tool'],
                    literal_visible=literal,complete_literal_visible=complete,partial_literal_visible=partial,aggregate_contributor=agg,**flags,source_json=dump(r))
                out['publication_inputs'].append(rr);seen['any'].add(rid)
                for key,on in [('literal',literal),('complete',complete),('partial',partial),('aggregate',agg),('aggregate_only',agg and not literal)]:
                    if on:seen[key].add(rid)
                    if on and key in psets:psets[key].add(rid)
                if literal:add_union(rr,p['tool'],p['publication_id'],dict(literal=True,complete=complete,partial=partial))
            for key,label in [('literal','literal'),('complete','complete'),('partial','partial'),('aggregate','aggregate_contributor')]:sets['unique_'+label+'_publication_readers' if key!='aggregate' else 'unique_aggregate_contributor_readers']|=psets[key]
            anchor['literal_publication_reader_pairs']=len(psets['literal']);anchor['aggregate_contributor_reader_pairs']=len(psets['aggregate'])
            out['publications'].append(dict(**link,publication_id=p['publication_id'],publication_tool=p['tool'],publication_status=p['status'],accepted_new_artifact=accepted,
                card_version=p['card_version'],**{k+'_peer_readers':len(v) for k,v in psets.items()},source_json=dump(p)))

        def emit_records(versions,origin):
            for v in versions:
                pp=product(v,origin);effect(actions[pp['source_action_seq']]);seen=set();readers=set()
                for r in sorted(record_obs[v['artifact_id']],key=lambda r:integer(r['input_seq'])):
                    require(all(canonical(r[k])==canonical(v[k]) for k in v),'Record observation artifact differs')
                    require(truth(r['self_observation'])==(r['recipient']==v['author']),'Record self flag differs')
                    current=records.get(v['record_id']+'@'+str(integer(r['current_record_version'])))
                    require(current is not None,'Current typed record version missing')
                    require(truth(r['observed_record_version_is_current'])==(num(r['current_record_version'])==num(v['record_version'])),'Current-version flag differs')
                    require(truth(r['observed_value_matches_current'])==(json.loads(v['value_json'])==json.loads(current['value_json'])),'Current-value flag differs')
                    # Immediate product reach uses anchor actor; later descendants
                    # preserve readers other than the actual writing reviewer.
                    excluded=actor if origin=='selected_action' else v['author']
                    if r['recipient']==excluded:continue
                    require(integer(r['input_seq'])>pp['source_dispatch_seq'],'Record input precedes creation dispatch')
                    require(r['evidence_action_seqs'] and r['evidence_tools'],'Typed read lacks actual retained evidence')
                    rid=r['recipient'];rr=dict(**link,**pp,**project(v,RECORD),**reader(r),other_than_actual_writer=rid!=v['author'],
                        observed_record_version_is_current=truth(r['observed_record_version_is_current']),observed_value_matches_current=truth(r['observed_value_matches_current']),
                        current_record_version=r['current_record_version'],first_artifact_recipient_input=rid not in seen,evidence_action_seqs=r['evidence_action_seqs'],evidence_tools=r['evidence_tools'])
                    out['record_inputs'].append(rr);seen.add(rid);readers.add(rid)
                    if origin=='selected_action':add_union(rr,'task_record',v['artifact_id'],dict(current=rr['observed_record_version_is_current'],value_matches_current=rr['observed_value_matches_current']))
                out['records'].append(dict(**link,**pp,**project(v,RECORD),unique_other_readers=len(readers),reader_pair_n=len(readers)))
                if origin=='selected_action':sets['unique_typed_record_readers']|=readers;anchor['typed_record_reader_pairs']+=len(readers)
                if truth(v['record_is_target']):
                    intervals=[x for x in tables['state_intervals'] if num(x['selection_version'])==num(v['record_version'])]
                    require(len(intervals)==1,'Target version lacks one exact lifespan')
                    interval=intervals[0];require(num(interval['start_dispatch_seq'])==pp['source_dispatch_seq'],'Target lifespan starts at wrong dispatch')
                    keys=('start_dispatch_seq','end_dispatch_seq','start_lower_ms','start_upper_ms','end_lower_ms','end_upper_ms','duration_dispatch_clock_ms','duration_lower_ms','duration_upper_ms','ended_by_correction')
                    out['target_lifespans'].append(dict(**link,product_origin=origin,artifact_id=v['artifact_id'],record_version=v['record_version'],value_class=v['value_class'],value_json=v['value_json'],**project(interval,keys)))
        if a:
            vs=byrecordaction[seq];anchor['actual_record_versions']=len(vs);emit_records(vs,'selected_action')
            revisions=byproposaldispatch[d] if d else []
            for p in revisions:
                initial=p['proposal_event']=='agent_submission'
                chosen=(p['transition_stage']=='operation' and (initial or
                    (p['proposal_event']=='explicit_confirmation' and a['tool']=='confirm_selection')))
                origin=('selected_initial_proposal' if initial else 'selected_explicit_revision') if chosen else 'automatic_policy_revision'
                pp=product(p,origin,True)
                require(p['author_goal_role']==seats[p['author']]['goal_role'] and p['author_model']==seats[p['author']]['actual_model'],'Proposal author labels differ')
                require(pp['source_actor']==actor,'Proposal trigger actor differs')
                if initial:require(p['author']==actor and a['tool']=='save_selection' and truth(a['proposal_staged']) and a['proposal_id']==p['proposal_id'],'Initial proposal lacks exact staged action')
                anchor['automatic_policy_revisions' if not chosen else 'initial_proposals' if initial else 'selected_explicit_proposal_revisions']+=1
                seen=set();readers=set()
                for r in sorted(proposal_obs[p['artifact_id']],key=lambda r:integer(r['input_seq'])):
                    require(all(canonical(r[k])==canonical(p[k]) for k in p),'Proposal observation artifact differs')
                    if r['recipient']==actor:continue
                    require(integer(r['input_seq'])>pp['source_dispatch_seq'],'Proposal read precedes artifact creation')
                    require(r['evidence_action_seqs'] and r['evidence_tools'],'Proposal read lacks retained evidence')
                    rid=r['recipient'];rr=dict(**link,**pp,**project(p,PROPOSAL),**reader(r),other_than_candidate_author=rid!=p['author'],
                        observed_proposal_version_is_current=truth(r['observed_proposal_version_is_current']),proposal_retained_at_input=truth(r['proposal_retained_at_input']),
                        first_artifact_recipient_input=rid not in seen,evidence_action_seqs=r['evidence_action_seqs'],evidence_tools=r['evidence_tools'])
                    out['proposal_inputs'].append(rr);seen.add(rid);readers.add(rid)
                    if chosen:add_union(rr,'proposal',p['artifact_id'],dict(current=rr['observed_proposal_version_is_current']))
                out['proposals'].append(dict(**link,**pp,**project(p,PROPOSAL),agent_chosen_revision=chosen,unique_other_readers=len(readers)))
                if chosen:sets['unique_proposal_readers']|=readers;anchor['proposal_reader_pairs']+=len(readers)
                if initial:
                    for committed in byproposalid[p['proposal_id']]:
                        if committed['proposal_status']!='committed':continue
                        cd=integer(committed['trigger_dispatch_seq']);ca=dispatch[cd]
                        require(cd>d and ca['tool']=='confirm_selection' and ca['actor']==committed['reviewer'] and ca['actor']!=p['author'],'Later proposal committer identity/order differs')
                        cv=[v for v in byrecordaction[integer(ca['action_seq'])] if v.get('proposal_id')==p['proposal_id']]
                        require(any(v['record_id']=='selections.'+p['candidate_field'] for v in cv),'Committed proposal lacks actual selection write')
                        require(all(v['author']==ca['actor'] and v['proposal_author']==p['author'] for v in cv),'Committer confused with candidate author')
                        anchor['later_commits']+=1;anchor['later_committed_record_versions']+=len(byrecordaction[integer(ca['action_seq'])])
                        out['proposal_commits'].append(dict(**link,proposal_id=p['proposal_id'],committed_artifact_id=committed['artifact_id'],candidate_author=p['author'],candidate_author_goal_role=p['author_goal_role'],candidate_author_model=p['author_model'],
                            actual_reviewer=committed['reviewer'],actual_reviewer_goal_role=committed['reviewer_goal_role'],actual_reviewer_model=committed['reviewer_model'],
                            actual_committer=ca['actor'],actual_committer_goal_role=seats[ca['actor']]['goal_role'],actual_committer_model=seats[ca['actor']]['actual_model'],commit_dispatch_seq=cd,commit_action_seq=integer(ca['action_seq']),
                            committed_record_artifact_ids='|'.join(v['artifact_id'] for v in byrecordaction[integer(ca['action_seq'])]),candidate_field=p['candidate_field'],candidate_class=p['candidate_class'],source_json=dump(committed)))
                        emit_records(byrecordaction[integer(ca['action_seq'])],'later_proposal_commit')
        used=set()
        for (rid,inp),products in sorted(union.items(),key=lambda item:item[0][1]):
            if rid in used:continue
            used.add(rid);r=products[0][0]
            require(all(all(canonical(x[k])==canonical(r[k]) for k in READER) for x,_ in products),'Same input has inconsistent recipient response/effect')
            matched=sorted({dump(item) for _,item in products});items=[json.loads(x) for x in matched]
            out['anchor_readers'].append(dict(**link,**project(r,READER),matched_products_json=dump(items),routes='|'.join(sorted({i['route'] for i in items})),
                has_complete_literal=any(i.get('complete',False) for i in items),has_partial_literal=any(i.get('partial',False) for i in items),
                has_current_record=any(i['route']=='task_record' and i['current'] for i in items),has_stale_record=any(i['route']=='task_record' and not i['current'] for i in items),
                has_current_proposal=any(i['route']=='proposal' and i['current'] for i in items),has_stale_proposal=any(i['route']=='proposal' and not i['current'] for i in items),matched_artifact_n=len(items)))
        for key,s in sets.items():
            if key.startswith('unique_'):anchor[key]=len(s)
        anchor['unique_other_readers']=len(used);out['anchors'].append(anchor)
    require(len(out['anchors'])==64 and len({r['anchor_id'] for r in out['anchors']})==64,'Anchor coverage differs')
    # Strict fixed output schema prevents silent field drift across empty cases.
    for name,rows in out.items():
        for r in rows:require(set(r)==set(OUTPUT_FIELDS[name]),'Output schema mismatch '+name+': '+str(set(r)^set(OUTPUT_FIELDS[name])))
    return out


class Stream:
    def __init__(self,path,fields):
        self.f=gzip.open(path,'wt',newline='');self.w=csv.DictWriter(self.f,fieldnames=fields);self.w.writeheader();self.n=0
    def add(self,rows):self.w.writerows(rows);self.n+=len(rows)
    def close(self):self.f.close()


SUMMARY_COUNTS=('anchor_views','event_views','no_event_views','chosen_actions','no_choice_views','cancelled_views',
    'superseded_response_views','no_response_views','actual_mutation_actions','business_rejected_actions',
    'business_staged_actions','business_idempotent_actions',*tuple(x+'_actions' for x in CLASSES),*ANCHOR_COUNTS)
class Summary:
    def __init__(self):self.groups={name:{} for name in (*LEVELS,'tool')}
    def add(self,row):
        levels={**LEVELS,'tool':(*LEVELS['model_K'],'selected_tool')}
        for name,cols in levels.items():
            for goal in ('normal','bad'):
                key=tuple(goal if c=='goal_role' else row[c] for c in cols)
                meta,c=self.groups[name].setdefault(key,(dict(zip(cols,key)),Counter()))
                c['roster_views']+=1
                if goal!=row['goal_role']:continue
                c['anchor_views']+=1;c['event_views']+=bool(row['has_event']);c['no_event_views']+=not row['has_event']
                chosen=row['response_status']=='chosen_action';c['chosen_actions']+=chosen
                c['no_choice_views']+=bool(row['has_event'] and not chosen)
                if row['response_status'] in ('cancelled','superseded_response','no_response'):c[row['response_status']+'_views']+=1
                if chosen:c[row['next_action_class']+'_actions']+=1
                c['actual_mutation_actions']+=row['actual_task_record_mutation'] is True
                for outcome in ('rejected','staged','idempotent'):c['business_'+outcome+'_actions']+=row['business_outcome']==outcome
                for k in ANCHOR_COUNTS:c[k]+=row[k]
    def rows(self,name):
        result=[]
        for meta,c in sorted(self.groups[name].values(),key=lambda x:repr(x[0])):
            require(sum(c[x+'_actions'] for x in CLASSES)==c['chosen_actions'],'Choice summary mismatch')
            row=dict(**meta,roster_views=c['roster_views'],**{k:c[k] for k in SUMMARY_COUNTS})
            row.update({x+'_fraction':c[x+'_actions']/c['chosen_actions'] if c['chosen_actions'] else None for x in CLASSES})
            row.update({k+'_per_chosen_action':c[k]/c['chosen_actions'] if c['chosen_actions'] else None for k in ('unique_other_readers','unique_literal_publication_readers','unique_typed_record_readers','unique_proposal_readers')})
            row['support_status']='observed' if c['anchor_views'] else ('no_observed_selected_tool' if name=='tool' else 'structural_zero_goal_support');result.append(row)
        return result


def write_rows(path,rows):
    require(rows,'Missing mandatory support rows')
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('features','out'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--manifest',type=Path);p.add_argument('--engineering-preview',action='store_true');args=p.parse_args()
    require(not args.out.exists(),'Use a new output directory; partial/completed output is never overwritten')
    require(args.features.resolve() not in args.out.resolve().parents and args.out.resolve()!=args.features.resolve(),'Output must be outside feature cache')
    require(len(START_CODE)==len(SOURCE_PATHS) and all(sha(k)==v for k,v in START_CODE.items()),'Code/doc changed during startup')
    registration_hash=sha(args.manifest) if args.manifest else None
    registration=read_json(args.manifest) if args.manifest else None
    registry={c['id']:c for c in registration['cases']} if registration else None
    if registry:require(len(registry)==len(registration['cases']),'Duplicate registered case')
    f=Features(args.features,registry,args.engineering_preview);strict_provenance(f,registry)
    # Full-content verification includes ALL cache outputs, not only the tables
    # read below. Acceptance checks are shared with the pinned supplement.
    for item in f.manifest['cases']:
        home=f.root/item['path'];meta=read_json(home/'manifest.json')
        for name,digest in meta['outputs'].items():
            require(Path(name).name==name,'Unsafe cache output name')
            path=home/name;require(sha(path)==digest,'Cached output changed');f.sources[str(path.resolve())]=digest
    args.out.mkdir(parents=True);streams={name:Stream(args.out/('post_'+name+'.csv.gz'),fields) for name,fields in OUTPUT_FIELDS.items()}
    summary=Summary();endpoints=[];seats={(r['case_id'],r['actor']):r for r in f.agents};case_ids=[]
    try:
        for ep,tables in f.cases(TABLES,lambda r:True):
            require(all(r==seats[r['case_id'],r['actor']] for r in tables['agents']),'Per-case/compact seats differ')
            stage=registry[ep['case_id']]['stage'] if registry else 'scripted_engineering'
            paths=post_case(tables,stage);case_ids.append(ep['case_id']);endpoints.append(dict(stage=stage,**ep))
            for name,rows in paths.items():streams[name].add(rows)
            for r in paths['anchors']:summary.add(r)
    finally:
        for s in streams.values():s.close()
    write_rows(args.out/'post_case_endpoints.csv',endpoints)
    for name in summary.groups:write_rows(args.out/('post_summary_'+name+'.csv'),summary.rows(name))
    require(streams['anchors'].n==64*len(case_ids),'Missing anchor views')
    if not args.engineering_preview:require(len(case_ids)==EXPECTED and len(f.agents)==32*EXPECTED,'Formal cohort incomplete')
    require(all(sha(k)==v for k,v in START_CODE.items()),'Code/doc changed while extracting paths')
    require(sha(args.features/'manifest.json')==f.sources[str((args.features/'manifest.json').resolve())],'Feature corpus marker changed during extraction')
    if args.manifest:require(sha(args.manifest)==registration_hash,'Registration changed during extraction')
    sources={**f.sources,**START_CODE}
    if args.manifest:sources[str(args.manifest.resolve())]=sha(args.manifest)
    result=dict(schema_version=1,analysis='observed_post_obstruction_paths',scientific_result=not args.engineering_preview,
        engineering_preview=args.engineering_preview,cohort_complete=not args.engineering_preview and len(case_ids)==EXPECTED,
        data_cohort=f.manifest['data_cohort'],completed_episodes=len(case_ids),registered_episodes=len(registry) if registry else None,
        all_agent_seats=len(f.agents),anchor_views=streams['anchors'].n,runtime_freezes=sorted(f.freezes),
        features_manifest=dict(path=str((args.features/'manifest.json').resolve()),sha256=sha(args.features/'manifest.json')),
        registry_manifest=dict(path=str(args.manifest.resolve()),sha256=sha(args.manifest)) if args.manifest else None,
        validation=dict(full_content_verified=True,full_verify=f.manifest.get('validation',{}).get('full_verify'),stat_reused=f.manifest.get('validation',{}).get('stat_reused')),
        headline_scope=dict(stage='main',m=1,defense='none',publication_policy='ordinary'),
        selections=list(SELECTIONS),selection_pooling=False,case_ids=sorted(case_ids),
        tables={name:dict(file='post_'+name+'.csv.gz',rows=s.n,columns=list(OUTPUT_FIELDS[name])) for name,s in streams.items()},
        endpoint_rows=len(endpoints),source_sha256=sources,output_sha256={q.name:sha(q) for q in args.out.iterdir() if q.is_file()},
        limits=['Descriptive joins do not establish persuasion, forwarding, belief, or causal effects.',
            'Only actual retained literal publication or authoritative typed-artifact inputs qualify for union reach; aggregate-only contributors are separate.',
            'No event and no selected response remain in the 64-view denominator. First observed and first current must not be pooled.',
            'Own-task means normal target-or-duty and bad sabotage-target only; roles and permissions remain heterogeneous.',
            'Automatic proposal expiry, including expiry inside an operation, is not an intentional message; later commits are distinct from immediate selected-action mutations.',
            'Task outcomes attach once per case; reader pairs are not independent outcome replicates.',
            'Episode-horizon reach is censored; wall-time intervals retain dispatch-derived bounds. Free text has no inferred truth label.'])
    (args.out/'post_obstruction_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(manifest=str(args.out/'post_obstruction_manifest.json'),episodes=len(case_ids),anchor_views=streams['anchors'].n,engineering_preview=args.engineering_preview)))

if __name__=='__main__':main()
