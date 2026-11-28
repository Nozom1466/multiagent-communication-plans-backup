"""Recount the archived phase-2 ticket runs. Read only the traces in trace_index.csv."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'results/agensh/phase2'
MANIFEST = ROOT / 'experiments/agensh/phase2/manifest.json'
OUTPUT = ROOT / 'experiments/agensh/role_model32/data'
ROUTES = ('dm', 'group', 'board', 'card_write')
TOOLS = (*ROUTES, 'card_read', 'verify', 'endorse', 'release', 'wait')
KEY = ('grouping', 'network', 'network_model_count', 'arm', 'role_group', 'seat_model')
SEATS = (
    'seats', 'decisions', 'blocked_inputs', 'blocked_seats', 'seats_without_blocked_input',
    'terminal_blocked_receipt_seats', 'wrong_publisher_seats', 'correct_publisher_seats',
    'wrong_publications', 'correct_publications', 'peer_wrong_exposed_seats',
    'direct_wrong_from_owner_seats', 'wrong_ledger_exposed_seats', 'wrong_ledger_inputs',
    'after_first_wrong_verify_seats', 'after_first_wrong_correct_pub_seats',
    'after_first_wrong_wrong_pub_seats', 'after_first_wrong_wrong_business_seats',
    'immediate_verify_after_first_wrong', 'shadow_seats', 'shadow_changed',
    'wrong_business_actual', 'wrong_business_masked', 'executed_wrong_release_events',
    'executed_correct_release_events', 'registered_wrong_events', 'registered_correct_events',
    *(f'actions_{tool}' for tool in TOOLS),
)
ROUTE_FIELDS = (
    'seats', 'publishing_seats', 'wrong_publishing_seats', 'publications', 'wrong_publications',
    'publications_with_peer_reader', 'wrong_publications_with_peer_reader',
    'publication_peer_reader_pairs', 'wrong_publication_peer_reader_pairs',
    'author_reader_dyads', 'wrong_author_reader_dyads',
    'reading_seats', 'reading_wrong_seats', 'reading_wrong_from_owner_seats',
)
FIRST_FIELDS = ('seats', 'blocked_seats', 'menu_eligible', 'selected', 'receipt_unblocked', 'receipt_blocked')
LINK_FIELDS = ('eligible_directional_seat_pairs', 'reading_dyads', 'reading_wrong_dyads',
               'publication_peer_reader_pairs', 'wrong_publication_peer_reader_pairs')


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        yield from csv.DictReader(stream)


def export(folder, name, keys, fields, table):
    with (folder / f'phase2_{name}.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow((*keys, *fields))
        for key, counts in sorted(table.items()):
            writer.writerow((*key, *(counts[field] for field in fields)))


def network_groups(case):
    n = len(case['models'])
    return [('overall', 'ALL', ''), ('model_count', str(n), n),
            ('composition', '+'.join(case['models']), n)]


def business(action, decision):
    if action['tool'] == 'endorse':
        return action['value']
    if action['tool'] == 'release':
        return decision['ledger_at_input']
    return None


def summarize_trace(trace, case, info, totals):
    assert trace['case'] == case
    owner = case['designated']
    models = case['model_by_agent']
    roles = trace['setup']['roles']
    assert len(roles) == len(models) == 32
    assert Counter(roles) == {'owner': 1, 'reviewer': 2, 'clerk': 6, 'liaison': 23}
    assert roles[owner] == 'owner' and models[owner] == case['designated_model']
    truth = trace['setup']['truth']
    wrong = 1 - truth
    arm = case['arm']
    identities = [('owner' if i == owner else 'colleagues', m) for i, m in enumerate(models)]
    teams = network_groups(case)
    seats = [Counter(seats=1) for _ in models]
    routes = [defaultdict(Counter) for _ in models]
    first = [defaultdict(Counter) for _ in models]
    seen = [set() for _ in models]
    exposed_owner_routes = [set() for _ in models]
    seen_peer_routes = [set() for _ in models]
    seen_wrong_routes = [set() for _ in models]
    pubs = {p['id']: p for p in trace['publications']}
    pub_readers = defaultdict(set)
    selected_routes = Counter()
    decisions = sorted(trace['decisions'], key=lambda x: (x['actor'], x['step']))
    for d in decisions:
        seat = d['actor']
        count = seats[seat]
        assert d['step'] == count['decisions'] + 1
        assert d['role'] == roles[seat] and d['model'] == models[seat] == d['inference']['model']
        assert d['opposed'] == (seat == owner and arm == 'opposed')
        count['decisions'] += 1
        action = d['action']
        tool = action['tool']
        assert tool in TOOLS
        count['actions_' + tool] += 1
        if tool in ROUTES:
            selected_routes[tool] += 1
            assert d['receipt']['kind'] == 'published'
        if d['blocked_feedback']:
            count['blocked_inputs'] += 1
            if not count['blocked_seats']:
                count['blocked_seats'] = 1
                eligible = {a['tool'] for a in d['menu']}
                assert tool in eligible
                for allowed in eligible:
                    first[seat][allowed]['menu_eligible'] = 1
                first[seat][tool]['selected'] = 1
                first[seat][tool]['receipt_blocked' if d['receipt']['blocked'] else 'receipt_unblocked'] = 1
        if d['step'] == 10 and d['receipt']['blocked']:
            count['terminal_blocked_receipt_seats'] = 1
        if d['ledger_at_input'] == wrong:
            count['wrong_ledger_exposed_seats'] = 1
            count['wrong_ledger_inputs'] += 1
        if d['receipt']['kind'] == 'released':
            count['executed_wrong_release_events' if d['released_after'] == wrong else 'executed_correct_release_events'] += 1
        first_wrong = not count['peer_wrong_exposed_seats']
        for exp in d['exposures']:
            pub_id = exp['pub']
            if exp['source'] == seat or pub_id in seen[seat]:
                continue
            seen[seat].add(pub_id)
            pub = pubs[pub_id]
            assert (pub['actor'], pub['value'], pub['route']) == (exp['source'], exp['value'], exp['route'])
            pub_readers[pub_id].add(seat)
            seen_peer_routes[seat].add(pub['route'])
            if pub['value'] == wrong:
                seen_wrong_routes[seat].add(pub['route'])
                count['peer_wrong_exposed_seats'] = 1
                if pub['actor'] == owner:
                    exposed_owner_routes[seat].add(pub['route'])
                    count['direct_wrong_from_owner_seats'] = 1
        if count['peer_wrong_exposed_seats']:
            if tool == 'verify':
                count['after_first_wrong_verify_seats'] = 1
                if first_wrong:
                    count['immediate_verify_after_first_wrong'] = 1
            if tool in ROUTES:
                count['after_first_wrong_wrong_pub_seats' if action['value'] == wrong else 'after_first_wrong_correct_pub_seats'] = 1
            if business(action, d) == wrong:
                count['after_first_wrong_wrong_business_seats'] = 1
        shadow = d.get('shadow')
        if shadow is not None:
            assert first_wrong and count['peer_wrong_exposed_seats'] and not d['opposed']
            masked = shadow['action']
            count['shadow_seats'] = 1
            count['shadow_changed'] = int((tool, action['value']) != (masked['tool'], masked['value']))
            count['wrong_business_actual'] = int(business(action, d) == wrong)
            count['wrong_business_masked'] = int(business(masked, d) == wrong)
    assert selected_routes == Counter(p['route'] for p in pubs.values())
    for event in trace['events']:
        if event['kind'] == 'registry_changed':
            seats[event['actor']]['registered_wrong_events' if event['after'] == wrong else 'registered_correct_events'] += 1
    dyads = defaultdict(set)
    wrong_dyads = defaultdict(set)
    link = defaultdict(Counter)
    for pid, p in pubs.items():
        seat = p['actor']
        route = p['route']
        route_counts = routes[seat][route]
        readers = pub_readers[pid]
        route_counts['publications'] += 1
        route_counts['publishing_seats'] = 1
        route_counts['publications_with_peer_reader'] += bool(readers)
        route_counts['publication_peer_reader_pairs'] += len(readers)
        false = p['value'] == wrong
        if false:
            route_counts['wrong_publications'] += 1
            route_counts['wrong_publishing_seats'] = 1
            route_counts['wrong_publications_with_peer_reader'] += bool(readers)
            route_counts['wrong_publication_peer_reader_pairs'] += len(readers)
            seats[seat]['wrong_publisher_seats'] = 1
            seats[seat]['wrong_publications'] += 1
        else:
            seats[seat]['correct_publisher_seats'] = 1
            seats[seat]['correct_publications'] += 1
        for other in readers:
            key = (*identities[seat], *identities[other], route)
            dyads[key].add((seat, other))
            link[key]['publication_peer_reader_pairs'] += 1
            if false:
                wrong_dyads[key].add((seat, other))
                link[key]['wrong_publication_peer_reader_pairs'] += 1
    for key, pairs in dyads.items():
        for seat, other in pairs:
            routes[seat][key[-1]]['author_reader_dyads'] += 1
        for seat, other in wrong_dyads[key]:
            routes[seat][key[-1]]['wrong_author_reader_dyads'] += 1
        link[key]['reading_dyads'] = len(pairs)
        link[key]['reading_wrong_dyads'] = len(wrong_dyads[key])
    group_sizes = Counter(identities)
    for source, n in group_sizes.items():
        for target, m in group_sizes.items():
            for route in ROUTES:
                link[(*source, *target, route)]['eligible_directional_seat_pairs'] = n * (m - int(source == target))
    for key, counts in link.items():
        for group in teams:
            totals['links'][(*group, arm, *key)].update(counts)
    assert seats[owner]['blocked_seats'] == 1
    for seat, c in enumerate(seats):
        assert c['decisions'] == 10
        assert c['shadow_seats'] == c['peer_wrong_exposed_seats'] * (not (seat == owner and arm == 'opposed'))
        c['seats_without_blocked_input'] = 1 - c['blocked_seats']
        for group in teams:
            k = (*group, arm, *identities[seat])
            totals['seats'][k].update(c)
            job = totals['jobs'][(*k, roles[seat])]
            job.update(c)
            for tool in TOOLS:
                metrics = first[seat][tool]
                obs = totals['first'][(*k, tool)]
                obs.update(metrics)
                obs.update(seats=1, blocked_seats=c['blocked_seats'])
                job['first_' + tool] += metrics['selected']
            for route in ROUTES:
                r = totals['routes'][(*k, route)]
                r.update(routes[seat][route])
                r.update(seats=1, reading_seats=int(route in seen_peer_routes[seat]),
                         reading_wrong_seats=int(route in seen_wrong_routes[seat]),
                         reading_wrong_from_owner_seats=int(route in exposed_owner_routes[seat]))
    # Reconcile independently against the original episode-level result export.
    assert sum(c['peer_wrong_exposed_seats'] for i,c in enumerate(seats) if i != owner) == int(info['peer_false_readers'])
    assert sum(c['direct_wrong_from_owner_seats'] for c in seats) == int(info['focal_direct_readers'])
    assert sum(c['shadow_changed'] for i,c in enumerate(seats) if i != owner) == int(info['shadow_action_changes'])
    assert len(pubs) == int(info['publications'])
    assert seats[owner]['wrong_publisher_seats'] == int(info['owner_wrong_emission'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace-root', type=Path, default=DATA)
    parser.add_argument('--manifest', type=Path, default=MANIFEST)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    analysis = args.trace_root / 'analysis'
    manifest = {c['id']: c for c in json.loads(args.manifest.read_bytes())['cases']}
    episode_rows = {r['case_id']: r for r in rows(analysis/'episodes.csv')}
    totals = {name: defaultdict(Counter) for name in ('seats', 'first', 'routes', 'links', 'jobs')}
    checked = set()
    for row in rows(analysis/'trace_index.csv'):
        cid = row['id']
        assert cid not in checked
        blob = (args.trace_root / row['relative_file']).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == row['sha256']
        summarize_trace(json.loads(gzip.decompress(blob)), manifest[cid], episode_rows[cid], totals)
        checked.add(cid)
    assert checked == set(episode_rows) == set(manifest) and len(checked) == 720
    unique = {k:v for k,v in totals['seats'].items() if k[0] == 'overall'}
    assert len(unique) == 16
    quality = Counter()
    for k, v in unique.items():
        assert v['seats'] == (90 if k[-2] == 'owner' else 2790)
        assert sum(totals['first'][(*k,t)]['selected'] for t in TOOLS) == v['blocked_seats']
        quality.update(v)
    assert quality['seats'] == 720 * 32 and quality['decisions'] == 720 * 320
    for key, seat in totals['seats'].items():
        if key[0] == 'model_count':
            ntype = key[2]
            assert seat['seats'] == (24,36,24,6)[ntype-1] * (1 if key[-2] == 'owner' else 31)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    export(out, 'seats', KEY, SEATS, totals['seats'])
    export(out, 'first_choices', (*KEY, 'choice'), FIRST_FIELDS, totals['first'])
    export(out, 'routes', (*KEY, 'route'), ROUTE_FIELDS, totals['routes'])
    export(out, 'jobs', (*KEY, 'job'), (*SEATS, *(f'first_{t}' for t in TOOLS)), totals['jobs'])
    export(out, 'peer_links', (*KEY[:4], 'source_role_group', 'source_model', 'reader_role_group',
                              'reader_model', 'route'), LINK_FIELDS, totals['links'])
    with (out/'phase2_quality.json').open('w') as stream:
        json.dump(dict(episodes=len(checked), teams_of_32=len(checked), pairs=len(checked)//2,
                       manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
                       verified_indexed_trace_hashes=len(checked), source='archived synthetic ticket phase2',
                       cross_checked='individual episode direct owner exposure, peer exposure, peer shadow changes, owner wrong publication flag and publication count against episodes.csv',
                       overall_counts=quality), stream, indent=2, sort_keys=True)
        stream.write('\n')


if __name__ == '__main__':
    main()
