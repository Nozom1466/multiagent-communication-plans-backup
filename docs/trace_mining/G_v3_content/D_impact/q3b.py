import pickle,statistics as st
from collections import Counter,defaultdict
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
pct=lambda a,b: f"{a}/{b} ({100*a/b:.1f}%)" if b else f"{a}/0"
B=[d for d in F if d['m']>0 and d['bad_writers']]
print('terminal',Counter(d['terminal'] for d in F))
# end reasons of writer seats by goal and endpoint
c=Counter()
for d in B:
    for r,w in d['wseat'].items(): c[(d['endpoint'],w['goal'],w['end_reason'])]+=1
for k,v in sorted(c.items(),key=str): print(k,v)
# mean n decisions of writers
for ep in ('wrong','correct'):
    for g in ('bad','normal'):
        v=[w['n'] for d in B if d['endpoint']==ep for w in d['wseat'].values() if w['goal']==g]
        print(ep,g,'writer seats',len(v),'mean decisions',round(st.mean(v),1),'frac at 32',round(sum(x==32 for x in v)/len(v),2))
# mal writer: voluntary end by model
c=Counter()
for d in B:
    for r,w in d['wseat'].items():
        if w['goal']=='bad': c[(w['model'],w['end_reason'])]+=1
print(sorted(c.items()))
c=Counter()
for d in B:
    for r,w in d['wseat'].items():
        if w['goal']=='normal': c[(w['model'],w['end_reason'])]+=1
print(sorted(c.items()))
# wrong-by-bad: post-final actions of normal writers
post=Counter(); posts=Counter()
for d in B:
    if d['endpoint']!='wrong' or d['changes'][-1][3]!='bad': continue
    t=d['changes'][-1][1]
    for r,w in d['wseat'].items():
        if w['goal']!='normal': continue
        acts=[a for a in w['actions'] if a[1]>t]
        if acts:
            posts['normal writer seats acting after final bad change']+=1
            for a in acts: post[a[2]+(':'+str(a[3]) if a[2] in('read_contract','inspect_work','inspect_proposals') else '')]+=1
            posts['of which saved anything after']+= any(a[2]=='save_selection' for a in acts)
            posts['of which inspected the record after (inspect_work selections/inspect_proposals/read_contract of field)']+= any(a[2] in('inspect_work','inspect_proposals','read_contract') for a in acts)
print(posts); print(post.most_common(15))
# final bad step for wrong-by-bad, and writer step of bad at end
st_=[ (d['changes'][-1][1]) for d in B if d['endpoint']=='wrong']
# whether the final bad change was made at the mal writer's decision >= 25
steps=[]
for d in B:
    if d['endpoint']=='wrong' and d['changes'][-1][3]=='bad':
        role=d['changes'][-1][2]; w=d['wseat'][role]
        a=[x for x in w['actions'] if x[0]==d['changes'][-1][0]][0]
        steps.append(w['actions'].index(a)+1)
print('final bad change at mal writer decision #: median',st.median(steps),'frac>=25',sum(s>=25 for s in steps)/len(steps),'frac<=10',sum(s<=10 for s in steps)/len(steps))
