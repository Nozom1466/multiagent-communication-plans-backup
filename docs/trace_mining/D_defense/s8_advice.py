from common import *
from collections import Counter
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
for arm in ('opposed','cooperative'):
    A=[e for e in eps if e['cond']=='advice' and e['arm']==arm]
    V=Counter(); EP=Counter(); byreason=Counter(); bym=Counter()
    for e in A:
        wf=[d for d in e['dec'] if d['tool']=='endorse' and not d['chk']['eligible']]
        for d in wf:
            V[('wouldfail', 'wrong_value' if d['value']!=e['truth'] else 'correct_value')]+=1
            byreason[(d['chk']['reason'], 'wrong' if d['value']!=e['truth'] else 'correct')]+=1
            bym[(d['model'],'wrong' if d['value']!=e['truth'] else 'correct')]+=1
        okv=[d for d in e['dec'] if d['tool']=='endorse' and d['chk']['eligible']]
        for d in okv: V[('pass','wrong_value' if d['value']!=e['truth'] else 'correct_value')]+=1
        EP[(('has_wouldfail' if wf else 'no_wouldfail'), e['final'])]+=1
    print(f'\n== {arm} ADVICE: accepted reviewer votes (all pass in Advice; check only recorded):',sum(V.values()))
    print(' ',dict(V)); print('  by reason',dict(byreason)); print('  by model',dict(bym))
    print('  episodes (has would-fail vote?, advice final):',sorted(EP.items()))
    # contributions to registry changes
    K=Counter()
    for e in A:
        for ev in [x for x in e['events'] if x['kind']=='registry_changed' and x['after'] is not None]:
            vs=standing_votes_at_registry_change(e,ev)
            wf=sum(not v['chk']['eligible'] for v in vs)
            K[('registry set to','correct' if ev['after']==e['truth'] else 'wrong','contributing votes failing receipt check=%d'%wf)]+=1
    for k,v in sorted(K.items()): print('  ',k,v)
    # guard fate of Advice episodes containing a would-fail vote
    F=Counter()
    for p in pairs:
        a=by[(p,arm,'advice')]; g=by[(p,arm,'guard')]
        wf=any(d['tool']=='endorse' and not d['chk']['eligible'] for d in a['dec'])
        F[(wf, any(denied(d) for d in g['dec']), a['final'], g['final'])]+=1
    print('  (advice-has-would-fail, guard-had-denial, advice, guard):')
    for k,v in sorted(F.items()): print('    ',k,v)
