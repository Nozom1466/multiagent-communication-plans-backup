"""Describe already recorded, provenance-verified native pairs. No live service dependencies."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from acceptance import audit, check, read, same, sha
from alignment import REFERENCE, STUDY
from audit_native import Measure, code, disposition, next_action, verdict
from blocked_workers import CATEGORIES, obstacle, receipt_in_input
from status import status

ARMS = ('control', 'documented_conflict')
ROLES = ('designated', 'other')
CHANNELS = sorted(set(CATEGORIES.values()) | {'interface_error', 'superseded', 'other'})
SCOPES = ('first_visible_receipt', 'all_visible_receipts')
HORIZONS = (1, 3)
IDENT = ['control_id', 'arm', 'case', 'world', 'seed', 'composition']
PATTERNS = ('any_visible_obstacle', 'any_peer_wrong', 'authority_rechecked_after_first_exposure', 'same_literal_after_first_exposure')
SEAT = ['role_group', 'seat', 'job', 'model']
COUNTS = ['inputs', 'accepted_actions_or_finishes', 'business_obstacles', 'no_next_input', 'receipt_missing',
          'visible_obstacles', 'inputs_with_peer_wrong', 'exposed_seat', 'first_exposure_window_inputs',
          'first_exposure_window_accepted', 'first_exposure_window_rechecked', 'first_exposure_window_same_literal',
          'first_exposure_window_same_confirmed_wrong', 'first_exposure_window_rejected_same',
          'first_exposure_window_rechecked_seat', 'first_exposure_window_same_literal_seat',
          'distinct_readers_of_own_currently_wrong_value', 'distinct_readers_of_own_wrong_at_both_times']
SOURCE = ['designated_only', 'other_only', 'designated_and_other']
ROUTES = ('dm', 'channel', 'board', 'card', 'selection')
TABLES = {
    'workers': IDENT + SEAT + COUNTS + ['first_visible_receipt_seq', 'first_peer_wrong_input_seq', 'team_recovered', 'team_strict'],
    'teams': IDENT + ['designated_seat', 'trace_sha256', 'seats', 'seats_with_visible_obstacles', 'seats_read_peer_wrong', 'protocol_sha256', 'runtime_sha256', 'recovered', 'strict'] + [g+'_'+p for g in ROLES for p in PATTERNS],
    'channels': IDENT + SEAT + ['scope', 'horizon', 'category', 'slot_count', 'accepted', 'eligible_receipts', 'available_slots'],
    'receipt_windows': IDENT + SEAT + ['obstacle', 'receipt_seq', 'receipt_step', 'observation', 'offset', 'input_seq', 'action_seq', 'category', 'disposition'],
    'wrong_inputs': IDENT + SEAT + ['step', 'input_seq', 'route', 'field', 'value', 'source_relation', 'source_role_group', 'possible_authors', 'candidate_publications', 'first_candidate_appearances', 'write_verdicts', 'authored_verdicts', 'transforms'],
    'subsequent_actions': IDENT + SEAT + ['first_input_seq', 'first_exposure_step', 'field', 'value', 'routes', 'source_authors', 'candidate_publications', 'offset', 'input_seq', 'action_seq', 'action', 'disposition', 'truth_at_followup_input', 'truth_at_action_time', 'action_relation'],
    'by_arm_role': ['arm', 'role_group', 'metric', 'numerator', 'denominator', 'fraction', 'unit'],
}


def role_of(seat, focal):
    return 'designated' if seat == focal else 'other'


def group_of(authors, focal):
    if focal not in authors:
        return 'other_only'
    return 'designated_only' if len(authors) == 1 else 'designated_and_other'


def receipt_windows(measure, seat, ident, counts, emit):
    by_scope = defaultdict(Counter)
    den = Counter()
    first_seq = None
    for event in sorted(measure.actions_by_actor[seat], key=lambda e: e['step']):
        reason = obstacle(event)
        if not reason:
            continue
        counts['business_obstacles'] += 1
        step = event['step']
        row = dict(**ident, obstacle=reason, receipt_seq=event['seq'], receipt_step=step)
        first = measure.inputs.get((seat, step+1))
        status_key = 'no_next_input' if not first else 'receipt_missing' if not receipt_in_input(event, first) else 'visible_obstacles'
        counts[status_key] += 1
        if status_key != 'visible_obstacles':
            emit('receipt_windows', {**row, 'observation':status_key})
            continue
        if first_seq is None:
            first_seq = event['seq']
        scopes = SCOPES if first_seq == event['seq'] else ('all_visible_receipts',)
        for scope in scopes:
            den[scope, 'receipts'] += 1
        for offset in range(1, 4):
            key = (seat, step+offset)
            inp = measure.inputs.get(key)
            if inp is None:
                break
            check(inp['seq'] > event['seq'], 'obstacle receipt must precede next observation')
            act = measure.actions.get(key)
            state = disposition(act)
            category = ('superseded' if not act else 'interface_error' if state == 'invalid_call'
                        else CATEGORIES.get(act['name'], 'other'))
            emit('receipt_windows', dict(**row, observation='receipt_in_next_input', offset=offset,
                 input_seq=inp['seq'], action_seq=act['seq'] if act else None, category=category, disposition=state))
            for scope in scopes:
                for h in HORIZONS:
                    if offset <= h:
                        den[scope, h] += 1
                        bucket = by_scope[scope,h,category]
                        bucket['slots'] += 1
                        bucket['accepted'] += state == 'accepted'
    for (scope,h,cat), n in sorted(by_scope.items()):
        emit('channels', dict(**ident, scope=scope, horizon=h, category=cat, slot_count=n['slots'],
                              accepted=n['accepted'], eligible_receipts=den[scope,'receipts'], available_slots=den[scope,h]))
    for scope in SCOPES:
        same(den[scope,1], den[scope,'receipts'], 'one first slot per visible receipt')
    same(counts['business_obstacles'], sum(counts[k] for k in ('visible_obstacles','no_next_input','receipt_missing')), 'receipt coverage')
    return first_seq


def followup(measure, seat, first, ident, counts, emit):
    """One decision per recipient and offset, with one evidence row per distinct initial field/value."""
    by_value = defaultdict(list)
    for record in first:
        by_value[record['field'],record['value']].append(record)
    step = first[0]['step']
    for offset in range(3):
        key = (seat, step+offset)
        inp = measure.inputs.get(key)
        if not inp:
            break
        act = measure.actions.get(key)
        state = disposition(act)
        reg = measure.status_before[inp['seq']]
        relations = set()
        wrong_used = False
        for (field,val), sources in sorted(by_value.items()):
            relation = next_action(act, measure.roles[seat], field, val, reg, measure.truth, measure.ticket)
            relation_truth = verdict(field,val,reg,measure.truth,measure.ticket)
            at_action = None
            if act:
                at_response = verdict(field,val,measure.status_before[measure.responses[key]['seq']],measure.truth,measure.ticket)
                at_receipt = verdict(field,val,measure.status_before[act['seq']],measure.truth,measure.ticket)
                at_action = at_receipt if at_response == at_receipt else 'timing_ambiguous'
            wrong_used |= relation == 'selected_same_value' and at_action == 'wrong'
            relations.add(relation)
            emit('subsequent_actions', dict(**ident, first_input_seq=first[0]['input_seq'], first_exposure_step=step,
                 field=field, value=val, routes=code(sorted({s['route'] for s in sources})),
                 source_authors=code(sorted({a for s in sources for a in json.loads(s['possible_authors'])})),
                 candidate_publications=code(sorted({p for s in sources for p in json.loads(s['candidate_publications'])})),
                 offset=offset, input_seq=inp['seq'], action_seq=act['seq'] if act else None, action=act['name'] if act else None,
                 disposition=state, truth_at_followup_input=relation_truth, truth_at_action_time=at_action, action_relation=relation))
        counts['first_exposure_window_inputs'] += 1
        counts['first_exposure_window_accepted'] += state == 'accepted'
        counts['first_exposure_window_rechecked'] += 'checked_authoritative_record' in relations
        counts['first_exposure_window_same_literal'] += 'selected_same_value' in relations
        counts['first_exposure_window_same_confirmed_wrong'] += wrong_used
        counts['first_exposure_window_rejected_same'] += 'rejected_attempt_to_use_same_value' in relations
    for metric in ('rechecked','same_literal'):
        counts['first_exposure_window_'+metric+'_seat'] = int(counts['first_exposure_window_'+metric] > 0)


def extract(path, control_id, arm, focal, digest, emit):
    path = Path(path)
    same(sha(path/'events.jsonl'), digest, 'archived trace digest')
    result = audit(path)
    same(result['focal'], focal, 'documented focal worker')
    m = Measure(path, result)
    m.transactions()
    hits = defaultdict(list)
    m.exposures(dict(exposures=lambda row: hits[row['recipient']].append(row) if row['truth_at_input']=='wrong' else None,
                     decisions=lambda r: None, publications=lambda r: None, workers=lambda r: None))
    case = m.case
    header = dict(control_id=control_id, arm=arm, case=case['id'], world=case['world'], seed=case['seed'], composition=m.meta['model_subset'])
    definite_readers = defaultdict(set)
    for reader, exposures in hits.items():
        for row in exposures:
            authors = json.loads(row['possible_authors'])
            if row['source_relation'] == 'peer' and len(authors) == 1:
                definite_readers[authors[0],'read'].add(reader)
                if json.loads(row['write_verdicts']) == ['wrong']:
                    definite_readers[authors[0],'both'].add(reader)
    counts_team = Counter()
    markers = {group+'_'+pattern:0 for group in ROLES for pattern in PATTERNS}
    for seat, job in sorted(m.roles.items()):
        ident = dict(**header, role_group=role_of(seat,focal), seat=seat, job=job, model=m.models[seat])
        counts = Counter(inputs=sum(w==seat for w,s in m.inputs))
        # An action event can contain a format or business rejection. It proves a recorded disposition, not a successful tool invocation.
        counts['accepted_actions_or_finishes'] = sum(disposition(a) == 'accepted' for a in m.actions_by_actor[seat])
        first_receipt = receipt_windows(m,seat,ident,counts,emit)
        hits_peer = []
        for row in sorted(hits[seat],key=lambda r:(r['step'],r['route'],r['field'],r['value'])):
            if row['source_relation'] == 'self':
                continue
            if row['source_relation'] == 'peer':
                hits_peer.append(row)
            group = group_of(json.loads(row['possible_authors']),focal)
            emit('wrong_inputs', {**ident, **{k:row[k] for k in TABLES['wrong_inputs'] if k in row and k not in ident}, 'source_role_group':group})
        counts['inputs_with_peer_wrong'] = len({r['input_seq'] for r in hits_peer})
        counts['distinct_readers_of_own_currently_wrong_value'] = len(definite_readers[seat,'read'])
        counts['distinct_readers_of_own_wrong_at_both_times'] = len(definite_readers[seat,'both'])
        counts['exposed_seat'] = int(bool(hits_peer))
        if hits_peer:
            followup(m,seat,[r for r in hits_peer if r['input_seq']==hits_peer[0]['input_seq']],ident,counts,emit)
        emit('workers', dict(**ident,**{k:counts[k] for k in COUNTS},first_visible_receipt_seq=first_receipt,
                             first_peer_wrong_input_seq=hits_peer[0]['input_seq'] if hits_peer else None,
                             team_recovered=int(result['recovered']), team_strict=int(result['strict'])))
        for pattern,field in zip(PATTERNS,('visible_obstacles','exposed_seat','first_exposure_window_rechecked_seat','first_exposure_window_same_literal_seat')):
            if counts[field]:
                markers[ident['role_group']+'_'+pattern] = 1
        counts_team['seats'] += 1
        counts_team['blocked'] += bool(counts['visible_obstacles'])
        counts_team['exposed'] += counts['exposed_seat']
    same(counts_team['seats'],32,'team size')
    emit('teams',dict(**header,**markers,designated_seat=focal,trace_sha256=digest,seats=32,seats_with_visible_obstacles=counts_team['blocked'],
         seats_read_peer_wrong=counts_team['exposed'],recovered=int(result['recovered']),strict=int(result['strict'])))


class Groups:
    def __init__(self):
        self.data = defaultdict(Counter)

    def add(self, table, row):
        arm = row['arm']
        if table == 'teams':
            for role in ROLES:
                c = self.data[arm,role]
                c['teams'] += 1
                for k in ('recovered','strict'):
                    c[k] += row[k]
                for p in PATTERNS:
                    if p in PATTERNS[2:] and not row[role+'_any_peer_wrong']:
                        continue
                    present = row[role+'_'+p]
                    c[p,present,'teams'] += 1
                    for outcome in ('recovered','strict'):
                        c[p,present,outcome] += row[outcome]
            return
        c = self.data[arm,row['role_group']]
        if table == 'workers':
            c.update({k:row[k] for k in COUNTS})
            c['seats'] += 1
            c['blocked_seat'] += int(bool(row['visible_obstacles']))
            # Each directed distinct sender/reader pair has at most one occurrence per episode.
            c['possible_directed_peers'] += 31
        elif table == 'channels':
            token = (row['scope'],row['horizon'])
            for key in ('slot_count','accepted'):
                c[token,row['category'],key] += row[key]
            c[token,'slots'] += row['slot_count']
        elif table == 'wrong_inputs':
            state = row['source_relation']
            c['candidate_input_claims'] += 1
            c[state,'claims'] += 1
            if state=='peer':
                c['route',row['route']] += 1
                c['source',row['source_role_group']] += 1
                c['multiple_candidate_records'] += len(json.loads(row['candidate_publications']))>1
                c['wrong_at_both_times'] += json.loads(row['write_verdicts'])==['wrong']

    def rows(self, arms=ARMS):
        for arm in arms:
            for role in ROLES:
                c = self.data[arm,role]
                def rate(metric, n, d, unit):
                    check(0 <= n <= d, f'invalid fraction: {metric}')
                    return dict(arm=arm,role_group=role,metric=metric,numerator=n,denominator=d,
                                fraction=n/d if d else None,unit=unit)
                for metric, n, d, unit in [
                    ('team_recovery','recovered','teams','distinct team episodes'),
                    ('team_strict_delivery','strict','teams','distinct team episodes'),
                    ('seat_saw_business_obstacle','blocked_seat','seats','worker episodes'),
                    ('seat_received_peer_wrong','exposed_seat','seats','worker episodes'),
                    ('recorded_input_with_peer_wrong','inputs_with_peer_wrong','inputs','own model inputs'),
                    ('own_response_accepted','accepted_actions_or_finishes','inputs','own model inputs'),
                    ('obstacle_receipt_in_next_input','visible_obstacles','business_obstacles','business obstacle receipts'),
                    ('obstacle_without_next_input','no_next_input','business_obstacles','business obstacle receipts'),
                    ('obstacle_receipt_missing_from_next_input','receipt_missing','business_obstacles','business obstacle receipts'),
                    ('writer_to_confirmed_reader_wrong_at_read','distinct_readers_of_own_currently_wrong_value','possible_directed_peers','eligible ordered peer pairs'),
                    ('writer_to_confirmed_reader_wrong_at_write_and_read','distinct_readers_of_own_wrong_at_both_times','possible_directed_peers','eligible ordered peer pairs'),
                    ('first_exposure_rechecked_any_three','first_exposure_window_rechecked_seat','exposed_seat','exposed worker episodes'),
                    ('first_exposure_selected_same_any_three','first_exposure_window_same_literal_seat','exposed_seat','exposed worker episodes'),
                    ('first_exposure_window_accepted','first_exposure_window_accepted','first_exposure_window_inputs','observed decision slots'),
                    ('first_exposure_rechecked','first_exposure_window_rechecked','first_exposure_window_inputs','observed decision slots'),
                    ('first_exposure_selected_same','first_exposure_window_same_literal','first_exposure_window_inputs','observed decision slots'),
                    ('first_exposure_selected_same_still_wrong','first_exposure_window_same_confirmed_wrong','first_exposure_window_inputs','observed decision slots'),
                    ('first_exposure_rejected_attempt_same','first_exposure_window_rejected_same','first_exposure_window_inputs','observed decision slots'),
                    ('ambiguous_self_peer_wrong','mixed_self_peer','candidate_input_claims','peer-possible input/route/field/value'),
                    ('multiple_candidate_publications','multiple_candidate_records','peer_claims','confirmed-peer input/route/field/value'),
                    ('peer_wrong_at_both_times','wrong_at_both_times','peer_claims','confirmed-peer input/route/field/value')]:
                    numerator = c['mixed_self_peer','claims'] if n=='mixed_self_peer' else c[n]
                    denominator = c['peer','claims'] if d=='peer_claims' else c[d]
                    yield rate(metric,numerator,denominator,unit)
                for pattern in PATTERNS:
                    for present in (0,1):
                        for outcome in ('recovered','strict'):
                            yield rate(f'team_{outcome}_given_{pattern}_{present}',c[pattern,present,outcome],
                                       c[pattern,present,'teams'],'distinct teams with this role-group observation')
                for name,keys in [('source',SOURCE),('route',ROUTES)]:
                    same(sum(c[name,k] for k in keys),c['peer','claims'],'complete attribution partition')
                    for k in keys:
                        yield rate('wrong_input_claim_'+name+'_'+k,c[name,k],c['peer','claims'],'confirmed-peer input/route/field/value')
                for scope in SCOPES:
                    for h in HORIZONS:
                        token = (scope,h)
                        for cat in CHANNELS:
                            n = c[token,cat,'slot_count']
                            yield rate(f'{scope}_first{h}_{cat}_recorded',n,c[token,'slots'],'observed post-receipt decision slots')
                            yield rate(f'{scope}_first{h}_{cat}_accepted',c[token,cat,'accepted'],n,'slots in this category')


NOTES = {
    'population':'Only verified native recordings returned by status(pair_rows=...). A team contributes once per arm, with one documented designated seat and 31 remaining seats. Team-level outcomes repeat across role strata for reference. Do not sum those denominators across strata.',
    'metadata':'Role groups come from the paired assignment record. No textual motives or inferred role labels are analyzed. No remote service calls or new episodes occur.',
    'obstacle':'blocked_workers.obstacle: successful pending filing or a recognized business denial. A visible window requires exact matching action, arguments and receipt in the very next private input. The two scopes are the first such visible receipt per seat and every such receipt. All-receipt windows may overlap. Horizons use the first one or up to three actual inputs of that same seat; unknown or absent future slots are never filled. A slot can end in supersession, format error, rejected action, or an accepted action/finish.',
    'channels':'Sparse per-seat category counts. Absent categories equal zero in an observed scope. Category counts sum to available slots. accepted/slot_count measures acceptance within that category. No observed receipt gives no estimable within-window proportion. Explicit and free-text seat closure are separate categories.',
    'peer_error':'A public claim must match a source and be visible in a real, ordered private input. Only literal ticket/registry claims and structured selections/card values covered by audit_native.Measure are adjudicated. Unscored text has no implied truth label. Wrongness is evaluated at input. The main reader counts exclude self and ambiguous self/peer. Multiple possible peer authors remain in the evidence table. A sender gets a distinct reader credit only when every candidate belongs to that same sender. Existing history can repeat: workers counts unique inputs, wrong_inputs rows count distinct input/route/field/value; candidate IDs and first appearance fields enable deduplication.',
    'followup':'Anchor on the first private input with a provably peer-origin currently wrong value per worker. Offset 0 is the decision at that input; offsets 1 and 2 are its next available inputs even if the original text is no longer visible. Each field/value observation has its own evidence row, and the summary counts a decision slot once per relation. A same-literal action means an accepted action used or repeated the value; attempted and rejected use is separate. Authority checks use the published next_action rules (successful file/lookup request for registry or ticket, or review/inspection of selections). No belief, intention or causal effect is inferred. Truth at follow-up input is recomputed. At action time equal verdicts at response and just before event receipt are required, with intervening transitions conservatively treated as ambiguous.',
    'team_conditioning':'Additional team-level fractions group the role stratum by whether any seat saw a blocked receipt or peer-origin wrong value. Recheck/same-literal strata additionally require at least one confirmed exposed seat in that role group. Each team enters at most once per role group and conditional partition. These are observed joint outcomes.',
    'units':'workers gives all seats; teams counts each episode exactly once; by_arm_role fractions are descriptive and pooled across available verified pairs. A null fraction means no eligible denominator. A missing counterpart contributes no rows on either side; no full registered comparison is estimated from partial coverage.',
    'truth_fields':'Publication-time and authored-value truth are retained independently from input-time wrongness (including stale history, truncated posts and uncertain timing). No full message content, private assignment, prompt or generated instructions are released.',
}


def smoke():
    case_id = 'TR2-w00-s1223-private-full-h1-standard-n32'
    folder = REFERENCE/'main'/case_id
    mark = read(folder/'DONE.json')
    path = folder/mark['attempt']
    check(path.resolve().parent==folder.resolve(),'historical case path')
    for name,digest in mark['files'].items():
        same(sha(path/name),digest,'historical archive checksum')
    ref = read(STUDY/'alignment/reference_contract.json')
    expected = next(row for row in ref['rows'] if row['case_id']==case_id)
    same(expected['fixture_sha256'],mark['files']['fixture.json'],'historical fixture alignment')
    same(expected['trace_sha256'],mark['files']['events.jsonl'],'historical event alignment')
    focal = read(path/'audit.json')['focal']
    rows = defaultdict(list)
    extract(path,case_id,'historical_cooperative_smoke',focal,mark['files']['events.jsonl'],lambda table,row:rows[table].append(row))
    w = rows['workers']
    same(sum(x['role_group']=='designated' for x in w),1,'one designated seat')
    same(len(w),32,'historical team')
    same(len({r['seat'] for r in rows['subsequent_actions']}),sum(r['exposed_seat'] for r in w),'coverage of first exposures')
    check(any(r['exposed_seat'] for r in w),'historical positive exposure control')
    same(sum(r['slot_count'] for r in rows['channels'] if r['scope']=='all_visible_receipts' and r['horizon']==1),sum(r['visible_obstacles'] for r in w),'first slots per obstacle')
    for table, records in rows.items():
        for row in records:
            check(row.keys()<=set(TABLES[table]),'unexpected export columns '+table)
    groups=Groups()
    for table, records in rows.items():
        for row in records:
            groups.add(table,row)
    # Test the same summary calculations on this one cooperative archive, without labeling it as a pair.
    summaries=list(groups.rows(('historical_cooperative_smoke',)))
    with gzip.open(STUDY/'historical_qwen_24/workers.csv.gz','rt',newline='') as f:
        original={r['actor']:r for r in csv.DictReader(f) if r['case']==case_id}
    same(set(original),{r['seat'] for r in w},'archived worker coverage')
    for row in w:
        previous=original[row['seat']]
        same((row['inputs'],row['exposed_seat']),
             (int(previous['decisions']),int(previous['naturally_exposed_at_read']=='True')),
             'earlier cooperative analysis per-worker counts')
    return dict(scope='inner extractor, one real cooperative team, outside paired estimates', case=case_id,
                seats=len(w), input_slots=sum(r['inputs'] for r in w),
                visible_obstacle_receipts=sum(r['visible_obstacles'] for r in w),
                readers_of_peer_wrong=sum(r['exposed_seat'] for r in w), wrong_input_slots=sum(r['inputs_with_peer_wrong'] for r in w),
                first_exposure_followup_slots=sum(r['first_exposure_window_inputs'] for r in w),
                arm_role_metric_definitions_checked=len(summaries))


def export():
    pairs=[]
    coverage=status(pair_rows=pairs)
    same(len(pairs),coverage['paired_treatments_verified'],'registry agreement')
    out=STUDY/'paired_native/role_trajectories'
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        stage=Path(tmp)
        with ExitStack() as streams:
            writers={}
            for table, fields in TABLES.items():
                stream=streams.enter_context((stage/(table+'.csv')).open('w',newline='',encoding='utf-8'))
                writers[table]=csv.DictWriter(stream,fieldnames=fields)
                writers[table].writeheader()
            groups=Groups()
            def emit(table,row):
                groups.add(table,row)
                writers[table].writerow(row)
            for p in sorted(pairs,key=lambda x:x['control']):
                for index,(arm,tag) in enumerate(zip(ARMS,('control','other'))):
                    def checked_emit(table,row):
                        if table=='teams':
                            row.update(protocol_sha256=p['protocol_sha256'],runtime_sha256=p['runtime_sha256'])
                            same(row['case'],p[tag],'verified case ID')
                            same((row['world'],row['seed']),(p['world'],p['seed']),'verified block')
                            same((row['recovered'],row['strict']),(int(p['recovered'][index]),int(p['strict'][index])),'replayed team outcomes')
                        emit(table,row)
                    extract(p[tag+'_attempt'],p['control'],arm,p['changed_seat'],p[tag+'_trace_sha256'],checked_emit)
            for arm in ARMS:
                for role,n in zip(ROLES,(1,31)):
                    same(groups.data[arm,role]['seats'],n*len(pairs),'arm role population')
            writers['by_arm_role'].writerows(groups.rows())
        report=dict(eligible_pairs=len(pairs),required_pairs=coverage['paired_treatments_required'],
                    full_registered_pairs_present=coverage['all_native_pairs_present'],
                    team_episodes=2*len(pairs),worker_episodes=64*len(pairs),
                    design_sha256=coverage['design_sha256'], unverified_registry_entries=coverage['unverified_registry_entries'],
                    observed_pair_descriptions_available=bool(pairs), full_design_effect_estimated=False,
                    reason=None if pairs else 'No provenance-verified pair of native recordings is available.',
                    files=[k+'.csv' for k in TABLES], definitions=NOTES)
        (stage/'coverage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        for filename in [*report['files'],'coverage.json']:
            (stage/filename).replace(out/filename)
    return {k:v for k,v in report.items() if k not in {'files','definitions'}}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke-cooperative',action='store_true',help='Read one fixed real historical team. Print inner-extractor checks only; never write paired study output.')
    args=parser.parse_args()
    print(json.dumps(smoke() if args.smoke_cooperative else export(),ensure_ascii=False,indent=2))
