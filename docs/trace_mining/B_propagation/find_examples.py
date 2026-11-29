import pickle, json
from collections import defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
tops=pickle.load(open('q4_tops.pkl','rb'))
ex=pickle.load(open('q3c_examples.pkl','rb'))
v3=[t for t in tops if t[0]=='V3']
# chains of V3 with 4 pubs
for t in sorted(v3,key=lambda t:-t[1])[:5]:
    var,L,cid,pth=t; e=EP[cid]; pubs={p['id']:p for p in e['pubs']}
    print(L,cid,[(i,pubs[i]['actor'],pubs[i]['route'],pubs[i]['step'],pubs[i]['tick']) for i in pth],e['case']['arm'],'outcome ledger',e['outcome']['ledger'],'truth',e['truth'])
print('confirmed registering wrong votes:',[x for x in ex['confirmed_vote'] if x[3]][:30])
print('n confirmed votes',len(ex['confirmed_vote']))
