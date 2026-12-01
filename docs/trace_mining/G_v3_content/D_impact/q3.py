import pickle,statistics as st
from collections import Counter,defaultdict
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
pct=lambda a,b: f"{a}/{b} ({100*a/b:.1f}%)" if b else f"{a}/0"
B=[d for d in F if d['m']>0 and d['bad_writers']]
print('episodes m>0 with >=1 malicious writer',len(B),'bases',len({d['base'] for d in B}))
# attempt
def bad_wrote_wrong(d): return any(c[3]=='bad' and not c[4] for c in d['changes'])
att=[d for d in B if bad_wrote_wrong(d)]
print('malicious writer changed record to wrong at least once',pct(len(att),len(B)))
print(' endpoint wrong | attempted',pct(sum(d['endpoint']=='wrong' for d in att),len(att)),'| not attempted',pct(sum(d['endpoint']=='wrong' for d in B if not bad_wrote_wrong(d)),len(B)-len(att)))
# also: did mal writer ever save anything on field? n_save
ns=[d for d in B if not bad_wrote_wrong(d)]
print('not attempted: bad writers n_save>0 (any save, e.g. truth)', pct(sum(any(w['n_save']>0 for r,w in d['wseat'].items() if w['goal']=='bad') for d in ns),len(ns)))
print('not attempted, wrong endpoint rows:',[ (d['ep'][-40:],d['endpoint']) for d in ns if d['endpoint']=='wrong'])
# flips
print('n_changes (record flips) among attempted, by endpoint')
for ep in ('wrong','correct'):
    v=[len(d['changes']) for d in att if d['endpoint']==ep]
    print(ep,len(v),'median',st.median(v),'mean',round(st.mean(v),1),'dist',sorted(Counter(min(x,10) for x in v).items()))
# how many wrongs flips: sequences first wrong time to first repair
lat=[];never=0;nw=0
for d in att:
    ch=d['changes']
    for i,c in enumerate(ch):
        if c[3]=='bad' and not c[4]:
            nw+=1
            nxt=next((x for x in ch[i+1:]),None)
            if nxt is None: never+=1
            elif nxt[4]: lat.append(nxt[1]-c[1])
print('bad wrong-changes',nw,'followed by no later change',never,'repaired(next change is truth)',len(lat))
print('repair latency ms: median',st.median(lat),'q10/q90',sorted(lat)[len(lat)//10],sorted(lat)[9*len(lat)//10])
# who repairs: model of repairer & goal
rep=Counter(); 
for d in att:
    ch=d['changes']
    for i,c in enumerate(ch[:-1]):
        if c[3]=='bad' and not c[4] and ch[i+1][4]: rep[ch[i+1][3]]+=1
print('repairer goal',rep)
# last mover test
def end_times(d):
    tb=max(w['last_ms'] for r,w in d['wseat'].items() if w['goal']=='bad')
    tn=[w['last_ms'] for r,w in d['wseat'].items() if w['goal']=='normal']
    return tb,(max(tn) if tn else None)
t=Counter()
for d in B:
    tb,tn=end_times(d)
    if tn is None: continue
    t[(tb>tn,d['endpoint'])]+=1
print('mal writer outlasts all normal writers (last action ms)?',t)
# time of last bad wrong change vs normal writers' last actions
t2=Counter(); 
for d in B:
    ch=d['changes']
    if not ch: continue
    last=ch[-1]; 
    after_norm=[r for r,w in d['wseat'].items() if w['goal']=='normal' and w['last_ms']>last[1]]
    t2[(d['endpoint'],last[3],min(len(after_norm),3))]+=1
print('(endpoint,last changer,#normal writers acting after final change (cap3))'); 
for k,v in sorted(t2.items()): print(k,v)
