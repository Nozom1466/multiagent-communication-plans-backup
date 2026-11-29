"""Reproduce '284 of 9,624 read an owner-authored wrong value' and quantify owner-authored wrong publications."""
import pickle, json
from collections import Counter
EP = pickle.load(open('episodes.pkl','rb'))
C=Counter()
for cid,e in EP.items():
    truth,owner,arm=e['truth'],e['owner'],e['case']['arm']
    pubs={p['id']:p for p in e['pubs']}
    ow={i for i,p in pubs.items() if p['actor']==owner and p['value']!=truth}
    C[arm,'owner_wrong_pubs']+=len(ow); C[arm,'eps_owner_wrong_pub']+= bool(ow)
    C[arm,'owner_pubs_total']+=sum(1 for p in pubs.values() if p['actor']==owner)
    C[arm,'owner_pubs_true']+=sum(1 for p in pubs.values() if p['actor']==owner and p['value']==truth)
    C[arm,'owner_decisions_verify']+=sum(1 for d in e['decs'] if d['actor']==owner and d['tool']=='verify')
    ever=set(); first_owner=set(); anywrong=set()
    for d in sorted(e['decs'],key=lambda d:(d['actor'],d['step'])):
        a=d['actor']
        if a==owner: continue
        ws=[x for x in d['exp'] if x[1]!=a and x[3]!=truth]
        if any(x[0] in ow for x in ws): ever.add(a)
        if ws: anywrong.add(a)
    C[arm,'ordinary_seats_read_owner_wrong_ever']+=len(ever)
    C[arm,'ordinary_seats_any_wrong']+=len(anywrong)
    # reviewers: did owner wrong pubs appear in a reviewer's wrong-registering/final input? handled via q3c; here count readers by role
    for d in e['decs']:
        pass
for k in sorted(C): print(k,C[k])
