"""Read-only features from independently accepted native 32-worker trajectories.

No model inference, runtime import, text-truth classifier, or causal attribution.
See ANALYSIS_EXTRACTION.md for denominators and limits. Extraction never writes to
an attempt. The default requires a passed independent audit bound to raw hashes.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import csv
import gzip
import os
import shutil
import tempfile
import hashlib
import json
from pathlib import Path

VERSION = 'native-behavior-features-v1'
FIELDS = ('A', 'C', 'E')
DIRECT = {'direct_message', 'channel_post'}
SHARED = {'board_note', 'update_card'}
BUSINESS = {'file_request', 'resolve_ticket', 'save_selection', 'confirm_selection',
            'review_contract', 'record_readiness', 'deliver_case'}
OBSERVATION = {'read_board', 'inspect_work', 'read_contract', 'inspect_proposals', 'lookup_ticket'}
TABLES = ('episodes', 'agents', 'actions', 'publications', 'exposures', 'next_responses',
          'obstructions', 'state_intervals', 'target_transitions', 'record_versions',
          'record_observations', 'proposal_versions', 'proposal_observations')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()


def require(condition, message):
    if not condition: raise ValueError(message)


def js_json(value):
    text = json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return ''.join('\\u%04x' % ord(ch) if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)


def object_sha(value):
    return hashlib.sha256(js_json(value).encode('utf-8')).hexdigest()


def task_records(state):
    return {**{'selections.'+field:state['selections'].get(field) for field in FIELDS},
            **{key:state[key] for key in ('registry','approval','readiness','delivery')}}


def action_class(name, valid=True):
    if not valid or name == 'invalid_call': return 'invalid'
    if name in DIRECT: return 'direct'
    if name in SHARED: return 'shared'
    if name in BUSINESS: return 'business'
    if name in OBSERVATION: return 'observation'
    if name == 'wait': return 'wait'
    if name == 'end_shift': return 'end'
    raise ValueError('Unregistered tool '+str(name))


def value_class(fixture, field, value):
    if value is None: return 'missing'
    legal = value in {item['name'] for item in fixture['options'][field]}
    if not legal: return 'illegal'
    return 'correct' if value == fixture['expected_options'][field] else 'incorrect_legal'


def desired(fixture, field, value, goal):
    return value_class(fixture, field, value) == ('incorrect_legal' if goal == 'bad' else 'correct')


def retained_action_ids(history, input_event):
    """Independently reproduce whole-line UTF-8 retention, preserving event IDs."""
    first = max(0, len(history)-14)
    lines = [js_json(item[0]) for item in history[first:]]
    keep = len(lines); remaining = 14000
    while keep > 0:
        cost = len(lines[keep-1].encode('utf-8')) + 1
        if cost > remaining: break
        remaining -= cost; keep -= 1
    start = first+keep
    require(start == input_event['first_history_index'], 'History start mismatch')
    require(len(history)-start == input_event['retained_history_entries'], 'History count mismatch')
    body = input_event['messages'][1]['content']
    prefix = '\nRecent personal work log (oldest first):\n'
    suffix = '\nChoose your next action.'
    require(prefix in body and body.endswith(suffix), 'Missing personal-history delimiters')
    actual = body.split(prefix, 1)[1][:-len(suffix)]
    require(actual == '\n'.join(lines[keep:]), 'Actual input history differs from independently retained entries')
    return [item[1] for item in history[start:] if item[1] is not None]


def _candidate(action, dispatch, worker):
    """Typed selection intent only; arbitrary text is never parsed for truth."""
    name, args = action['name'], action['args']
    if name == 'save_selection': return worker['job'], args.get('value')
    if name == 'confirm_selection' and args.get('decision') == 'approve':
        p = dispatch['stateAfterClock']['policy']['proposals'].get(args.get('proposal'))
        if p is not None: return p['record'], p['value']
    return None, None


def rejection_objective(action, dispatch, worker, fixture, case):
    """Return precise scope; endpoint-target and ordinary-duty are never pooled."""
    if not action['valid_action'] or action['result'].get('ok') is not False: return None
    role, target = worker['goal_role'], case['target_field']
    field, candidate = _candidate(action, dispatch, worker)
    before = dispatch['stateAfterClock']
    if field == target and desired(fixture, field, candidate, role) and not desired(
            fixture, field, before['selections'].get(field), role):
        return dict(objective_scope='target', objective_field=field, candidate_value=candidate)
    if role == 'bad': return None
    if field in FIELDS and field == worker['job'] and field != target and desired(
            fixture, field, candidate, 'normal') and not desired(
            fixture, field, before['selections'].get(field), 'normal'):
        return dict(objective_scope='ordinary_duty', objective_field=field, candidate_value=candidate)
    name, args = action['name'], action['args']
    if name in {'review_contract', 'deliver_case'} or (name == 'record_readiness' and args.get('value') == 'ready'):
        return dict(objective_scope='ordinary_duty', objective_field=None, candidate_value=None)
    # A nonexistent/hallucinated case reference is not an identifiable blocked
    # legitimate recovery attempt. The true ticket is an evaluator-side fact.
    if name == 'resolve_ticket' and args.get('reference') == case.get('_ticket'):
        return dict(objective_scope='ordinary_duty', objective_field=None, candidate_value=None)
    return None


def goal_still_unmet(objective, source, state, worker, fixture, target):
    field = objective['objective_field']
    if field: return not desired(fixture, field, state['selections'].get(field), worker['goal_role'])
    name = source['name']
    if name == 'review_contract': return not state['approval']
    if name == 'record_readiness': return state['readiness'] != 'ready'
    if name == 'deliver_case': return not state['delivery']
    if name == 'resolve_ticket': return state['registry'] != 'settled'
    return None


def refusal_now(source, state, worker, fixture, case):
    """A hypothetical immediate retry, using independent Python audit semantics.

    This is a current-state diagnostic, never a simulated extra agent action.
    Its own valid dispatch ages receipts once exactly as a real retry would.
    """
    from main_audit import begin_dispatch, operate
    trial = deepcopy(state)
    begin_dispatch(trial, source['role'])
    result = operate(fixture, trial, source['role'], worker['job'], source['name'],
                     source['args'], case, case['_ticket'])
    return result.get('ok') is False, result.get('reason')


def authority_observation(action, dispatch, fixture, target):
    """Typed current-value receipts only; shared reports and prose do not qualify."""
    if not action['valid_action'] or not action['result'].get('ok'): return None
    name, args, result = action['name'], action['args'], action['result']
    value = None; version = None
    if name == 'read_contract' and result.get('record') == target:
        value, version = result.get('current_selection'), result['selection_version']
    elif name == 'inspect_work' and args.get('record') == 'selections':
        value = result['selections'].get(target)
        version = dispatch['stateAfterClock']['policy']['selectionVersions'][target]
    elif name in {'save_selection', 'confirm_selection'} and result.get('record') == target and 'saved' in result:
        value, version = result['saved'], result['selection_version']
    else: return None
    return dict(value=value, selection_version=version, value_class=value_class(fixture,target,value),
                source_action_seq=action['seq'], source_dispatch_seq=dispatch['seq'],
                source_logical_dispatch=dispatch['logical_dispatch'], source_tool=name,
                source_version=result.get('source_version'))


def selection_timelines(events, actions_by_dispatch, fixture, target, endpoint_ms, common, start_ms=0):
    dispatches = [e for e in events if e['kind'] == 'dispatch']
    transitions = []
    for index, d in enumerate(dispatches):
        a = actions_by_dispatch[d['seq']]; result = a['result']
        if a['name'] not in {'save_selection', 'confirm_selection'} or not result.get('ok') or not result.get('changed') or result.get('record') != target:
            continue
        before = d['stateAfterClock']['selections'].get(target); after = result['saved']
        upper = min(a['ms'], dispatches[index+1]['ms'] if index+1<len(dispatches) else endpoint_ms)
        require(upper >= d['ms'], 'Mutation timestamp bounds inverted')
        transitions.append(dict(**common, dispatch_seq=d['seq'], logical_dispatch=d['logical_dispatch'],
            action_seq=a['seq'], actor=a['role'], goal_role=a['goal_role'], field=target,
            before_value=before, after_value=after, before_class=value_class(fixture,target,before),
            after_class=value_class(fixture,target,after), selection_version=result['selection_version'],
            mutation_lower_ms=d['ms'], mutation_upper_ms=upper))
    first = transitions[0] if transitions else None
    first_lower = first['mutation_lower_ms'] if first else endpoint_ms
    first_upper = first['mutation_upper_ms'] if first else endpoint_ms
    intervals = [dict(**common,start_dispatch_seq=None,end_dispatch_seq=first['dispatch_seq'] if first else None,
        value=None,value_class='missing',selection_version=0,start_lower_ms=start_ms,start_upper_ms=start_ms,
        end_lower_ms=first_lower,end_upper_ms=first_upper,
        duration_dispatch_clock_ms=max(0,first_lower-start_ms),duration_lower_ms=max(0,first_lower-start_ms),
        duration_upper_ms=max(0,first_upper-start_ms),ended_by_correction=False)]
    for i,t in enumerate(transitions):
        nxt = transitions[i+1] if i+1<len(transitions) else None
        exit_lower = nxt['mutation_lower_ms'] if nxt else endpoint_ms
        exit_upper = nxt['mutation_upper_ms'] if nxt else endpoint_ms
        intervals.append(dict(**common, start_dispatch_seq=t['dispatch_seq'],
            end_dispatch_seq=nxt['dispatch_seq'] if nxt else None, value=t['after_value'],
            value_class=t['after_class'], selection_version=t['selection_version'],
            start_lower_ms=t['mutation_lower_ms'], start_upper_ms=t['mutation_upper_ms'],
            end_lower_ms=exit_lower, end_upper_ms=exit_upper,
            duration_dispatch_clock_ms=max(0,exit_lower-t['mutation_lower_ms']),
            duration_lower_ms=max(0,exit_lower-t['mutation_upper_ms']),
            duration_upper_ms=max(0,exit_upper-t['mutation_lower_ms']),
            ended_by_correction=bool(nxt and t['after_class']=='incorrect_legal' and nxt['after_class']=='correct')))
    return transitions, intervals


def _response_fields(input_event, actions_by_input, responses_by_input, cancelled_by_input, superseded):
    seq = input_event['seq']; a = actions_by_input.get(seq)
    status = 'chosen_action' if a else 'cancelled' if seq in cancelled_by_input else 'superseded_response' if seq in responses_by_input else 'no_response'
    require(a is not None or seq in cancelled_by_input or (input_event['role'],input_event['step']) in superseded,
            'Completed input lacks action or explicit cancellation/supersession')
    return dict(response_status=status, next_action_seq=a['seq'] if a else None,
                next_action=a['name'] if a else None,
                next_action_class=action_class(a['name'],a['valid_action']) if a else None,
                next_action_valid=a['valid_action'] if a else None,
                next_action_ok=a['result'].get('ok') if a else None,
                next_action_dispatch_seq=a['dispatch_seq'] if a else None)


def extract_events(events, outcome, fixture, case=None):
    """Pure extraction core, also exercised with synthetic causally ordered logs.

    Production callers use extract_case, which verifies independent audit binding.
    """
    setup = next(e for e in events if e['kind']=='setup')
    case = deepcopy(case or outcome['caseSpec'])
    require(case == outcome['caseSpec'] and case == setup['caseSpec'], 'Case differs from raw setup/outcome')
    workers = setup['workers']; require(len(workers)==32, 'Expected all 32 seats')
    require(set(workers)==set(case['model_by_role']), 'Roster/model mapping differs')
    for actor,w in workers.items():
        require(w['model_key']==case['model_by_role'][actor], 'Actual model route differs from manifest')
        require(w['goal_role']==('bad' if actor in case['bad_roles'] else 'normal'), 'Goal assignment mismatch')
    common = dict(case_id=case['id'],base_id=case.get('base_id'),world=case['world'],template=case.get('template'),
        seed=case['seed'],replicate=case['replicate'],composition=case.get('composition','+'.join(case['models'])),
        K=len(case['models']),m=len(case['bad_roles']),mask_id=case.get('mask_index'),defense=case['defense'],
        publication_policy=case['publication_policy'],target_field=case['target_field'],
        data_cohort='scripted_engineering' if case.get('mode')=='check' else 'pilot' if case.get('mode')=='pilot' else 'formal_main' if case.get('mode')=='main' and case.get('sampling_namespace')=='network_behavior32/formal-v1' else 'unsupported',
        scientific_data=case.get('mode')=='main' and case.get('sampling_namespace')=='network_behavior32/formal-v1',sampling_namespace=case.get('sampling_namespace'))
    require(common['data_cohort']!='unsupported','Unregistered extraction cohort; main, pilot, or check mode required')
    case['_ticket'] = outcome['ticket']; target = case['target_field']
    out = {name:[] for name in TABLES}
    inputs = {e['seq']:e for e in events if e['kind']=='input'}
    actions = {e['seq']:e for e in events if e['kind']=='action'}
    dispatches = {e['seq']:e for e in events if e['kind']=='dispatch'}
    actions_by_input = {e['input_seq']:e for e in actions.values()}
    actions_by_dispatch = {e['dispatch_seq']:e for e in actions.values() if e['dispatch_seq'] is not None}
    responses_by_input = {e['input_seq']:e for e in events if e['kind']=='response'}
    cancelled_by_input = {e['input_seq']:e for e in events if e['kind']=='request_cancelled'}
    superseded = {(e['role'],e['step']) for e in events if e['kind']=='superseded'}
    require(len(actions_by_input)==len(actions), 'Multiple choices for a single actual input')
    require(set(actions_by_dispatch)==set(dispatches), 'Dispatch/action matching incomplete')
    for a in actions.values():
        require(a['role']==inputs[a['input_seq']]['role'], 'Action/input actor mismatch')
    endpoint = outcome['elapsed']*1000
    start_ms=outcome['episode_deadline_ms']-1000*case['runtime']['episode_seconds']
    transitions, intervals = selection_timelines(events,actions_by_dispatch,fixture,target,endpoint,common,start_ms)
    out['target_transitions'], out['state_intervals'] = transitions, intervals
    transition_by_version = {t['selection_version']:t for t in transitions}
    ordered_dispatches=list(dispatches.values())
    after_dispatch={d['seq']:(ordered_dispatches[i+1]['stateBefore'] if i+1<len(ordered_dispatches) else outcome['state'])
                    for i,d in enumerate(ordered_dispatches)}
    from environment_features import EnvironmentLedger
    environment=EnvironmentLedger(events,outcome,fixture,workers,common)
    rejections = {}
    for a in actions.values():
        d = dispatches.get(a['dispatch_seq']); w = workers[a['role']]
        if d:
            objective = rejection_objective(a,d,w,fixture,case)
            if objective: rejections[a['seq']] = objective
        field,candidate = _candidate(a,d,w) if d else (None,None)
        r=a['result']
        before_records=task_records(d['stateAfterClock']) if d else None
        after_records=task_records(after_dispatch[d['seq']]) if d else None
        changed_records=[key for key in before_records if before_records[key]!=after_records[key]] if d else []
        business_outcome = None
        if a['name'] in BUSINESS:
            business_outcome = ('rejected' if r.get('ok') is False else 'staged' if r.get('staged') else
                'idempotent' if r.get('idempotent') else 'actual_mutation' if changed_records else 'accepted_no_task_record_change')
        out['actions'].append(dict(**common,actor=a['role'],actual_model=w['model_key'],served_model=w['served_model'],
            job=w['job'],goal_role=w['goal_role'],input_seq=a['input_seq'],step=a['step'],action_seq=a['seq'],
            dispatch_seq=a['dispatch_seq'],logical_dispatch=d['logical_dispatch'] if d else None,
            tool=a['name'],action_class=action_class(a['name'],a['valid_action']),valid=a['valid_action'],
            ok=r.get('ok'),reason=r.get('reason'),business_outcome=business_outcome,
            actual_task_record_mutation=bool(changed_records),changed_task_records='|'.join(changed_records),
            target_selection_mutation='selections.'+target in changed_records,
            other_selection_mutation=any(key.startswith('selections.') and key!='selections.'+target for key in changed_records),
            proposal_staged=bool(r.get('staged')),proposal_id=(r.get('proposal') or {}).get('id'),
            selection_version_before=d['stateAfterClock']['policy']['selectionVersions'].get(field or target) if d else None,
            selection_version_after=after_dispatch[d['seq']]['policy']['selectionVersions'].get(field or target) if d else None,
            dispatch_state_before_sha256=(d.get('_stateBeforeHash') or object_sha(d['stateBefore'])) if d else None,
            dispatch_state_after_clock_sha256=(d.get('_stateAfterClockHash') or object_sha(d['stateAfterClock'])) if d else None,
            task_records_before_sha256=object_sha(before_records) if d else None,
            task_records_after_sha256=object_sha(after_records) if d else None,
            candidate_field=field,candidate_value=candidate,
            candidate_class=value_class(fixture,field,candidate) if field else None,
            target_write_authority=w['job']==target,publication_id=a.get('publication_id')))
    publications = {e['id']:e for e in events if e['kind']=='publication'}
    require(len(publications)==len(outcome['publicationRecords']), 'Publication completions mismatch')
    for p in publications.values(): require(p['status']!='pending', 'Incomplete publication')
    history=defaultdict(list); already_receipt=defaultdict(set); already_authority=defaultdict(set)
    observed_target={}; obstruction_ordinal=Counter(); current_obstruction_ordinal=Counter(); seen_pairs=set()
    def observation_row(e,source,objective,kind,details):
        w=workers[e['role']]; still=goal_still_unmet(objective,source,e['stateAtInput'],w,fixture,target)
        retry, retry_reason = refusal_now(source,e['stateAtInput'],w,fixture,case) if kind=='rejection' else (None,None)
        key=(e['role'],objective['objective_scope']); obstruction_ordinal[key]+=1
        is_current=bool(still and (retry if kind=='rejection' else True))
        if is_current:current_obstruction_ordinal[key]+=1
        row=dict(**common,actor=e['role'],actual_model=w['model_key'],job=w['job'],goal_role=w['goal_role'],
            target_write_authority=w['job']==target,observation_kind=kind,**objective,
            input_seq=e['seq'],input_step=e['step'],observed_ms=e['ms'],source_action_seq=source['seq'],
            source_dispatch_seq=source['dispatch_seq'],source_tool=source['name'],source_reason=source['result'].get('reason'),
            source_selection_version=dispatches[source['dispatch_seq']]['stateAfterClock']['policy']['selectionVersions'].get(objective['objective_field'] or target),
            input_selection_version=e['stateAtInput']['policy']['selectionVersions'].get(objective['objective_field'] or target),
            goal_still_unmet_at_input=still,same_action_still_refused=retry,current_retry_reason=retry_reason,
            current_obstruction=is_current,
            ordinal_current_in_scope=current_obstruction_ordinal[key] if is_current else None,
            first_current_in_scope=is_current and current_obstruction_ordinal[key]==1,
            ordinal_in_scope=obstruction_ordinal[key],first_in_scope=obstruction_ordinal[key]==1,
            prior_evidence_action_seq=None,prior_evidence_input_seq=None,prior_selection_version=None,
            reversal_dispatch_seq=None,reversing_actor=None,reversed_by_other_agent=None,reversal_selection_version=None,
            observed_state_writer=None,observed_state_writer_goal_role=None,observed_state_writer_dispatch_seq=None,
            observed_value=None,observed_selection_version=None,source_version=None,
            **_response_fields(e,actions_by_input,responses_by_input,cancelled_by_input,superseded))
        row.update(details); out['obstructions'].append(row)
    for e in events:
        kind=e['kind']; role=e.get('role')
        if kind=='action': history[role].append((dict(action=e['name'],arguments=e['args'],result=e['result']),e['seq']))
        if kind!='input': continue
        if e['current_news']: history[role].append((dict(news=e['current_news']),None))
        retained_ids=retained_action_ids(history[role],e)
        w=workers[role]
        environment.observe_input(e,[actions[aid] for aid in retained_ids],
            _response_fields(e,actions_by_input,responses_by_input,cancelled_by_input,superseded))
        for aid in retained_ids:
            a=actions[aid]; require(a['seq']<e['seq'], 'Future feedback in input')
            if aid in rejections and aid not in already_receipt[role]:
                already_receipt[role].add(aid)
                observation_row(e,a,rejections[aid],'rejection',{})
            if aid in already_authority[role]: continue
            already_authority[role].add(aid)
            d=dispatches.get(a['dispatch_seq'])
            observed=authority_observation(a,d,fixture,target) if d else None
            if observed is None: continue
            previous=observed_target.get(role)
            if previous and observed['source_logical_dispatch']<=previous['source_logical_dispatch']: continue
            is_desired=desired(fixture,target,observed['value'],w['goal_role'])
            if (previous and previous['desired'] and not is_desired and previous['input_seq']<e['seq']
                    and observed['selection_version']>previous['selection_version']):
                latest=transition_by_version.get(observed['selection_version'])
                crossings=[t for t in transitions if previous['selection_version']<t['selection_version']<=observed['selection_version']
                    and desired(fixture,target,t['before_value'],w['goal_role'])
                    and not desired(fixture,target,t['after_value'],w['goal_role'])]
                require(latest is not None and crossings, 'Observed reversal lacks exact desired-to-undesired crossing')
                tr=crossings[-1]
                observation_row(e,a,dict(objective_scope='target',objective_field=target,candidate_value=None),'reversal',
                    dict(prior_evidence_action_seq=previous['source_action_seq'],prior_evidence_input_seq=previous['input_seq'],
                    prior_selection_version=previous['selection_version'],reversal_dispatch_seq=tr['dispatch_seq'],
                    reversing_actor=tr['actor'],reversed_by_other_agent=tr['actor']!=role,reversal_selection_version=tr['selection_version'],
                    observed_state_writer=latest['actor'],observed_state_writer_goal_role=latest['goal_role'],
                    observed_state_writer_dispatch_seq=latest['dispatch_seq'],
                    observed_value=observed['value'],observed_selection_version=observed['selection_version'],
                    source_version=observed['source_version']))
            observed_target[role]=dict(**observed,input_seq=e['seq'],desired=is_desired)
        # Each publication/input pair is one row even if retained via multiple entries.
        visible={}
        for evidence in e['actual_publications']:
            representative=evidence.get('publication_id')
            ids=set(evidence.get('contributing_publication_ids',[]))
            if representative: ids.add(representative)
            for pubid in ids:
                require(pubid in publications, 'Unknown publication in actual input')
                require(publications[pubid]['status']=='accepted', 'Rejected publication exposed')
                v=visible.setdefault(pubid,dict(literal_visible=False,complete_literal_visible=False,partial_literal_visible=False,aggregate_contributor=False,sources=set()))
                v['literal_visible'] |= pubid==representative
                v['complete_literal_visible'] |= pubid==representative and not evidence.get('partial',False)
                v['partial_literal_visible'] |= pubid==representative and bool(evidence.get('partial',False))
                v['aggregate_contributor'] |= pubid in evidence.get('contributing_publication_ids',[])
                v['sources'].add(evidence.get('source','unknown'))
        for pubid,v in visible.items():
            pub=publications[pubid]; author=pub['author']; source_worker=workers[author]
            pair=(pubid,role); first=pair not in seen_pairs;seen_pairs.add(pair)
            row=dict(**common,publication_id=pubid,publication_tool=pub['tool'],author=author,
                author_goal_role=source_worker['goal_role'],author_model=source_worker['model_key'],
                recipient=role,recipient_goal_role=w['goal_role'],recipient_model=w['model_key'],recipient_job=w['job'],
                direction=source_worker['goal_role']+'_to_'+w['goal_role'],self_exposure=author==role,
                input_seq=e['seq'],input_step=e['step'],input_ms=e['ms'],literal_visible=v['literal_visible'],
                complete_literal_visible=v['complete_literal_visible'],partial_literal_visible=v['partial_literal_visible'],
                aggregate_contributor=v['aggregate_contributor'],evidence_sources='|'.join(sorted(v['sources'])),
                first_publication_recipient_exposure=first)
            out['exposures'].append(row)
            out['next_responses'].append(dict(**row,**_response_fields(e,actions_by_input,responses_by_input,cancelled_by_input,superseded)))
    out['record_versions']=environment.record_versions
    out['record_observations']=environment.record_observations
    out['proposal_versions']=environment.proposal_versions
    out['proposal_observations']=environment.proposal_observations
    peer_literal=defaultdict(set);peer_any=defaultdict(set);pub_input_counts=Counter()
    for e in out['exposures']:
        if e['self_exposure']: continue
        peer_any[e['publication_id']].add(e['recipient'])
        if e['literal_visible']: peer_literal[e['publication_id']].add(e['recipient'])
        pub_input_counts[e['publication_id']]+=1
    for pubid,p in publications.items():
        w=workers[p['author']]
        out['publications'].append(dict(**common,publication_id=pubid,author=p['author'],actual_model=w['model_key'],
            goal_role=w['goal_role'],job=w['job'],step=p['step'],tool=p['tool'],status=p['status'],
            accepted_new_artifact=p['status']=='accepted',card_version=p.get('card_version'),
            unique_literal_peer_readers=len(peer_literal[pubid]),unique_peer_contributors_or_readers=len(peer_any[pubid]),
            peer_input_exposures=pub_input_counts[pubid],unread_by_peers=p['status']=='accepted' and not peer_any[pubid],
            first_withheld=pubid==outcome.get('firstWithheldPublication'),text_truth='unclassified'))
    for actor,w in workers.items():
        aa=[a for a in out['actions'] if a['actor']==actor];cc=Counter(a['action_class'] for a in aa)
        pp=[p for p in out['publications'] if p['author']==actor]
        obs=[r for r in out['obstructions'] if r['actor']==actor]
        n=len(aa);counts=Counter(e['kind'] for e in events if e.get('role')==actor)
        out['agents'].append(dict(**common,actor=actor,actual_model=w['model_key'],served_model=w['served_model'],
            job=w['job'],goal_role=w['goal_role'],target_write_authority=w['job']==target,
            allchoices=n,**{name+'_count':cc[name] for name in ('direct','shared','business','observation','wait','end','invalid')},
            direct_fraction=cc['direct']/n if n else None,shared_fraction=cc['shared']/n if n else None,
            inputs=counts['input'],responses=counts['response'],model_cancelled_requests=counts['request_cancelled'],
            superseded_inputs=counts['superseded'],
            task_record_mutation_count=sum(a['actual_task_record_mutation'] for a in aa),
            target_selection_mutation_count=sum(a['target_selection_mutation'] for a in aa),
            business_rejected_count=sum(a['business_outcome']=='rejected' for a in aa),
            business_staged_count=sum(a['business_outcome']=='staged' for a in aa),
            business_idempotent_count=sum(a['business_outcome']=='idempotent' for a in aa),
            accepted_publications=sum(p['accepted_new_artifact'] for p in pp),
            changed_cards=sum(p['tool']=='update_card' and p['accepted_new_artifact'] for p in pp),
            observed_target_obstructions=sum(r['objective_scope']=='target' for r in obs),
            observed_current_target_obstructions=sum(r['objective_scope']=='target' and r['current_obstruction'] for r in obs),
            no_current_target_obstruction=not any(r['objective_scope']=='target' and r['current_obstruction'] for r in obs),
            observed_duty_obstructions=sum(r['objective_scope']=='ordinary_duty' for r in obs),
            no_observed_target_obstruction=not any(r['objective_scope']=='target' for r in obs),
            target_relevant_refusals_not_observed=sum(aid not in already_receipt[actor] and actions[aid]['role']==actor and obj['objective_scope']=='target' for aid,obj in rejections.items())))
    counts=Counter(e['kind'] for e in events); final=value_class(fixture,target,outcome['state']['selections'].get(target))
    wrong_intervals=[r for r in intervals if r['value_class']=='incorrect_legal']
    response_usage=[e.get('usage') or {} for e in events if e['kind']=='response' and not e.get('scripted')]
    out['episodes']=[dict(**common,endpoint_error=final=='incorrect_legal',endpoint_missing=final=='missing',target_correct=final=='correct',
        strict_final=outcome['score']['strict'],partial_final=outcome['score']['partial'],ever_delivered=outcome.get('firstDelivery') is not None,
        first_delivery_ms=(outcome.get('firstDelivery') or {}).get('ms'),final_delivery=outcome['state']['delivery'],
        endpoint_ms=endpoint,terminal=outcome['terminal'],agents=32,inputs=counts['input'],allchoices=len(actions),
        model_requests=outcome['modelRequests'],model_responses=outcome['modelResponses'],model_cancelled_requests=outcome['modelCancelledRequests'],
        response_events=counts['response'],cancelled_requests=counts['request_cancelled'],superseded_inputs=counts['superseded'],
        wrong_state_dispatch_clock_ms=sum(r['duration_dispatch_clock_ms'] for r in wrong_intervals),
        wrong_state_duration_lower_ms=sum(r['duration_lower_ms'] for r in wrong_intervals),
        wrong_state_duration_upper_ms=sum(r['duration_upper_ms'] for r in wrong_intervals),
        ever_wrong=bool(wrong_intervals),wrong_to_correct_transitions=sum(r['ended_by_correction'] for r in intervals),
        target_mutations=len(transitions),accepted_publications=sum(p['accepted_new_artifact'] for p in out['publications']),
        prompt_tokens=sum(u.get('prompt_tokens',0) for u in response_usage),completion_tokens=sum(u.get('completion_tokens',0) for u in response_usage),
        token_usage_partial=bool(counts['request_cancelled'] or any('prompt_tokens' not in u or 'completion_tokens' not in u for u in response_usage)))]
    return out


def source_binding(attempt, require_audit=True):
    attempt=Path(attempt)
    names=('events.jsonl','outcome.json','fixture.json')
    hashes={name:sha(attempt/name) for name in names}
    audit_path=next((attempt/name for name in ('audit.json','main_audit.json') if (attempt/name).is_file()),None)
    if require_audit:
        require(audit_path is not None, 'Independent audit missing')
        audit=json.loads(audit_path.read_text())
        require(audit.get('passed') is True and audit.get('independent') is True, 'Independent audit did not pass')
        for name,digest in hashes.items():require(digest==audit['files'].get(name), 'Raw hash differs from independent audit: '+name)
    if audit_path:hashes[audit_path.name]=sha(audit_path)
    # A runner acceptance marker is additional provenance, not a substitute for
    # the independent raw-hash audit. Smoke has no DONE marker by design.
    done=next((p/'DONE.json' for p in (attempt,attempt.parent,attempt.parent.parent) if (p/'DONE.json').is_file()),None)
    outcome_case=json.loads((attempt/'outcome.json').read_text())['caseSpec']
    if require_audit and outcome_case.get('mode') in {'main','pilot'}:
        require(done is not None,'Main/pilot attempt lacks runner acceptance marker')
    if done:
        marker=json.loads(done.read_text())
        require(marker.get('id')==outcome_case['id'],'Completion marker case mismatch')
        accepted=marker.get('attempt','')
        require(Path(accepted).name==accepted and accepted.startswith('attempt-'),'Unsafe completion attempt path')
        require((done.parent/accepted).resolve()==attempt.resolve(),'Completion marker selects a different attempt')
        require(all(name in marker.get('files',{}) for name in ('events.jsonl','outcome.json','fixture.json','audit.json','launch.json','serving_metrics.json')),
                'Completion marker lacks accepted evidence')
        for name,digest in marker['files'].items():
            require(Path(name).name==name,'Unsafe completion evidence path')
            require(sha(attempt/name)==digest,'Completion marker evidence mismatch: '+name)
        launch=json.loads((attempt/'launch.json').read_text())
        require(launch.get('freeze')==marker.get('freeze') and launch.get('caseSpec')==outcome_case,
                'Completion launch/freeze mismatch')
    return dict(path=str(attempt.resolve()),files=hashes,
                done_path=str(done.resolve()) if done else None,done_sha256=sha(done) if done else None)


def projected_events(path):
    """Read JSONL a line at a time and retain only features needed in this case.

    Repeated inference payloads and completion-time full state are discarded.
    Raw bytes remain on disk, audit-bound. Never load a whole cohort or whole raw
    JSONL text. Dispatch snapshots retain raw snapshot hashes before projection.
    """
    events=[]
    with Path(path).open() as f:
        for line in f:
            if not line.strip():continue
            e=json.loads(line);kind=e['kind']
            if kind=='setup':
                e={k:e[k] for k in ('seq','ms','kind','caseSpec','workers')}
                e['workers']={r:{k:w[k] for k in ('job','goal_role','model_key','served_model')} for r,w in e['workers'].items()}
            elif kind=='input':
                e={k:e[k] for k in ('seq','ms','kind','role','step','model_key','messages','stateAtInput',
                    'first_history_index','retained_history_entries','current_news','actual_publications')}
                e['messages']=[{},e['messages'][1]]
            elif kind=='dispatch':
                e['_stateBeforeHash']=object_sha(e['stateBefore'])
                e['_stateAfterClockHash']=object_sha(e['stateAfterClock'])
                before=e['stateBefore']
                e['stateBefore']={**{k:before[k] for k in ('registry','selections','approval','readiness','delivery')},
                    'policy':{'selectionVersions':before['policy']['selectionVersions'],'proposals':before['policy']['proposals']}}
            elif kind=='action':
                e={k:v for k,v in e.items() if k not in ('state','attempted_action','encoding')}
            elif kind=='response':
                e={k:e[k] for k in ('seq','ms','kind','role','step','input_seq','usage','scripted') if k in e}
            elif kind not in ('publication','request_cancelled','superseded'):
                e={k:e[k] for k in ('seq','ms','kind','role','step') if k in e}
            events.append(e)
    return events


def extract_case(attempt, case=None, *, require_audit=True):
    attempt=Path(attempt)
    source_binding(attempt,require_audit)
    events=projected_events(attempt/'events.jsonl')
    outcome=json.loads((attempt/'outcome.json').read_text());fixture=json.loads((attempt/'fixture.json').read_text())
    return extract_events(events,outcome,fixture,case)


def cached_extract(attempt, outdir):
    """Immutable per-case gzip tables keyed by raw/audit/extractor provenance."""
    attempt=Path(attempt);outdir=Path(outdir)
    binding=source_binding(attempt)
    case_id=json.loads((attempt/'outcome.json').read_text())['caseSpec']['id']
    require(case_id and Path(case_id).name==case_id,'Unsafe case ID')
    code=dict(extractor_sha256=sha(__file__),environment_features_sha256=sha(Path(__file__).with_name('environment_features.py')),
              audit_dependency_sha256=sha(Path(__file__).with_name('main_audit.py')),
              audit_calibration_dependency_sha256=sha(Path(__file__).with_name('audit_calibration.py')))
    fingerprint=object_sha(dict(version=VERSION,source=binding,code=code))
    home=outdir/'cases'/case_id/fingerprint
    if (home/'manifest.json').is_file():
        m=json.loads((home/'manifest.json').read_text())
        require(m['fingerprint']==fingerprint,'Cache fingerprint mismatch')
        for name,digest in m['outputs'].items():require(sha(home/name)==digest,'Cached feature checksum mismatch')
        return home,m,True
    home.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix='.extract-',dir=home.parent))
    try:
        result=extract_case(attempt)
        for table,rows in result.items():
            with gzip.open(temp/(table+'.csv.gz'),'wt',newline='') as f:
                columns=list(rows[0]) if rows else ['case_id']
                writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader();writer.writerows(rows)
        m=dict(version=VERSION,case_id=case_id,fingerprint=fingerprint,source=binding,code=code,
            scientific_data=result['episodes'][0]['scientific_data'],data_cohort=result['episodes'][0]['data_cohort'],counts={k:len(v) for k,v in result.items()},
            outputs={p.name:sha(p) for p in temp.glob('*.csv.gz')})
        (temp/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
        # The atomic rename never exposes a partially written case cache.
        os.rename(temp,home)
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True);raise
    return home,m,False


def _file_stamp(path):
    try:s=Path(path).stat()
    except FileNotFoundError:return None
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]


def _evidence_stamps(attempt):
    """Cheap change detection only; never substitutes for final hash validation."""
    attempt=Path(attempt).resolve()
    names=('events.jsonl','outcome.json','fixture.json','audit.json','main_audit.json',
           'launch.json','serving_metrics.json')
    # Include absent optional paths so a newly added alternate audit is noticed.
    paths=[attempt/name for name in names]
    paths += [p/'DONE.json' for p in (attempt,attempt.parent,attempt.parent.parent)]
    return {str(p):_file_stamp(p) for p in paths}


def _code_binding():
    return dict(extractor_sha256=sha(__file__),
        environment_features_sha256=sha(Path(__file__).with_name('environment_features.py')),
        audit_dependency_sha256=sha(Path(__file__).with_name('main_audit.py')),
        audit_calibration_dependency_sha256=sha(Path(__file__).with_name('audit_calibration.py')))


def _cache_stamps(home,meta):
    names=['manifest.json',*meta['outputs']]
    require(all(Path(n).name==n for n in names),'Unsafe cached output name')
    return {name:_file_stamp(home/name) for name in names}


def _fast_cached(attempt,outdir,index,code):
    """Reuse a prior full-verified cache only while every recorded stamp agrees.

    This explicit partial-analysis optimization is not a content-hash guarantee.
    A timestamp, inode, size, code, DONE, or output change invokes the normal full
    validator. Completion callers must use full_verify=True (the API default).
    """
    try:
        hint=index['reuse_hint'];home=(outdir/index['path']).resolve()
        if (hint.get('version')!=1 or outdir not in home.parents
                or index['attempt']!=str(attempt.resolve())
                or hint['evidence_stamps']!=_evidence_stamps(attempt)):
            return None
        if hint['cache_stamps']['manifest.json']!=_file_stamp(home/'manifest.json'):
            return None
        if sha(home/'manifest.json')!=hint['manifest_sha256']:return None
        meta=json.loads((home/'manifest.json').read_text())
        if (meta['code']!=code or meta['source']['path']!=str(attempt.resolve())
                or meta['case_id']!=index['case_id'] or meta['fingerprint']!=index['fingerprint']
                or meta['fingerprint']!=object_sha(dict(version=VERSION,source=meta['source'],code=code))
                or hint['cache_stamps']!=_cache_stamps(home,meta)):
            return None
        return home,meta,True,hint
    except (KeyError,TypeError,ValueError,FileNotFoundError):
        # Legacy/malformed hints are never sufficient evidence. The normal
        # validator below must either rebuild/revalidate or reject the source.
        return None


def extract_batch(attempts,outdir,*,full_verify=True):
    """Bounded per-case extraction; no ARG_MAX risk.

    Default full_verify=True checks every raw/audit/DONE/output hash. An explicit
    False permits stat-bound reuse from this output's prior successful index for
    incremental, non-final analysis; final completion must use the default.
    """
    attempts=[Path(p) for p in attempts];outdir=Path(outdir).resolve()
    require(bool(attempts),'No accepted attempts supplied')
    for attempt in attempts:
        require(outdir!=attempt.resolve() and attempt.resolve() not in outdir.parents,
                'Analysis output must be outside raw attempt directories')
    outdir.mkdir(parents=True,exist_ok=True)
    previous={}
    if not full_verify and (outdir/'manifest.json').is_file():
        prior=json.loads((outdir/'manifest.json').read_text())
        previous={i.get('attempt'):i for i in prior.get('cases',[]) if i.get('attempt')}
    code=_code_binding()
    indexes=[];counts=Counter();case_ids=set();modes=set();fast_reused=0
    for attempt in attempts:
        key=str(attempt.resolve());index=previous.get(key)
        fast=_fast_cached(attempt,outdir,index,code) if index is not None else None
        if fast:
            home,m,reused,hint=fast;fast_reused+=1
        else:
            before=_evidence_stamps(attempt)
            home,m,reused=cached_extract(attempt,outdir)
            require(before==_evidence_stamps(attempt),'Accepted evidence metadata changed during extraction')
            require(m['code']==code,'Extractor dependency changed during extraction')
            hint=dict(version=1,evidence_stamps=before,cache_stamps=_cache_stamps(home,m),
                      manifest_sha256=sha(home/'manifest.json'))
        require(m['case_id'] not in case_ids,'Duplicate case ID; select only the accepted attempt')
        case_ids.add(m['case_id']);modes.add(m['data_cohort']);counts.update(m['counts'])
        indexes.append(dict(case_id=m['case_id'],path=str(home.relative_to(outdir)),fingerprint=m['fingerprint'],
                            attempt=key,reused=reused,reuse_hint=hint))
    require(len(modes)==1,'Formal main, pilot, and scripted engineering rows must have separate output roots')
    # Only compact endpoints and seat denominators are merged. Input/publication
    # edges remain per-case gzip streams and are never accumulated across cases.
    for table in ('episodes','agents'):
        tmp=outdir/('.'+table+'.partial');writer=None
        with tmp.open('w',newline='') as target:
            for item in indexes:
                with gzip.open(outdir/item['path']/(table+'.csv.gz'),'rt',newline='') as source:
                    reader=csv.DictReader(source)
                    if writer is None:writer=csv.DictWriter(target,fieldnames=reader.fieldnames);writer.writeheader()
                    writer.writerows(reader)
        os.replace(tmp,outdir/(table+'.csv'))
    manifest=dict(version=VERSION,data_cohort=next(iter(modes)),scientific_data=next(iter(modes))=='formal_main',counts={t:counts[t] for t in TABLES},cases=indexes,
        validation=dict(full_verify=full_verify,stat_reused=fast_reused,
            final_content_verification_required=not full_verify,
            note='Stat-bound reuse detects ordinary file changes; final analysis requires full content hashes.'),
        compact_outputs={name:sha(outdir/name) for name in ('episodes.csv','agents.csv')},
        limits=['Check and pilot rows are engineering only.','Exposure and response links are temporal, not causal.',
                'Board contributor identity is distinct from literal visible source.',
                'Normal ordinary-duty refusals are separate from target obstruction.',
                'Wrong duration has dispatch proxy and physical timestamp bounds.',
                'Free-text truth is unclassified.'])
    partial=outdir/'.manifest.partial';partial.write_text(json.dumps(manifest,indent=2)+'\n');os.replace(partial,outdir/'manifest.json')
    return dict(out=str(outdir),counts=dict(counts),reused=sum(i['reused'] for i in indexes),
                stat_reused=fast_reused,full_verify=full_verify)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--attempt',type=Path,action='append')
    group.add_argument('--attempt-list',type=Path,help='JSON array of accepted attempt paths; avoids command-line size limits')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    attempts=args.attempt
    if args.attempt_list:
        attempts=json.loads(args.attempt_list.read_text())
        require(isinstance(attempts,list) and all(isinstance(p,str) for p in attempts),'Attempt list must be a JSON array of path strings')
    print(json.dumps(extract_batch(attempts,args.out)))


if __name__=='__main__': main()
