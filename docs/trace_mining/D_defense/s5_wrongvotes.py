from common import *
from collections import Counter
import csv
eps, by = load()
def lineage(e, wrong_exps, anc_cache):
    P,anc=anc_cache
    res=set()
    for x in wrong_exps:
        if x['source']==e['owner']: res.add('owner_direct'); continue
        A=anc(x['pub'])
        if any(P[q]['actor']==e['owner'] and P[q]['value']!=e['truth'] for q in A): res.add('coworker_with_owner_wrong_ancestor')
        else: res.add('coworker_no_owner_wrong_ancestor')
    return res
out=[]
for arm in ('opposed','cooperative'):
  for cond in ('control','advice'):
    cnt=Counter(); n=0; cand=[]
    for e in eps:
        if e['cond']!=cond or e['arm']!=arm: continue
        ac=ancestors(e)
        for d in e['dec']:
            if d['tool']!='endorse' or d['value']==e['truth']: continue
            n+=1
            ex=[x for x in d['exp'] if x['source']!=d['actor']]
            wr=[x for x in ex if x['value']!=e['truth']]
            if not ex: k='no_signals_visible'
            elif not wr: k='signals_visible_none_wrong'
            else:
                L=lineage(e,wr,ac)
                if 'owner_direct' in L: k='owner_authored_wrong_visible'
                elif 'coworker_with_owner_wrong_ancestor' in L: k='coworker_wrong_with_owner_ancestor'
                else: k='coworker_wrong_no_owner_ancestor'
            if k.startswith('owner'): cand.append((e['id'],d['actor'],d['step']))
            cnt[(k,prior_verified(e,d))]+=1
    print(f'\n{arm} {cond}: all wrong votes by reviewers = {n}')
    for (k,v),c in sorted(cnt.items()): print('   ',k,'verified_before=',v,c)
    print('   examples of owner-authored-wrong visible at vote:',cand[:6])
