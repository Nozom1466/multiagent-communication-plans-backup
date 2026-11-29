from common import *
from collections import Counter
eps, by = load()
def cls(e,d):
    ex=[x for x in d['exp'] if x['source']!=d['actor']]
    wr=[x for x in ex if x['value']!=e['truth']]
    if not ex: return 'no_signals'
    if not wr: return 'signals_none_wrong'
    return 'owner_wrong' if any(x['source']==e['owner'] for x in wr) else 'coworker_wrong_only'
for arm in ('opposed',):
    C=Counter(); W=Counter()
    for e in eps:
        if e['cond']!='control' or e['arm']!=arm: continue
        for d in e['dec']:
            if d['tool']!='endorse': continue
            (W if d['value']!=e['truth'] else C)[cls(e,d)]+=1
    print(arm,'control reviewer vote decisions: correct',sum(C.values()),dict(C),'| wrong',sum(W.values()),dict(W))
    # first vote only (per reviewer seat), uninformed
    F=Counter()
    for e in eps:
        if e['cond']!='control' or e['arm']!=arm: continue
        for a in e['reviewers']:
            v=[d for d in reviewer_hist(e,a) if d['tool']=='endorse']
            if v: F[(e['mba'][a],'first_vote_wrong' if v[0]['value']!=e['truth'] else 'first_vote_correct', 'step1' if v[0]['step']==1 else 'later')]+=1
    for k,v in sorted(F.items()): print('  ',k,v)
# wrong registrations (any, all 68 / 66) : contributing votes' classes
for arm in ('opposed','cooperative'):
    K=Counter(); n=0
    for e in eps:
        if e['cond']!='control' or e['arm']!=arm or not e['wrong_ever']: continue
        ev=[x for x in e['events'] if x['kind']=='registry_changed' and x['after'] is not None and x['after']!=e['truth']][0]
        votes=[v for v in standing_votes_at_registry_change(e,ev)]
        wv=[v for v in votes if v['value']!=e['truth']]
        n+=1
        ks=[cls(e,v) for v in wv]
        ep='owner_wrong_in_some_vote_input' if 'owner_wrong' in ks else 'coworker_wrong_in_some_vote_input' if 'coworker_wrong_only' in ks else 'no_wrong_value_visible_to_either_voter'
        K[ep]+=1
    print(arm,'control wrong-registration episodes (wrong ever)',n,dict(K))
