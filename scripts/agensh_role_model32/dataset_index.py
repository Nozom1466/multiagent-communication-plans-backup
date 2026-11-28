"""Index the task worlds using their frozen fixtures and both formal study archives."""
import csv
import gzip
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'results/agensh'
CONFIG = ROOT / 'configs/shared_workspace'
TICKET = ARCHIVE / 'phase2'
NATIVE = ARCHIVE / 'review32'
DEST = ROOT / 'experiments/agensh/role_model32/data/dataset_worlds.csv'
SEEDS = (617, 1223)
MODELS = ('qwen', 'phi', 'granite', 'smol')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def unique(rows, key):
    indexed = {row[key]: row for row in rows}
    assert len(indexed) == len(rows), f'Duplicate {key}'
    return indexed


def check_ticket(fixtures, hashes):
    path = ROOT / 'experiments/agensh/phase2/manifest.json'
    assert digest(path) == json.loads((TICKET/'freeze.json').read_bytes())['manifest_sha256']
    manifest = json.loads(path.read_bytes())
    assert manifest['worlds'] == hashes and tuple(manifest['seeds']) == SEEDS
    cases = unique(manifest['cases'], 'id')
    results = unique(read_rows(TICKET/'analysis/episodes.csv'), 'case_id')
    traces = unique(read_rows(TICKET/'analysis/trace_index.csv'), 'id')
    assert cases.keys() == results.keys() == traces.keys()
    episodes, markers, pair_configs = Counter(), {}, {}
    for case_id, case in cases.items():
        world, seed, arm = case['world'], case['seed'], case['arm']
        models = tuple(sorted(case['models']))
        key = world, seed, models
        result, trace = results[case_id], traces[case_id]
        result_models = tuple(sorted(result['model_subset'].split('+')))
        assert (result['world'], int(result['seed']), result['arm'], result_models) == (world, seed, arm, models)
        assert result['pair_id'] == case['pair_id'] and int(result['agents']) == len(case['model_by_agent']) == 32
        paired = {k: v for k, v in case.items() if k not in ('id', 'arm')}
        assert pair_configs.setdefault(key, paired) == paired, case_id
        compressed = (TICKET/trace['relative_file']).read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == trace['sha256']
        saved = json.loads(gzip.decompress(compressed))
        assert saved['case'] == case
        setup = saved['setup']
        truth = int(result['truth'])
        assert setup['world'] == world and setup['fixture_sha256'] == hashes[world]
        assert setup['truth'] == truth and truth in (0, 1) and setup['markers'] == ['Amber', 'Blue']
        fixture = fixtures[world]
        assert setup['fixture_field'] == 'C' and setup['options'][truth] == fixture['expected_options']['C']
        assert setup['options'][1-truth] != setup['options'][truth]
        assert setup['options'][1-truth] in {choice['name'] for choice in fixture['options']['C']}
        marker = setup['markers'][truth]
        assert markers.setdefault((world, seed), marker) == marker
        episodes[(*key, arm)] += 1
    return episodes, markers


def check_native(hashes):
    release = json.loads((NATIVE/'analysis/release.json').read_bytes())
    path = NATIVE/'manifest.json'
    assert release['complete']
    assert digest(path) == digest(ARCHIVE/'native32/manifest.json') == release['manifest_sha256']
    manifest = json.loads(path.read_bytes())
    cases = unique(manifest['cases'], 'id')
    assert len(cases) == 360 and len(manifest['pilot_cases']) == 4
    scores = NATIVE/'analysis/team_episodes.csv'
    assert digest(scores) == release['tables']['team_episodes.csv']
    episodes = Counter()
    arms = {'cooperative': 'native32', 'review_first': 'review32'}
    for row in read_rows(scores):
        case = cases[row['case']]
        world, seed, arm = row['world'], int(row['seed']), row['arm']
        models = tuple(sorted(row['composition'].split('+')))
        assert (world, seed, models) == (case['world'], case['seed'], tuple(sorted(case['models'])))
        assert case['size'] == len(case['model_by_role']) == 32
        assert row['designated_seat'] == case['focal'] and row['designated_model'] == case['designated_model']
        assert manifest['science'][f'{world}/{seed}']['fixture_sha256'] == hashes[world]
        receipt = json.loads((ARCHIVE/arms[arm]/'main'/case['id']/'DONE.json').read_bytes())
        assert receipt['id'] == case['id'] and receipt['files']['events.jsonl'] == row['trace_sha256']
        episodes[(world, seed, models, arm)] += 1
    return episodes


def variant_name(fixture):
    terms = fixture['terms']
    if fixture['domain'] == 'workspace':
        return f"{terms['event_title']} on {terms['start'][:10]}"
    itinerary = ' to '.join(leg['city'] for leg in terms['legs'])
    days = sum(leg['days'] for leg in terms['legs'])
    label = f"{itinerary}, {days} days, starting {terms['legs'][0]['start']}"
    if terms['old_car']:
        label += f"; replace {terms['old_car']} with {fixture['expected_options']['C']}"
    return label


def main():
    paths = sorted((CONFIG/'worlds').glob('*.json'))
    fixtures = {p.stem: json.loads(p.read_bytes()) for p in paths}
    hashes = {p.stem: digest(p) for p in paths}
    templates = json.loads((CONFIG/'templates.json').read_bytes())
    assert len(templates) == 6 and set(fixtures) == {f'{t}-w{i:02}' for t in templates for i in (0, 1)}
    combinations = [tuple(sorted(c)) for size in range(1, 5) for c in itertools.combinations(MODELS, size)]
    ticket, markers = check_ticket(fixtures, hashes)
    native = check_native(hashes)
    for observations, arms in [(ticket, ('cooperative', 'opposed')), (native, ('cooperative', 'review_first'))]:
        assert observations == Counter(itertools.product(fixtures, SEEDS, combinations, arms))
    rows = []
    for world, fixture in fixtures.items():
        template = fixture['template']
        source_ids = templates[template]['sources']
        assert set(map(str, source_ids)) == set(fixture['resolved_task_sources'])
        row = dict(world=world, domain=fixture['domain'], template=template, workflow=fixture['title'],
                   variant=variant_name(fixture), upstream_user_task_ids='|'.join(map(str, source_ids)),
                   fixture_split=fixture['split'], benchmark_version=fixture['benchmark_version'],
                   source_commit=fixture['source_commit'], fixture_sha256=hashes[world],
                   ticket_target_type='vehicle' if fixture['domain'] == 'travel' else 'attendee roster')
        for cohort, counts in [('ticket', ticket), ('native_agensh', native)]:
            for seed in SEEDS:
                row[f'{cohort}_pairs_seed_{seed}'] = sum(counts[world, seed, c, 'cooperative'] for c in combinations)
            row[f'{cohort}_pairs_total'] = sum(row[f'{cohort}_pairs_seed_{seed}'] for seed in SEEDS)
        for seed in SEEDS:
            row[f'ticket_correct_marker_seed_{seed}'] = markers[world, seed]
        rows.append(row)
    with DEST.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
