from common import *
from collections import Counter
eps,by=load()
for arm in ('opposed','cooperative'):
    C=Counter(); seats=0
    for e in eps:
        if e['cond']!='control' or e['arm']!=arm: continue
        P,anc=ancestors(e)
        for a in e['reviewers']:
            wv=[d for d in reviewer_hist(e,a) if d['tool']=='endorse' and d['value']!=e['truth']]
            if not wv: continue
            d=wv[0]; seats+=1
            ex=[x for x in d['exp'] if x['source']!=a]; wr=[x for x in ex if x['value']!=e['truth']]
            if not ex: k='no_signals_visible'
            elif not wr: k='signals_visible_none_wrong'
            elif any(x['source']==e['owner'] for x in wr): k='owner_authored_wrong_visible'
            elif any(any(P[q]['actor']==e['owner'] and P[q]['value']!=e['truth'] for q in anc(x['pub'])) for x in wr): k='coworker_wrong_with_owner_wrong_ancestor'
            else: k='coworker_wrong_no_owner_ancestor'
            C[(k,e['mba'][a])]+=1
    tot=Counter()
    for (k,m),v in C.items(): tot[k]+=v
    print(arm,'reviewer seats whose FIRST wrong vote (Control):',seats,dict(tot))
    print('   by model',sorted(C.items()))
