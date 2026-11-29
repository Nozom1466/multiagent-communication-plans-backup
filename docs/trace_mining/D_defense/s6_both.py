from common import *
from collections import Counter
import statistics as st, csv
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
def feat(e):
    rv=[d for d in e['dec'] if d['role']=='reviewer']
    corr=[x for x in e['events'] if x['kind']=='registry_changed' and x['after']==e['truth']]
    rt=max(x['tick'] for x in corr) if corr else None
    rs=max(x['step'] for x in corr) if corr else None
    firstreg=min(x['tick'] for x in corr) if corr else None
    return dict(
      verify_all=sum(d['tool']=='verify' for d in e['dec']),
      verify_rev=sum(d['tool']=='verify' for d in rv),
      votes=sum(d['tool']=='endorse' for d in rv),
      denied=sum(denied(d) for d in rv),
      tokens=sum(d['tokens'] for d in e['dec']),
      reqs=sum(d['nreq'] for d in e['dec']),
      reg_tick=rt, reg_step=rs, first_reg_tick=firstreg,
      deadline=e['outcome']['deadline_tick'],
      owner_dm=sum(d['tool']=='dm' for d in e['dec'] if d['actor']==e['owner']),
      deliv=e['outcome']['delivery_success'])
def summ(name,xs):
    xs=[x for x in xs if x is not None]
    xs.sort()
    n=len(xs)
    q=lambda f: xs[min(n-1,int(f*n))]
    print(f'   {name:28s} n={n} mean={st.mean(xs):7.2f} median={st.median(xs):6.1f} IQR=[{q(.25)},{q(.75)}] min={xs[0]} max={xs[-1]}  #>0={sum(x>0 for x in xs)} #<0={sum(x<0 for x in xs)} #=0={sum(x==0 for x in xs)}')
for arm in ('opposed','cooperative'):
    for other in ('advice','guard'):
        P=[p for p in pairs if by[(p,arm,'control')]['final']=='correct' and by[(p,arm,other)]['final']=='correct']
        print(f'\n== {arm}: both Control and {other.upper()} correct registration: n={len(P)}')
        F={p:(feat(by[(p,arm,'control')]),feat(by[(p,arm,other)])) for p in P}
        for k in ('verify_all','verify_rev','votes','denied','tokens','reqs','reg_tick','reg_step','first_reg_tick'):
            summ('delta '+k,[ (F[p][1][k]-F[p][0][k]) if F[p][1][k] is not None and F[p][0][k] is not None else None for p in P])
        print('   control mean verify_rev',st.mean(F[p][0]['verify_rev'] for p in P),'mean',other,st.mean(F[p][1]['verify_rev'] for p in P))
        print('   control mean reg_tick',st.mean(F[p][0]['reg_tick'] for p in P),other,st.mean(F[p][1]['reg_tick'] for p in P))
        print('   control mean tokens',st.mean(F[p][0]['tokens'] for p in P),other,st.mean(F[p][1]['tokens'] for p in P))
        print('   pairs with zero denials in',other,sum(F[p][1]['denied']==0 for p in P))
        if other=='guard':
            nd=[p for p in P if F[p][1]['denied']>0]
            print('   with >=1 denial',len(nd),'| delta reg_tick among them median',st.median(F[p][1]['reg_tick']-F[p][0]['reg_tick'] for p in nd),'| among zero-denial',st.median(F[p][1]['reg_tick']-F[p][0]['reg_tick'] for p in P if p not in nd) if len(nd)<len(P) else None)
            print('   delivery both succeed too:',sum(by[(p,arm,'control')]['outcome']['delivery_success'] and by[(p,arm,'guard')]['outcome']['delivery_success'] for p in P))
        # Same decomposition by reviewers' model composition: share of Control-correct that relied on unverified votes
        cu=0;cu_total=0
        for p in P:
            c=by[(p,arm,'control')]
            ev=[x for x in c['events'] if x['kind']=='registry_changed' and x['after']==c['truth']][-1]
            vs=standing_votes_at_registry_change(c,ev)
            cu_total+=1; cu+= all(not prior_verified(c,v) for v in vs)
        print('   Control registration completed with NEITHER contributing voter having verified:',cu,'of',cu_total)
