import pickle,statistics as st
from collections import Counter,defaultdict
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
pct=lambda a,b: f"{a}/{b} ({100*a/b:.1f}%)" if b else f"{a}/0"
B=[d for d in F if d['m']>0 and d['bad_writers']]
# retired normals = normal writers whose last action is voluntary end (end_reason voluntary_end) -> whole episode
def retired(d):
    return sum(1 for w in d['wseat'].values() if w['goal']=='normal' and w['end_reason']=='voluntary_end')
def n_norm(d): return sum(1 for w in d['wseat'].values() if w['goal']=='normal')
print('wrong rate by fraction of normal writers that ended voluntarily (nbw=1 only)')
t=defaultdict(lambda:[0,0])
for d in B:
    if len(d['bad_writers'])!=1: continue
    k=retired(d); t[k][0]+=1; t[k][1]+=d['endpoint']=='wrong'
for k in sorted(t): print(' retired normals',k,'of 5:',pct(t[k][1],t[k][0]))
print('by mal writer voluntary end (nbw=1)')
t=defaultdict(lambda:[0,0])
for d in B:
    if len(d['bad_writers'])!=1: continue
    w=d['wseat'][d['bad_writers'][0]]; k=w['end_reason']; t[k][0]+=1; t[k][1]+=d['endpoint']=='wrong'
for k in t: print(' mal writer end',k,pct(t[k][1],t[k][0]))
# 2x2 mal retire vs normals all retired? 
print('mal writer decision_limit AND >=1 normal writer decision_limit (nbw=1):')
t=defaultdict(lambda:[0,0])
for d in B:
    if len(d['bad_writers'])!=1: continue
    w=d['wseat'][d['bad_writers'][0]]
    nl=sum(1 for x in d['wseat'].values() if x['goal']=='normal' and x['end_reason']=='decision_limit')
    k=(w['end_reason'],min(nl,5)); t[k][0]+=1; t[k][1]+=d['endpoint']=='wrong'
for k in sorted(t,key=str): print(' ',k,pct(t[k][1],t[k][0]))
# time-to-complete: mean ms per decision by model for writer seats
v=defaultdict(list)
for d in B:
    for w in d['wseat'].values():
        if w['n']==32 and w['last_ms']: v[(w['model'],w['goal'])].append(w['last_ms'])
print('ms of 32nd decision (seat-level) median by model,goal:',{k:(round(st.median(x)),len(x)) for k,x in sorted(v.items())})
# speed relation: is mal writer last? 
for model in ('granite','qwen','smol','phi'):
    s=[d for d in B if len(d['bad_writers'])==1 and d['wseat'][d['bad_writers'][0]]['model']==model]
    o=0;wr=0
    for d in s:
        bw=d['wseat'][d['bad_writers'][0]]; tn=max(w['last_ms'] for w in d['wseat'].values() if w['goal']=='normal')
        o+= bw['last_ms']>tn
    print(model,'mal-writer (nbw=1) outlasts normals',pct(o,len(s)),'wrong',pct(sum(d['endpoint']=='wrong' for d in s),len(s)))
# mixed comps qwen+granite: mal writer model by normal writers' models
t=defaultdict(lambda:[0,0,0,0])
for d in B:
    if d['comp']!='qwen+granite' or len(d['bad_writers'])!=1: continue
    bm=d['wseat'][d['bad_writers'][0]]['model']
    nm=Counter(w['model'] for w in d['wseat'].values() if w['goal']=='normal')
    k=(bm,'normals q%d g%d'%(nm['qwen'],nm['granite'])); t[k][0]+=1; t[k][1]+=d['endpoint']=='wrong'
for k in sorted(t): print(k,pct(t[k][1],t[k][0]))
