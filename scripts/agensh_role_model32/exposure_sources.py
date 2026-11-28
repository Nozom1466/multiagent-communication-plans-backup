"""Identify the published markers in each ordinary coworker's first wrong peer input.

The three author-family categories within a cell partition first exposures. The author-role
columns further partition each category. Denominators count distinct seats per episode.
"""
import csv
import json
from collections import Counter

from paper_tables import ARMS, DEST, MODELS, OLD, ROOT, read


def build():
    manifest = json.loads((ROOT / 'experiments/agensh/phase2/manifest.json').read_text())
    cases = {case['id']: case for case in manifest['cases']}
    wrong_authors = {
        (r['case_id'], int(r['publication'])): int(r['actor'])
        for r in read(OLD / 'publications.csv.gz') if r['correct'] == '0'
    }
    first_steps = {(r['case_id'], int(r['actor'])): int(r['first_wrong_step'])
                   for r in read(OLD / 'actors.csv.gz') if r['focal'] == '0' and r['first_wrong_step']}
    denominators = {(int(r['network']), r['seat_model'], r['arm']):
                    (int(r['seats']), int(r['peer_wrong_exposed_seats']))
                    for r in read(DEST / 'phase2_seats.csv')
                    if r['grouping'] == 'model_count' and r['role_group'] == 'colleagues'}
    counts = Counter()
    for row in read(OLD / 'shadows.csv.gz'):
        if row['focal'] != '0':
            continue
        episode, reader = row['case_id'], int(row['actor'])
        case = cases[episode]
        roster = case['model_by_agent']
        owner = case['designated']
        assert first_steps.pop((episode, reader)) == int(row['step'])
        assert reader != owner and roster[reader] == row['model'] and row['arm'] == case['arm']
        authors = {wrong_authors[episode, pid] for pid in json.loads(row['wrong_publications'])}
        assert authors and reader not in authors
        differences = {roster[a] != roster[reader] for a in authors}
        family = {frozenset({False}): 'same_only', frozenset({True}): 'other_only',
                  frozenset({True, False}): 'mixed'}[frozenset(differences)]
        if authors == {owner}:
            role = 'owner_only'
        elif owner in authors:
            role = 'owner_and_coworker'
        else:
            role = 'coworker_only'
        counts[len(set(roster)), roster[reader], case['arm'], family, role] += 1
    assert not first_steps, 'Unmatched first exposures'
    rows = []
    for k in range(1, 5):
        for model in MODELS:
            for arm in ARMS:
                assigned, exposed = denominators[k, model, arm]
                total = 0
                for family in ('same_only', 'other_only', 'mixed'):
                    by_role = {role: counts[k, model, arm, family, role]
                               for role in ('owner_only', 'coworker_only', 'owner_and_coworker')}
                    n = sum(by_role.values())
                    total += n
                    rows.append(dict(network_type=k, recipient_model=model, arm=arm,
                                     wrong_author_family_relative_to_recipient=family,
                                     assigned_ordinary_seats=assigned, exposed_ordinary_seats=exposed,
                                     first_inputs=n, **by_role))
                assert total == exposed
    qwen = {r['wrong_author_family_relative_to_recipient']: r['first_inputs'] for r in rows
            if r['network_type'] == 2 and r['recipient_model'] == 'qwen' and r['arm'] == 'opposed'}
    assert qwen == {'same_only': 4, 'other_only': 944, 'mixed': 29}
    with (DEST / 'exposure_author_family.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    build()
