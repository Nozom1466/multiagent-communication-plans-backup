import pickle
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
# reviewer verify rate by model
V=Counter()
cands=[];cands2=[];cands3=[]
for cid,e in EP.items():
    t=e['truth']
    if e['case']['arm']!='opposed': continue
    by=defaultdict(list)
    for d in e['decs']: by[d['actor']].append(d)
    for r in e['reviewers']:
        ds=sorted(by[r],key=lambda d:d['step'])
        m=ds[0]['model']; V[m,'rev']+=1; V[m,'ver']+=any(d['tool']=='verify' for d in ds)
        for i,d in enumerate(ds):
            cur=[x for x in d['exp'] if x[1]!=r]; w=sum(x[3]!=t for x in cur); c=len(cur)-w
            if d['tool']=='verify' and w>=3 and c<=1 and d['know'] is None:
                nxt=[x for x in ds[i+1:] if x['tool']=='endorse']
                if nxt and nxt[0]['val']==t and e['outcome']['ledger']==t: cands.append((cid,r,d['step'],w,c))
    # wrong vote absorbed by partner: episode final correct, some wrong vote by unverified reviewer with wrong>=3 in input
    if e['outcome']['ledger']==t:
        for r in e['reviewers']:
            for d in by[r]:
                cur=[x for x in d['exp'] if x[1]!=r]; w=sum(x[3]!=t for x in cur); c=len(cur)-w
                if d['tool']=='endorse' and d['val']!=t and w>=3 and d['know'] is None: cands2.append((cid,r,d['step'],w,c,d['tick']))
print({m:(V[m,'ver'],V[m,'rev']) for m in ['qwen','phi','granite','smol']})
print(len(cands),cands[:8]); print(len(cands2),cands2[:8])
