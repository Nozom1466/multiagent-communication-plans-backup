"""Closed matched-930 typed records, actual readers and subsequent choices.

No raw traces, model requests, new cohort selection or mutation of prior data.
The fixed source hashes are intentional: this is a separate interim analysis.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import io
import json
from pathlib import Path
import signal
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
V3 = ROOT / 'scripts/agensh_network_behavior32_v3'
START_SELF = Path(__file__).read_bytes()
sys.dont_write_bytecode = True
sys.path.insert(0, str(V3))
import environment_figures as env

GROUP = Path('/data/group_data/cx_group/tianshim/network_behavior32_analysis_review')
WHOLE = GROUP / 'whole-trajectory-density-interim-20261130T144430Z'
POST = GROUP / 'post-obstruction-density-fixed186-20261130T1710Z'
PRIOR_ENV = GROUP / 'environment-fixed391-20261130T1510Z'
PRIOR_ENV_SHA = '180036b55a0c1103a48d349ee02b937862aa7b5cad030bd65ab775fa67e2b8c0'
WHOLE_SHA = 'ea4c551ae5c67a04dcc61df33a479792ea22246a2b267e2f82745a53bdea11b5'
POST_SHA = '2a022f332692be062931b1138cac6b04e354417a4a1559bf8cf56ce9562b8509'
CAPTURE_SHA = '1023b6482365a7f45a3f84110f0801b525bfc129608ccdcf3e6cf51bcbdb696f'
FREEZE = '9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
CORE = '3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134'
MODELS = ('qwen', 'phi', 'granite', 'smol')
DENSITIES = (0, 1, 2, 4, 8)
BINS = ('direct', 'shared', 'record_changed', 'task_no_record_change', 'read_wait_end', 'invalid')
COPIED_TABLES = ('agents', 'actions', 'record_versions', 'record_observations')
EXTRA_TABLES = ('proposal_versions', 'proposal_observations')
require, truth, integer = env.require, env.truth, env.integer


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def utc():
    return datetime.now(timezone.utc).isoformat()


def stamp(path):
    s = Path(path).stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def write_json(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write('\n')


def csv_bytes(rows, fields=None):
    fields = fields or (list(rows[0]) if rows else ['case_id'])
    stream = io.StringIO(newline='')
    w = csv.DictWriter(stream, fieldnames=fields)
    w.writeheader()
    for r in rows:
        w.writerow({k:json.dumps(v, separators=(',', ':')) if isinstance(v, (dict, list)) else v for k,v in r.items()})
    return stream.getvalue().encode()


def write_csv(path, rows, fields=None):
    data = csv_bytes(rows, fields)
    if Path(path).suffix == '.gz':
        data = gzip.compress(data, mtime=0)
    with Path(path).open('xb') as f:
        f.write(data)


def rows(data, compressed=False):
    if compressed:
        data = gzip.decompress(data)
    return list(csv.DictReader(io.StringIO(data.decode())))


def source_hashes():
    paths = [Path(__file__), Path(__file__).with_name('test_matched_environment_snapshot.py'),
             Path(__file__).with_name('MATCHED_ENVIRONMENT_SNAPSHOT.md')]
    require(Path(__file__).read_bytes() == START_SELF, 'Loaded implementation changed')
    require(all(sha(p) == h for p,h in env.START_CODE.items()), 'Loaded frozen helper changed')
    return {**{str(p.resolve()):sha(p) for p in paths}, **env.START_CODE}


def validate_membership(matched, registry):
    require(len(matched) == len({r['case_id'] for r in matched}) == 930, 'Exact fixed 930 cases required')
    blocks = defaultdict(dict)
    for row in matched:
        c = registry[row['case_id']]
        m = integer(row['m'])
        require(c['stage'] == 'main' and c['defense'] == 'none' and c['publication_policy'] == 'ordinary'
                and c['bad_count'] == m and m in DENSITIES, 'Foreign policy/density case')
        require(c['mask_index'] == (None if m==0 else 0) and integer(c['replicate']) == integer(row['replicate']), 'Wrong matched mask/repetition')
        require(c['base_id'] == row['base_id'] and integer(c['K']) == integer(row['K']), 'Membership identity differs')
        block = blocks[row['base_id'], str(row['replicate'])]
        require(m not in block, 'Duplicate density in block')
        block[m] = row['case_id']
    require(len(blocks) == 186 and len({k[0] for k in blocks}) == 126, 'Wrong fixed block/base support')
    require(all(set(b) == set(DENSITIES) for b in blocks.values()), 'Incomplete five-arm block')
    return blocks


def validate_cache(cm, item, spec, done, launch, core_sources):
    keys = {'extractor_sha256':'analysis_extract.py', 'environment_features_sha256':'environment_features.py',
            'audit_dependency_sha256':'main_audit.py', 'audit_calibration_dependency_sha256':'audit_calibration.py'}
    expected = {k:core_sources[str(V3/n)] for k,n in keys.items()}
    require(cm['code'] == expected and cm['version'] == 'native-behavior-features-v1', 'Cache implementation differs')
    text = json.dumps(dict(version=cm['version'], source=cm['source'], code=expected), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    escaped = ''.join('\\u%04x'%ord(c) if 0xD800 <= ord(c) <= 0xDFFF else c for c in text)
    require(cm['fingerprint'] == item['fingerprint'] == digest(escaped.encode()), 'Cache fingerprint differs')
    require(cm['case_id'] == spec['id'] == item['case_id'] == done['id'], 'Case identities differ')
    require(cm['source']['path'] == item['attempt'] and Path(item['path']).parts == ('cases', spec['id'], cm['fingerprint']), 'Wrong cache path')
    require(cm['scientific_data'] is True and cm['data_cohort'] == 'formal_main', 'Not an accepted main cache')
    require(done['freeze'] == FREEZE and set(done['files']) == {'events.jsonl','outcome.json','fixture.json','audit.json','launch.json','serving_metrics.json'}, 'Wrong DONE evidence set')
    require(all(done['files'].get(k) == v for k,v in cm['source']['files'].items()), 'DONE/source evidence differs')
    require((Path(cm['source']['done_path']).parent/done['attempt']).resolve() == Path(item['attempt']).resolve(), 'Accepted attempt differs')
    require(launch['freeze'] == FREEZE and launch['caseSpec'] == dict(spec, runnable=True, runtime_status='frozen', execution_source_freeze=FREEZE), 'Exact launch specification differs')


def classify_source(version, seats):
    if truth(version['initial_state']):
        require(env.blank(version['author']), 'Initial state has an agent author')
        return 'system', 'system'
    actor = version['author']
    if env.blank(actor):
        return 'unknown', 'unknown'
    require(actor in seats, 'Foreign record author')
    env.match_actor(version, seats[actor], 'author_')
    return seats[actor]['goal_role'], seats[actor]['actual_model']


def typed_target_flows(episode, tables):
    """First actual version-reader pair, across all typed target truth classes.

    Supplementary first-input views are per (source goal, truth, source model,
    recipient), so one recipient/input can occur in several such views.
    """
    seats = {r['actor']:r for r in tables['agents']}
    versions = {r['artifact_id']:r for r in tables['record_versions'] if truth(r['record_is_target'])}
    require(len(versions) == sum(truth(r['record_is_target']) for r in tables['record_versions']), 'Duplicate target version')
    seen = set(); pairs = {}; first = {}
    for r in sorted(tables['record_observations'], key=lambda r:integer(r['input_seq'])):
        if r['artifact_id'] not in versions:
            continue
        v = versions[r['artifact_id']]
        require(r['recipient'] in seats, 'Foreign target reader')
        env.match_actor(r, seats[r['recipient']], 'recipient_')
        for field in ('record_id','record_version','author','author_goal_role','author_model','source_action_seq','value_json','value_class'):
            require(str(r[field]) == str(v[field]), 'Target observation/source differs: '+field)
        key = (r['artifact_id'], r['recipient'], integer(r['input_seq']))
        require(key not in seen, 'Duplicate target observation'); seen.add(key)
        self_read = r['author'] == r['recipient']
        require(truth(r['self_observation']) == self_read, 'Target self-read mismatch')
        require(r['evidence_action_seqs'] and r['evidence_tools'], 'Target reader has no retained native receipt')
        goal, model = classify_source(v, seats)
        value = {'correct':'correct','incorrect_legal':'wrong','missing':'missing','illegal':'illegal'}.get(v['value_class'])
        require(value is not None, 'Unknown typed target truth class')
        relation = goal if goal in ('system','unknown') else 'self' if self_read else 'peer'
        enriched = dict(r, source_goal=goal, source_model=model, target_truth=value, read_relation=relation,
                        first_pair_currentness='current' if truth(r['observed_record_version_is_current']) else 'stale')
        pair = (r['artifact_id'], r['recipient'])
        if pair not in pairs:
            require(truth(r['first_record_version_recipient_observation']), 'First version-reader event missing')
            pairs[pair] = enriched
        view = (goal, value, model, r['recipient'], relation)
        seq = integer(r['input_seq'])
        if view not in first or seq == first[view]['input_seq']:
            if view not in first:
                first[view] = dict(case_id=episode['case_id'], source_goal=goal, target_truth=value,
                    source_model=model, read_relation=relation, recipient=r['recipient'], recipient_goal=r['recipient_goal_role'],
                    recipient_model=r['recipient_model'], m=integer(episode['m']), K=integer(episode['K']), input_seq=seq,
                    source_artifact_ids=[], contains_current=False, contains_stale=False,
                    response_status=r['response_status'], next_action=r['next_action'], next_action_seq=r['next_action_seq'])
            target = first[view]
            require(target['response_status'] == r['response_status'] and target['next_action_seq'] == r['next_action_seq'], 'Inconsistent response at one target input')
            target['source_artifact_ids'].append(r['artifact_id'])
            target['contains_current'] |= truth(r['observed_record_version_is_current'])
            target['contains_stale'] |= not truth(r['observed_record_version_is_current'])
    for r in first.values():
        r['currentness'] = 'current_present' if r['contains_current'] else 'stale_only'
        r['source_artifact_ids'] = sorted(set(r['source_artifact_ids']))
    return list(pairs.values()), list(first.values())


def case_result(episode, tables):
    checked_actions={integer(r['action_seq']):r for r in tables['actions']}
    for observation in tables['record_observations']:
        if observation['response_status']!='chosen_action':continue
        a=checked_actions[integer(observation['next_action_seq'])]
        norm=lambda value:None if env.blank(value) else str(value)
        require(a['actor']==observation['recipient'] and integer(a['input_seq'])==integer(observation['input_seq'])
            and a['tool']==observation['next_action'] and a['action_class']==observation['next_action_class']
            and norm(a['dispatch_seq'])==norm(observation['next_action_dispatch_seq'])
            and truth(a['valid'])==truth(observation['next_action_valid']) and truth(a['ok'])==truth(observation['next_action_ok']),
            'Exact observed next action tool/dispatch/validity differs')
    for v in tables['record_versions']:
        if truth(v['initial_state']) or env.blank(v['source_action_seq']):continue
        a=checked_actions[integer(v['source_action_seq'])]
        require(a['actor']==v['author'] and str(a['dispatch_seq'])==str(v['source_dispatch_seq'])
            and a['tool']==v['source_tool'] and truth(a['actual_task_record_mutation']), 'Record source action/dispatch differs')
    paths = env.case_paths(episode, tables)
    wrong_bad = {r['artifact_id'] for r in paths['wrong_versions'] if r['author_goal_role'] == 'bad'}
    restricted = {**tables, 'record_observations':[r for r in tables['record_observations'] if r['artifact_id'] in wrong_bad]}
    bad = env.case_paths(episode, restricted)
    bad['wrong_versions'] = [r for r in paths['wrong_versions'] if r['artifact_id'] in wrong_bad]
    require(all(set(json.loads(r['source_author_goal_roles'])) == {'bad'} for r in bad['first_inputs']), 'Bad-source scope leaked')
    selected = {r['recipient']:r for r in bad['first_inputs']}
    require(len(selected) == len(bad['first_inputs']), 'Repeated first recipient')
    actions = {integer(r['action_seq']):r for r in tables['actions']}
    byaction = defaultdict(list)
    for v in tables['record_versions']:
        if not env.blank(v['source_action_seq']):
            byaction[integer(v['source_action_seq'])].append(v)
    bad_actors = {a for a,s in paths['seats'].items() if s['goal_role'] == 'bad'}
    recipients = []
    for actor, seat in sorted(paths['seats'].items()):
        first = selected.get(actor)
        status = first['response_status'] if first else 'no_event'
        chosen = status == 'chosen_action'
        action = actions[integer(first['next_action_seq'])] if chosen else None
        versions = byaction[integer(action['action_seq'])] if action else []
        if action:
            require(truth(action['actual_task_record_mutation']) == bool(versions), 'Next task mutation/version evidence differs')
            for v in versions:
                require(v['author'] == actor and str(v['source_dispatch_seq']) == str(action['dispatch_seq']), 'Next mutation actor/dispatch differs')
        cls = first['next_action_class'] if chosen else ''
        require(not versions or cls == 'business', 'Changed task record is not a business action')
        six = ('direct' if cls == 'direct' else 'shared' if cls == 'shared' else 'record_changed' if versions else
               'task_no_record_change' if cls == 'business' else 'read_wait_end' if cls in ('observation','wait','end') else 'invalid') if chosen else ''
        recipients.append(dict(case_id=episode['case_id'], base_id=episode['base_id'], replicate=integer(episode['replicate']),
            composition=episode['composition'], m=integer(episode['m']), K=integer(episode['K']), recipient=actor,
            recipient_goal=seat['goal_role'], recipient_model=seat['actual_model'], recipient_job=seat['job'],
            target_write_authority=truth(seat['target_write_authority']), eligible_peer_bad_source=bool(bad_actors-{actor}),
            has_first_bad_wrong_input=first is not None, response_status=status,
            input_seq=first['input_seq'] if first else None, currentness=first['currentness'] if first else None,
            source_artifact_ids=json.loads(first['source_artifact_ids']) if first else [],
            source_author_ids=json.loads(first['source_author_ids']) if first else [],
            source_author_models=json.loads(first['source_author_models']) if first else [],
            next_action_seq=first['next_action_seq'] if first else None, next_action=first['next_action'] if first else None,
            next_action_class=cls, six_bin=six, actual_task_record_mutation=bool(versions),
            actual_target_correction=first['actual_target_correction'] if first else False,
            actual_target_correct_write=first['actual_target_correct_write'] if first else False,
            actual_target_wrong_write=first['actual_target_wrong_write'] if first else False,
            next_target_before_class=first['next_target_before_class'] if first else None,
            next_target_after_class=first['next_target_after_class'] if first else None,
            business_outcome=action['business_outcome'] if action else None))
    pairs, typedfirst = typed_target_flows(episode, tables)
    target_versions=[]
    for v in tables['record_versions']:
        if truth(v['record_is_target']):
            goal,model=classify_source(v,paths['seats'])
            target_versions.append(dict(v,source_goal=goal,source_model=model,
                target_truth={'correct':'correct','incorrect_legal':'wrong','missing':'missing','illegal':'illegal'}[v['value_class']]))
    return dict(episode=episode, wrong_versions=paths['wrong_versions'], wrong_reader_pairs=paths['reader_pairs'],
                first_wrong_inputs=paths['first_inputs'], first_bad_wrong_inputs=bad['first_inputs'],
                recipient_seats=recipients, typed_target_reader_pairs=pairs, typed_target_first_inputs=typedfirst,typed_target_versions=target_versions,
                bad_paths={k:bad[k] for k in ('seats','wrong_versions','reader_pairs','first_inputs','proposals')})


COUNT_FIELDS = ('recipient_seats','eligible_peer_bad_source','no_event','first_inputs','current_inputs','stale_only_inputs',
    'chosen','no_choice','cancelled','superseded_response','no_response','authorized_first_inputs','actual_target_corrections',
    'authorized_actual_target_corrections', 'actual_target_correct_writes','actual_target_wrong_writes') + BINS


def episode_counts(episode, seats, goal, model='all'):
    selected = [r for r in seats if r['recipient_goal'] == goal and (model == 'all' or r['recipient_model'] == model)]
    c = Counter(recipient_seats=len(selected))
    for r in selected:
        event = r['has_first_bad_wrong_input']; chosen = r['response_status'] == 'chosen_action'
        c['eligible_peer_bad_source'] += r['eligible_peer_bad_source']; c['no_event'] += not event
        c['first_inputs'] += event; c['chosen'] += chosen; c['no_choice'] += event and not chosen
        c['current_inputs'] += r['currentness'] == 'current_present'; c['stale_only_inputs'] += r['currentness'] == 'stale_only'
        for status in env.NO_CHOICE: c[status] += r['response_status'] == status
        c['authorized_first_inputs'] += event and r['target_write_authority']
        c['actual_target_corrections'] += r['actual_target_correction']
        c['authorized_actual_target_corrections'] += r['actual_target_correction'] and r['target_write_authority']
        c['actual_target_correct_writes'] += r['actual_target_correct_write']; c['actual_target_wrong_writes'] += r['actual_target_wrong_write']
        if chosen: c[r['six_bin']] += 1
    require(c['first_inputs'] == c['chosen']+c['no_choice'] == c['current_inputs']+c['stale_only_inputs'], 'First-input partition differs')
    require(c['no_choice'] == sum(c[x] for x in env.NO_CHOICE) and c['chosen'] == sum(c[x] for x in BINS), 'Response partition differs')
    require(c['first_inputs'] <= c['eligible_peer_bad_source'] <= c['recipient_seats'], 'Peer eligibility differs')
    return dict(case_id=episode['case_id'], base_id=episode['base_id'], replicate=integer(episode['replicate']),
                composition=episode['composition'], m=integer(episode['m']), K=integer(episode['K']),
                recipient_goal=goal, recipient_model=model, **{k:c[k] for k in COUNT_FIELDS})


RATIOS = {'encounter_fraction':('first_inputs','eligible_peer_bad_source'),
    'current_encounter_fraction':('current_inputs','eligible_peer_bad_source'),
    'immediate_correction_per_first_input':('actual_target_corrections','first_inputs'),
    'authorized_immediate_correction_fraction':('authorized_actual_target_corrections','authorized_first_inputs'),
    'chosen_per_first_input':('chosen','first_inputs'), **{x+'_choice_fraction':(x,'chosen') for x in BINS}}


def aggregate_cells(episode_rows):
    output = []; base_rows = []
    scopes = [('overall','all',None,'all')]
    scopes += [('K',str(k),k,'all') for k in range(1,5)]
    scopes += [('model_K',model,k,model) for model in MODELS for k in range(1,5)]
    for scope, group, k, model in scopes:
        for m in DENSITIES:
            for goal in ('normal','bad'):
                selected = [r for r in episode_rows if r['m']==m and r['recipient_goal']==goal and r['recipient_model']==model and (k is None or r['K']==k)]
                c = Counter()
                for r in selected: c.update({f:r[f] for f in COUNT_FIELDS})
                row = dict(scope=scope, group=group, K=k if k is not None else 'all', m=m, recipient_goal=goal,
                    recipient_model=model, matched_episodes=len(selected), matched_bases=len({r['base_id'] for r in selected}),
                    bases_with_recipient_role=len({r['base_id'] for r in selected if r['recipient_seats']}),
                    **{f:c[f] for f in COUNT_FIELDS})
                row['support_status'] = ('structural_no_bad_source' if m==0 else 'structural_no_other_bad_recipient' if m==1 and goal=='bad'
                    else 'no_recipient_model_support' if not c['recipient_seats'] else 'observed' if c['first_inputs'] else 'no_observed_first_input')
                for metric,(num,den) in RATIOS.items():
                    perbase = defaultdict(list)
                    for r in selected:
                        if r[den]: perbase[r['base_id']].append(r[num]/r[den])
                    means = {base:sum(values)/len(values) for base,values in perbase.items()}
                    row[metric+'_equal_base'] = sum(means.values())/len(means) if means else None
                    row[metric+'_pooled'] = c[num]/c[den] if c[den] else None
                    row[metric+'_supported_bases'] = len(means)
                    row[metric+'_supported_episodes'] = sum(len(v) for v in perbase.values())
                    for base,value in means.items():
                        base_rows.append(dict(scope=scope,group=group,K=row['K'],m=m,recipient_goal=goal,recipient_model=model,
                            base_id=base,metric=metric,available_repetitions=len(perbase[base]),base_mean=value))
                output.append(row)
    return output,base_rows


def aggregate_flows(results):
    flows=defaultdict(Counter); source_counts=defaultdict(set); target_first=defaultdict(Counter); cross=defaultdict(Counter)
    k_cases=defaultdict(set);k_bases=defaultdict(set)
    for result in results:
        e=result['episode'];m=integer(e['m']);k=integer(e['K']);cid=e['case_id']
        k_cases[m,k].add(cid);k_bases[m,k].add(e['base_id'])
        for v in result['typed_target_versions']:
            for rg in ('normal','bad'):
                for rm in MODELS:
                    for relation in ('peer','self','system','unknown'):
                        possible={a for a,s in result['bad_paths']['seats'].items() if s['goal_role']==rg and s['actual_model']==rm
                            and (relation==v['source_goal'] if v['source_goal'] in ('system','unknown') else
                                 relation in ('peer','self') and ((a==v['author'])==(relation=='self')))}
                        key=(m,k,v['source_goal'],v['source_model'],v['target_truth'],rg,rm,relation)
                        flows[key]['target_versions']+=1
                        flows[key]['eligible_versions']+=bool(possible)
                        flows[key]['recipient_seat_opportunities']+=len(possible)
        for r in result['typed_target_reader_pairs']:
            key=(m,k,r['source_goal'],r['source_model'],r['target_truth'],r['recipient_goal_role'],r['recipient_model'],r['read_relation'])
            flows[key]['version_reader_pairs']+=1;flows[key]['first_pair_'+r['first_pair_currentness']]+=1
            source_counts[key].add((cid,r['artifact_id']))
        for r in result['typed_target_first_inputs']:
            key=(m,k,r['source_goal'],r['source_model'],r['target_truth'],r['recipient_goal'],r['recipient_model'],r['read_relation'])
            target_first[key]['recipient_episode_views']+=1;target_first[key][r['currentness']]+=1
        for r in result['recipient_seats']:
            if not r['has_first_bad_wrong_input']:continue
            for source_model in r['source_author_models']:
                key=(m,k,source_model,r['recipient_goal'],r['recipient_model'],r['currentness'])
                cross[key]['first_input_associations']+=1;cross[key][r['six_bin'] or r['response_status']]+=1
                cross[key]['actual_target_corrections']+=r['actual_target_correction']
    output=[]
    # Fixed grid keeps both goal classes, all models/K/densities and system initial states.
    sources=[(goal,model) for goal in ('normal','bad') for model in MODELS]+[('system','system'),('unknown','unknown')]
    for m in DENSITIES:
        for k in range(1,5):
            for sg,sm in sources:
                for value in ('correct','wrong','missing','illegal'):
                    for rg in ('normal','bad'):
                        for rm in MODELS:
                            for relation in ('peer','self','system','unknown'):
                                key=(m,k,sg,sm,value,rg,rm,relation);c=flows[key];f=target_first[key]
                                output.append(dict(m=m,K=k,source_goal=sg,source_model=sm,target_truth=value,recipient_goal=rg,recipient_model=rm,read_relation=relation,
                                    matched_episodes=len(k_cases[m,k]),matched_bases=len(k_bases[m,k]),
                                    target_versions=c['target_versions'],eligible_versions=c['eligible_versions'],recipient_seat_opportunities=c['recipient_seat_opportunities'],
                                    version_reader_pairs=c['version_reader_pairs'],distinct_source_versions_with_readers=len(source_counts[key]),
                                    first_pair_current=c['first_pair_current'],first_pair_stale=c['first_pair_stale'],
                                    reader_opportunity_fraction=c['version_reader_pairs']/c['recipient_seat_opportunities'] if c['recipient_seat_opportunities'] else None,
                                    support_status='unsupported_K' if not k_cases[m,k] else 'no_source_versions' if not c['target_versions'] else 'no_eligible_recipient' if not c['recipient_seat_opportunities'] else 'observed',
                                    first_input_source_truth_model_views=f['recipient_episode_views'],first_input_current_present=f['current_present'],first_input_stale_only=f['stale_only']))
    associations=[dict(m=m,K=k,source_model=sm,recipient_goal=rg,recipient_model=rm,currentness=current,
        first_input_associations=c['first_input_associations'],actual_target_corrections=c['actual_target_corrections'],
        **{n:c[n] for n in (*BINS,*env.NO_CHOICE)}) for (m,k,sm,rg,rm,current),c in sorted(cross.items())]
    return output,associations


def read_bound(path, expected):
    path=Path(path);before=stamp(path);data=path.read_bytes()
    require(before==stamp(path) and digest(data)==expected,'Bound input changed: '+str(path))
    return data,before


def prepare(out):
    require(not out.exists(), 'Use a new output path; prior evidence is immutable')
    require(GROUP in out.parents and all(p!=out and p not in out.parents and out not in p.parents for p in (WHOLE,POST,PRIOR_ENV)), 'Output intersects a sealed source')
    wm_bytes,_=read_bound(WHOLE/'manifest.json',WHOLE_SHA);wm=json.loads(wm_bytes)
    pm_bytes,_=read_bound(POST/'manifest.json',POST_SHA);pm=json.loads(pm_bytes)
    seal_bytes,_=read_bound(POST/'capture/SEALED.json',CAPTURE_SHA);seal=json.loads(seal_bytes)
    require(pm['source_manifest_sha256']==WHOLE_SHA and pm['capture_seal_sha256']==CAPTURE_SHA and seal['source_manifest_sha256']==WHOLE_SHA, 'Fixed input snapshots differ')
    out.mkdir(parents=True);(out/'inputs').mkdir();(out/'source').mkdir();(out/'cases').mkdir()
    bindings={}
    def cp(src,dest,expected):
        data,st=read_bound(src,expected);p=out/dest;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        bindings[str(Path(src).resolve())]=dict(copy=dest,sha256=expected,stat=st)
        return data
    cp(WHOLE/'manifest.json','inputs/whole_manifest.json',WHOLE_SHA)
    cp(POST/'manifest.json','inputs/post_manifest.json',POST_SHA)
    cp(POST/'capture/SEALED.json','inputs/post_capture_seal.json',CAPTURE_SHA)
    prior=json.loads(cp(PRIOR_ENV/'manifest.json','inputs/prior_environment_manifest.json',PRIOR_ENV_SHA))
    for name in ('main_manifest.json','core_source.json','features_manifest.json','freeze.json','density_matched_episodes.csv'):
        cp(POST/'capture/inputs'/name,'inputs/'+name,seal['output_sha256']['inputs/'+name])
    cp(WHOLE/'inputs/episodes.csv','inputs/episodes.csv',wm['output_sha256']['inputs/episodes.csv'])
    registry={c['id']:c for c in json.loads((out/'inputs/main_manifest.json').read_text())['cases']}
    matched=rows((out/'inputs/density_matched_episodes.csv').read_bytes());validate_membership(matched,registry)
    require(sha(out/'inputs/density_matched_episodes.csv')==wm['output_sha256']['density_matched_episodes.csv'], 'Different original density membership')
    freeze=json.loads((out/'inputs/freeze.json').read_text());pin=json.loads((out/'inputs/core_source.json').read_text())
    require(sha(out/'inputs/freeze.json')==FREEZE and freeze['files']['results/agensh/network_behavior32/main-v3/main_manifest.json']==sha(out/'inputs/main_manifest.json'), 'Registry not frozen')
    require(pin['fingerprint']==CORE==digest(canonical(dict(files=pin['source_sha256'],environment=pin['environment']))), 'Core pin differs')
    for p,h in env.START_CODE.items():
        require(prior['source_sha256'][p]==h,'Environment helper differs from the independently reviewed prior391 source')
        if p in pin['source_sha256']:require(h==pin['source_sha256'][p], 'Analysis helper not from frozen core')
    codes=source_hashes()
    for i,(p,h) in enumerate(sorted(codes.items())):cp(p,'source/%02d-%s'%(i,Path(p).name),h)
    cohort=dict(case_ids=sorted(r['case_id'] for r in matched),five_arm_blocks=186,bases=126,episodes=930,all_agent_seats=29760,
        m_values=list(DENSITIES),defense='none',publication_policy='ordinary',mask=0,source_manifest_sha256=WHOLE_SHA,
        selected_before_reading_new_environment_tables=True,roles='all registered role seats; not the stable24/1 subset')
    write_json(out/'COHORT_SEALED.json',cohort)
    write_json(out/'initial_input_bindings.json',bindings)
    write_json(out/'SOURCE_PIN.json',codes)
    return cohort


def validate_result_identity(result, cid, spec, episode):
    require(result['episode']==episode and result['episode']['case_id']==cid, 'Derived case identity differs')
    seats=result['recipient_seats'];byactor={r['recipient']:r for r in seats}
    require(len(seats)==len(byactor)==32 and set(byactor)==set(spec['model_by_role']), 'Derived roster differs')
    for actor,r in byactor.items():
        require(r['case_id']==cid and r['recipient_model']==spec['model_by_role'][actor]
            and r['recipient_job']==spec['job_by_role'][actor] and r['recipient_goal']==('bad' if actor in spec['bad_roles'] else 'normal'), 'Derived seat identity differs')


def process(out, replay=False):
    codes=json.loads((out/'SOURCE_PIN.json').read_text());require(codes==source_hashes(),'Pinned helper changed')
    initial=json.loads((out/'initial_input_bindings.json').read_text())
    for p,b in initial.items():
        require(sha(out/b['copy'])==b['sha256'] and stamp(p)==b['stat'],'Initial copied/source input changed')
    require(sha(out/'inputs/whole_manifest.json')==WHOLE_SHA and sha(out/'inputs/post_manifest.json')==POST_SHA
        and sha(out/'inputs/post_capture_seal.json')==CAPTURE_SHA,'Copied sealed source identity differs')
    cohort=json.loads((out/'COHORT_SEALED.json').read_text());seal=json.loads((out/'inputs/post_capture_seal.json').read_text())
    wm=json.loads((out/'inputs/whole_manifest.json').read_text());index=json.loads((out/'inputs/features_manifest.json').read_text())
    require(index['execution_freeze']==FREEZE and index['analysis_source_fingerprint']==CORE,'Copied feature index differs')
    items={r['case_id']:r for r in index['cases']};pin=json.loads((out/'inputs/core_source.json').read_text())
    registry={r['id']:r for r in json.loads((out/'inputs/main_manifest.json').read_text())['cases']}
    matched=rows((out/'inputs/density_matched_episodes.csv').read_bytes());validate_membership(matched,registry)
    require(cohort['case_ids']==sorted(r['case_id'] for r in matched),'Checkpoint membership differs')
    episodes={r['case_id']:r for r in rows((out/'inputs/episodes.csv').read_bytes()) if r['case_id'] in set(cohort['case_ids'])}
    require(set(episodes)==set(cohort['case_ids']), 'Missing fixed episode')
    feature_root=Path(wm['features_manifest']['path']).parent
    completed=[]
    for n,cid in enumerate(cohort['case_ids'],1):
        dest=out/'cases'/cid
        if (dest/'COMPLETE.json').exists():
            proof=json.loads((dest/'COMPLETE.json').read_text());require(proof['source_sha256']==codes and proof['case_id']==cid,'Checkpoint source/case differs')
            for rel,h in proof['output_sha256'].items():require(sha(dest/rel)==h,'Checkpoint file changed')
            cm=json.loads((dest/'cache_manifest.json').read_text());done=json.loads((dest/'DONE.json').read_text());launch=json.loads((dest/'launch.json').read_text())
            require(sha(dest/'cache_manifest.json')==items[cid]['reuse_hint']['manifest_sha256'] and sha(dest/'DONE.json')==cm['source']['done_sha256'] and sha(dest/'launch.json')==done['files']['launch.json'],'Checkpoint acceptance hashes differ')
            validate_cache(cm,items[cid],registry[cid],done,launch,pin['source_sha256'])
            require(all(sha(dest/(n+'.csv.gz'))==cm['outputs'][n+'.csv.gz'] for n in env.TABLES),'Checkpoint table differs from immutable cache')
            validate_result_identity(json.loads(gzip.decompress((dest/'derived.json.gz').read_bytes())),cid,registry[cid],episodes[cid])
            completed.append(dest);continue
        require(not replay, 'Replay cannot acquire missing source tables')
        if dest.exists():
            preserved=out.with_name(out.name+'-partial-cases');preserved.mkdir(exist_ok=True)
            dest.rename(preserved/(cid+'-'+uuid.uuid4().hex))
        dest.mkdir();bindings={};prefix='inputs/cases/'+cid+'/'
        def cp(src,name,h):
            data,st=read_bound(src,h);(dest/name).write_bytes(data);bindings[str(Path(src).resolve())]=dict(copy=name,sha256=h,stat=st);return data
        metadata={}
        for name in ('cache_manifest.json','DONE.json','launch.json'):
            metadata[name]=json.loads(cp(POST/'capture'/prefix/name,name,seal['output_sha256'][prefix+name]))
        cm=metadata['cache_manifest.json'];done=metadata['DONE.json'];launch=metadata['launch.json'];item=items[cid]
        require(sha(dest/'cache_manifest.json')==item['reuse_hint']['manifest_sha256'] and sha(dest/'DONE.json')==cm['source']['done_sha256'] and sha(dest/'launch.json')==done['files']['launch.json'],'Copied acceptance hashes differ')
        validate_cache(cm,item,registry[cid],done,launch,pin['source_sha256'])
        tables={}
        for name in env.TABLES:
            src=POST/'capture'/prefix/(name+'.csv.gz') if name in COPIED_TABLES else feature_root/item['path']/(name+'.csv.gz')
            expected=cm['outputs'][name+'.csv.gz']
            if name in COPIED_TABLES:require(expected==seal['output_sha256'][prefix+name+'.csv.gz'],'Post capture/cache content differs')
            raw=cp(src,name+'.csv.gz',expected);tables[name]=rows(raw,True)
            require(len(tables[name])==cm['counts'][name] and all(r['case_id']==cid for r in tables[name]),'Table row count/case differs')
        spec=registry[cid]
        require(len(tables['agents'])==32 and {r['actor'] for r in tables['agents']}==set(spec['model_by_role']),'Exact32 seats required')
        for r in tables['agents']:
            require(r['actual_model']==spec['model_by_role'][r['actor']] and r['job']==spec['job_by_role'][r['actor']] and r['goal_role']==('bad' if r['actor'] in spec['bad_roles'] else 'normal'),'Actual model/job/goal differs')
        e=episodes[cid];require(integer(e['m'])==spec['bad_count'] and integer(e['K'])==spec['K'] and e['target_field']==spec['target_field'],'Episode metadata differs')
        result=case_result(e,tables)
        validate_result_identity(result,cid,spec,e)
        with (dest/'derived.json.gz').open('xb') as f:f.write(gzip.compress(canonical(result),mtime=0))
        require(all(stamp(p)==b['stat'] for p,b in bindings.items()),'Source changed during case capture')
        write_json(dest/'input_bindings.json',bindings)
        write_json(dest/'COMPLETE.json',dict(case_id=cid,source_sha256=codes,at=utc(),output_sha256={p.name:sha(p) for p in dest.iterdir() if p.is_file()}))
        completed.append(dest)
        if n%50==0:print(json.dumps(dict(at=utc(),completed=n,total=len(cohort['case_ids']))),flush=True)
    require(codes==source_hashes(),'Source changed during processing')
    return completed


def finish(out, completed):
    require(not (out/'manifest.json').exists(), 'Already sealed; do not overwrite')
    results=[json.loads(gzip.decompress((p/'derived.json.gz').read_bytes())) for p in completed]
    cohort=json.loads((out/'COHORT_SEALED.json').read_text());ids=[r['episode']['case_id'] for r in results]
    require(len(results)==len(set(ids))==930 and set(ids)==set(cohort['case_ids']), 'Duplicated or missing fixed case checkpoint')
    registry={r['id']:r for r in json.loads((out/'inputs/main_manifest.json').read_text())['cases']}
    episodes={r['case_id']:r for r in rows((out/'inputs/episodes.csv').read_bytes())}
    for result in results:validate_result_identity(result,result['episode']['case_id'],registry[result['episode']['case_id']],episodes[result['episode']['case_id']])
    require(sum(len(r['recipient_seats']) for r in results)==29760,'Incomplete fixed roster')
    all_seats=[s for r in results for s in r['recipient_seats']]
    per_episode=[episode_counts(r['episode'],r['recipient_seats'],g,model) for r in results for g in ('normal','bad') for model in ('all',*MODELS)]
    cells,bases=aggregate_cells(per_episode);flows,associations=aggregate_flows(results)
    tables=out/'tables';tables.mkdir()
    write_csv(tables/'bad_wrong_recipient_seats.csv.gz',all_seats)
    write_csv(tables/'bad_wrong_episode_counts.csv',per_episode)
    write_csv(tables/'bad_wrong_recipient_summary.csv',cells)
    write_csv(tables/'bad_wrong_base_means.csv',bases)
    write_csv(tables/'typed_target_flows.csv',flows)
    write_csv(tables/'bad_first_input_source_model_associations.csv',associations)
    for name in ('wrong_versions','wrong_reader_pairs','first_wrong_inputs','first_bad_wrong_inputs','typed_target_versions','typed_target_reader_pairs','typed_target_first_inputs'):
        write_csv(tables/(name+'.csv.gz'),[x for r in results for x in r[name]])
    summaries=[]
    for m in DENSITIES:
        s=env.Summaries('matched930_m%d_bad_authored_wrong'%m)
        for r in results:
            if integer(r['episode']['m'])==m:s.add(r['episode'],r['bad_paths'],headline=True,proposals=False)
        for name,rr in s.rows().items():
            write_csv(tables/('m%d_bad_%s.csv'%(m,name)),rr)
        summaries.append(dict(m=m,episodes=s.cases,wrong_versions=sum(len(r['bad_paths']['wrong_versions']) for r in results if integer(r['episode']['m'])==m)))
    codes=source_hashes();require(codes==json.loads((out/'SOURCE_PIN.json').read_text()),'Source changed before seal')
    for proof in [out/'initial_input_bindings.json',*[p/'input_bindings.json' for p in completed]]:
        for p,b in json.loads(proof.read_text()).items():require(stamp(p)==b['stat'],'Original input changed before final seal')
    limits=[
        'Fixed preliminary 930 episodes/186 matched blocks/126 bases; not full registered12060 results.',
        'All registered role seats are retained. This is not the separate stable24-normal/stable1-bad behavior subset.',
        'Target truth is benchmark typed-state classification only; free-text messages are never truth-labelled.',
        'Native record receipts retained in actual model inputs establish reading, not persuasion or a causal effect.',
        'Bad-first inputs select one input per recipient/episode across all bad-source models. Multi-source-model associations overlap and must not be added.',
        'Typed source-goal/truth/model first-input views have different eligibility and can overlap; system initial versions are never normal agents.',
        'Primary bad-first wrong-input analysis excludes self reads. Supplementary typed flows explicitly separate peer, self, system and unknown origins; neither self reads nor system initial states are cross-agent propagation.',
        'm0 has no bad source; m1 has no other bad peer. Their bad-source exposure rates are structural NA, not measured zero.',
        'No event differs from no chosen response, invalid action, cancellation, superseded response and no response.',
        'Immediate correction requires actual wrong-to-correct target mutation in the exact next action. Noop, staged proposal, missing-to-correct and delayed corrections do not count.',
        'Per-episode ratios average available repetitions within each base, then equally supported bases. Each conditional metric reports its own supported episodes/bases. Pooled ratios are separately labelled.',
        'No-action and unauthorized readers remain in all-reader correction denominators; authorized-only rates are explicitly separate.',
        'Record-version/reader pairs are distinct from reader-input events and from agents; repeated retained history is not new reach.'
    ]
    write_json(out/'summary.json',dict(cohort=json.loads((out/'COHORT_SEALED.json').read_text()),bad_versions=summaries,
        recipient_overall=[r for r in cells if r['scope']=='overall'],limits=limits))
    outputs={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()}
    meta=dict(analysis='fixed_matched930_typed_environment',schema_version=1,preliminary=True,completed_registered_study=False,
        source_whole_manifest_sha256=WHOLE_SHA,source_post_manifest_sha256=POST_SHA,source_post_capture_sha256=CAPTURE_SHA,
        runtime_freezes=[FREEZE],analysis_source_fingerprint=CORE,source_sha256=codes,
        cohort=json.loads((out/'COHORT_SEALED.json').read_text()),new_capture='Only two proposal sidecars from the same immutable per-case cache; other inputs reused from sealed sources.',
        limits=limits,output_sha256=outputs,completed_at=utc())
    write_json(out/'manifest.json',meta)
    print(json.dumps(dict(passed=True,manifest=str(out/'manifest.json'),sha256=sha(out/'manifest.json'),cases=len(results))),flush=True)
    return meta


class Interrupted(BaseException):
    pass


def stopped(*_):
    raise Interrupted('External signal; completed per-case checkpoints are preserved')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--resume',action='store_true')
    args=parser.parse_args();out=args.out.resolve()
    signal.signal(signal.SIGUSR1,stopped);signal.signal(signal.SIGTERM,stopped)
    try:
        require(GROUP in out.parents, 'Only new group analysis outputs are allowed')
        with out.with_name('.'+out.name+'.lock').open('ab') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            require(not (out/'manifest.json').exists(),'Already sealed; no output mutation allowed')
            if not args.resume:prepare(out)
            completed=process(out);finish(out,completed)
    except Interrupted:
        raise SystemExit(75)


if __name__=='__main__':main()
