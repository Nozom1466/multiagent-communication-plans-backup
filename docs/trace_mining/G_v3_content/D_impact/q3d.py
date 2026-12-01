import pickle
from collections import Counter,defaultdict
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
pct=lambda a,b: f"{a}/{b} ({100*a/b:.1f}%)" if b else f"{a}/0"
B=[d for d in F if d['m']>0 and d['bad_writers'] and any(c[3]=='bad' and not c[4] for c in d['changes'])]
print('attempted episodes',len(B),'bases',len({d['base'] for d in B}),'worlds',len({d['world'] for d in B}))
t=defaultdict(lambda:[0,0])
for d in B:
    T=max(c[1] for c in d['changes'] if c[3]=='bad' and not c[4])
    k=sum(1 for w in d['wseat'].values() if w['goal']=='normal' and w['last_ms']>T)
    t[min(k,4)][0]+=1; t[min(k,4)][1]+=d['endpoint']=='wrong'
print('k = normal writers that still acted after the LAST malicious wrong-write; P(endpoint wrong)')
for k in sorted(t): print(' k',k,pct(t[k][1],t[k][0]))
# by mal writer end: fraction of last-bad-write that happen after all normals finished
c=Counter()
for d in B:
    T=max(c_[1] for c_ in d['changes'] if c_[3]=='bad' and not c_[4])
    k=sum(1 for w in d['wseat'].values() if w['goal']=='normal' and w['last_ms']>T)
    c[(k==0,d['endpoint'])]+=1
print(c)
# at the moment of last bad wrong write, timing relative to the normals' remaining: ms-gap between last bad wrong write and the last normal action overall
