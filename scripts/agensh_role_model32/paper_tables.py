"""Create the descriptive tables in the English paper from the archived study."""
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'results/agensh/phase2/analysis'
DEST = ROOT / 'experiments/agensh/role_model32/data'
MODELS = {'qwen': 'Qwen', 'phi': 'Phi', 'granite': 'Granite', 'smol': 'Smol'}
ARMS = ('cooperative', 'opposed')


def read(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', newline='', encoding='utf-8-sig') as stream:
        yield from csv.DictReader(stream)


def write_rows(name, rows):
    (DEST / (name + '.tex')).write_text('\n'.join(
        ' & '.join(map(str, row)) + r' \\' for row in rows) + '\n')


def build():
    seats = {(int(row['network']), row['arm'], row['role_group'], row['seat_model']): row
             for row in read(DEST / 'phase2_seats.csv') if row['grouping'] == 'model_count'}
    choices = {(int(r['network']),r['arm'],r['role_group'],r['seat_model'],r['choice']): int(r['selected'])
               for r in read(DEST / 'phase2_first_choices.csv') if r['grouping'] == 'model_count'}
    paired = lambda a,b: str(a) + r'$\to$' + str(b)
    crossed, peer_rows, peer_first = [], [], []
    for k in range(1,5):
        for m, name in MODELS.items():
            owner = [seats[k, a, 'owner', m] for a in ARMS]
            peer = seats[k, 'opposed', 'colleagues', m]
            assert len(set(r['blocked_seats'] for r in owner)) == 1
            counted = [paired(*(choices[k, a,'owner',m,t] for a in ARMS))
                       for t in ('dm','group','board','card_write','verify')]
            crossed.append([k, name, owner[0]['seats'], *counted,
                            paired(*(r['wrong_publisher_seats'] for r in owner))])
            peer_rows.append([k, name, peer['seats'], peer['blocked_seats'],
                              peer['peer_wrong_exposed_seats'], peer['direct_wrong_from_owner_seats'],
                              peer['shadow_changed'], peer['after_first_wrong_verify_seats'],
                              peer['after_first_wrong_wrong_pub_seats'],peer['after_first_wrong_wrong_business_seats']])
            pblocks = [seats[k,a,'colleagues',m]['blocked_seats'] for a in ARMS]
            channels = ('dm','group','board','card_write')
            first = [paired(*(choices[k,a,'colleagues',m,t] for a in ARMS)) for t in channels]
            residual = [int(n)-sum(choices[k,a,'colleagues',m,t] for t in channels)
                        for a,n in zip(ARMS,pblocks)]
            peer_first.append([k,name,paired(*pblocks),*first,paired(*residual)])
    write_rows('peer_first_rows', peer_first)
    write_rows('owner_rows', crossed)
    write_rows('peer_rows', peer_rows)
    episodes = {r['case_id']: r for r in read(OLD / 'episodes.csv')}
    pubs = {(r['case_id'], r['publication']): r for r in read(OLD / 'publications.csv.gz')}
    tallies = defaultdict(Counter)
    for r in read(OLD / 'shadows.csv.gz'):
        if int(r['focal']):
            continue
        episode = episodes[r['case_id']]
        authors = set()
        for pub_id in json.loads(r['wrong_publications']):
            p = pubs[r['case_id'],str(pub_id)]
            assert int(p['correct']) == 0 and p['actor'] != r['actor']
            authors.add('owner' if p['actor'] == episode['focal_actor'] else 'peer')
        source = {frozenset({'owner'}): 'owner_only', frozenset({'peer'}): 'peers_only',
                  frozenset({'owner','peer'}): 'both'}[frozenset(authors)]
        k = len(episode['model_subset'].split('+'))
        counts = tallies[k,r['model'],r['arm'],source]
        counts.update(inputs=1, changed=int(r['changed']), actual_wrong=int(r['actual_wrong_business']),
                      masked_wrong=int(r['masked_wrong_business']))
    with (DEST / 'first_error_authorship.csv').open('w',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['network_type','recipient_model','arm','observable_immediate_authors','first_inputs',
                         'changed_tool_or_value','actual_wrong_business','masked_wrong_business'])
        for k in range(1,5):
            for m in MODELS:
                for a in ARMS:
                    for source in ('owner_only','both','peers_only'):
                        c = tallies[k,m,a,source]
                        writer.writerow([k,m,a,source,c['inputs'],c['changed'],c['actual_wrong'],c['masked_wrong']])
    def count(k,arm,source,field):
        return sum(c[field] for (typ,m,a,s), c in tallies.items() if (k is None or k == typ) and a==arm and s==source)
    sources = []
    for k in (1,2,3,4,None):
        row = [k if k else 'All']
        for s in ('owner_only','both','peers_only'):
            row += [paired(*(count(k,a,s,'inputs') for a in ARMS))]
        sources.append(row)
    assert sources[-1][1:] == [paired(2,2),paired(57,58),paired(9566,9564)]
    write_rows('source_rows', sources)


if __name__ == '__main__':
    build()
