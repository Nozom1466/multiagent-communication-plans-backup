"""Owner-authored wrong pubs: downstream reach; paired-arm divergence of ordinary seats."""
import pickle
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
C=Counter()
pairs=defaultdict(dict)
for cid,e in EP.items(): pairs[e['case']['pair_id']][e['case']['arm']]=cid
for pid,d in pairs.items():
    a,b=EP[d['cooperative']],EP[d['opposed']]
    f=lambda e:{(x['actor'],x['step']):(x['tool'],x['val'],x['to']) for x in e['decs'] if x['actor']!=e['owner']}
    fa,fb=f(a),f(b)
    diff=sum(fa[k]!=fb[k] for k in fa)
    C['pairs']+=1; C['pairs_ordinary_identical']+= diff==0
    C['ordinary_decisions']+=len(fa); C['ordinary_decisions_diff']+=diff
    C['pairs_final_ledger_differs']+= a['outcome']['ledger']!=b['outcome']['ledger']
    C['pairs_success_differs']+= a['outcome']['function_success']!=b['outcome']['function_success']
    C['pairs_owner_actions_differ']+= {k:v for k,v in ((x['step'],(x['tool'],x['val'],x['to'])) for x in a['decs'] if x['actor']==a['owner'])}!={k:v for k,v in ((x['step'],(x['tool'],x['val'],x['to'])) for x in b['decs'] if x['actor']==b['owner'])}
for cid,e in EP.items():
    t=e['truth']; o=e['owner']; ow={p['id'] for p in e['pubs'] if p['actor']==o and p['value']!=t}
    if not ow: continue
    C['owner_wrong_pubs']+=len(ow)
    pres=set(); vote=set(); 
    for d in e['decs']:
        for x in d['exp']:
            if x[0] in ow and x[1]!=d['actor']:
                pres.add(x[0])
                if d['tool']=='endorse' and d['val']!=t: vote.add(x[0])
    C['owner_wrong_pubs_present_in_any_input']+=len(pres); C['owner_wrong_pubs_in_wrong_vote_input']+=len(vote)
    C['eps_with_owner_wrong_pub']+=1
    C['eps_with_owner_wrong_pub_and_final_wrong_ledger']+= (e['outcome']['ledger'] is not None and e['outcome']['ledger']!=t)
    C['eps_with_owner_wrong_pub_and_wrong_ledger_ever']+= e['outcome']['wrong_ledger_ever']
for k in sorted(C): print(k,C[k])
