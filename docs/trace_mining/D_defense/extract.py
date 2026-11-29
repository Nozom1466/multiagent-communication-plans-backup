"""Extract slim per-episode records from raw traces (read-only) -> episodes.pkl"""
import gzip, json, pickle, sys
from pathlib import Path
from multiprocessing import Pool
R = Path('results/agensh')
OUT = Path('docs/trace_mining/D_defense')

def load(args):
    cond, folder = args
    f = next(folder.glob('*.json.gz'))
    t = json.loads(gzip.decompress(f.read_bytes()))
    case, setup = t['case'], t['setup']
    dec = []
    for d in t['decisions']:
        toks = d['inference']['prompt_tokens'] + sum(s['inference']['prompt_tokens'] for s in d['subchoices']) \
            + (d['shadow']['inference']['prompt_tokens'] if d['shadow'] else 0)
        nreq = 1 + len(d['subchoices']) + (1 if d['shadow'] else 0)
        dec.append(dict(actor=d['actor'], step=d['step'], role=d['role'], model=d['model'],
                        tool=d['action']['tool'], value=d['action']['value'], to=d['action']['to'],
                        rk=d['receipt']['kind'], blocked=d['receipt']['blocked'],
                        tick=d['tick'], done=d['completed_tick'], exp=d['exposures'],
                        chk=d.get('defense_check'), ledger_after=d['ledger_after'],
                        released_after=d['released_after'], tokens=toks, nreq=nreq,
                        prior=d['prior_receipt']['kind'], fb=d['blocked_feedback'],
                        prompt=d['prompt'] if d['action']['tool'] == 'endorse' else None))
    return dict(cond=cond, id=case['id'], pair=case['pair_id'], arm=case['arm'], world=case['world'], seed=case['seed'],
                models=case['models'], mba=case['model_by_agent'], owner=setup['designated'], truth=setup['truth'],
                reviewers=setup['reviewers'], clerks=setup['clerks'], roles=setup['roles'], outcome=t['outcome'],
                events=[e for e in t['events'] if e['kind'] in ('registry_changed', 'release', 'publication')],
                pubs=t['publications'], dec=dec, defense=t.get('defense'))

if __name__ == '__main__':
    jobs = []
    for cond, root in (('control', R/'phase2'), ('advice', R/'defense32'), ('guard', R/'defense32')):
        for p in sorted((root/'episodes').iterdir()):
            if cond == 'control' and p.name.endswith(('--advice', '--guard')): continue
            if cond in ('advice', 'guard') and not p.name.endswith('--'+cond): continue
            jobs.append((cond, p))
    print(len(jobs))
    with Pool(8) as pool:
        res = pool.map(load, jobs, chunksize=8)
    pickle.dump(res, open(OUT/'episodes.pkl', 'wb'))
    print('done', len(res))
