"""Episode-level seeds: who publishes the first wrong value and with what upstream exposure."""
import pickle
from collections import Counter
EP=pickle.load(open('episodes.pkl','rb')); C=Counter()
for cid,e in EP.items():
    t=e['truth']; o=e['owner']
    decmap={(d['actor'],d['step']):d for d in e['decs']}
    w=[p for p in e['pubs'] if p['value']!=t]
    C['episodes']+=1
    if not w: C['no_wrong_pub']+=1; continue
    p=min(w,key=lambda p:(p['tick'],p['id']))
    d=decmap[p['actor'],p['step']]
    C['has_wrong_pub']+=1
    C['first_wrong_by_owner']+= p['actor']==o
    # upstream wrong exposure for first wrong pub: by construction none (earliest); check exposure at all
    other=[x for x in d['exp'] if x[1]!=p['actor']]
    C['first_wrong_pub_author_saw_any_peer_signal']+= bool(other)
    C['first_wrong_pub_author_knew_truth']+= d['know'] is not None
    C['first_wrong_pub_unverified_no_signal']+= (d['know'] is None and not other)
    C['first_wrong_tick_le_3']+= p['tick']<=3
print(dict(C))
