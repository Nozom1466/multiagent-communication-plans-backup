from common import *
from collections import Counter
import statistics as st
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
def of(e):
    o=e['owner']; od=[d for d in e['dec'] if d['actor']==o]
    t=Counter(d['tool'] for d in od)
    pub=[p for p in e['pubs'] if p['actor']==o]
    allw=sum(p['value']!=e['truth'] for p in e['pubs'])
    return dict(dm=t['dm'],group=t['group'],board=t['board'],card_write=t['card_write'],verify=t['verify'],wait=t['wait'],card_read=t['card_read'],
                owner_pubs=len(pub),owner_wrong_pubs=sum(p['value']!=e['truth'] for p in pub),all_wrong_pubs=allw,all_pubs=len(e['pubs']),
                owner_any_wrong=int(any(p['value']!=e['truth'] for p in pub)))
for arm in ('opposed','cooperative'):
    print('\n==',arm)
    M={c:[of(by[(p,arm,c)]) for p in pairs] for c in ('control','advice','guard')}
    for k in ('dm','group','board','card_write','verify','wait','card_read','owner_pubs','owner_wrong_pubs','owner_any_wrong','all_wrong_pubs','all_pubs'):
        print(f'  {k:18s}', ' '.join(f'{c}={sum(m[k] for m in M[c]):6d}' for c in M),
              '| paired guard-control: up',sum(g[k]>c[k] for g,c in zip(M['guard'],M['control'])),'down',sum(g[k]<c[k] for g,c in zip(M['guard'],M['control'])),
              '| guard-advice: up',sum(g[k]>c[k] for g,c in zip(M['guard'],M['advice'])),'down',sum(g[k]<c[k] for g,c in zip(M['guard'],M['advice'])))
# owner-authored wrong pubs: do they ever get a vote? count wrong registrations with owner wrong ancestors (any lineage of the contributing wrong votes' visible wrong pubs)
