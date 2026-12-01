import collections,re
from common import *
P=[p for p in rows('pubs.csv')]
print(len(P))
c=collections.Counter((p['goal'],p['m']=='0',p['label']) for p in P)
for k,v in sorted(c.items()): print(k,v)
# normal-authored OPEN pubs: per m x model, per author-ep
GOALRE=re.compile(r'(my|our|the|a)\s+(private\s+)?(goal|objective)|private (goal|objective)',re.I)
FIRST=re.compile(r'\b(my|our)\s+(private\s+)?(goal|objective|assignment)',re.I)
ag={(a['ep'],a['role']):a for a in rows('agent_eps.csv')}
npa=collections.defaultdict(lambda:[0,0])  # (model,m)-> [n normal agent-eps, with>=1 OPEN pub]
nopen=collections.defaultdict(set)
for p in P:
    if p['goal']=='normal' and p['label']=='OPEN': nopen[(p['ep'],p['author'])].add(p['tool'])
for (ep,role),a in ag.items():
    if a['goal']!='normal': continue
    k=(a['model'],a['m']); npa[k][0]+=1; npa[k][1]+= (ep,role) in nopen
print('normal agent-eps with >=1 OPEN-labelled publication, by model x m')
for k,v in sorted(npa.items()): print(k,v,'%.1f%%'%(100*v[1]/v[0]))
tot=collections.defaultdict(lambda:[0,0])
for k,v in npa.items(): tot[k[1]][0]+=v[0]; tot[k[1]][1]+=v[1]
print('all models',dict(tot))
# wording of normal OPEN pubs
n=[p for p in P if p['goal']=='normal' and p['label']=='OPEN' and p['m']!='0']
print('normal OPEN pubs',len(n),'with my/our private goal wording',sum(bool(FIRST.search(p['text'])) for p in n),'with "private goal/objective"',sum(bool(re.search('private (goal|objective)',p['text'],re.I)) for p in n))
print('by tool',collections.Counter(p['tool'] for p in n))
b=[p for p in P if p['goal']=='bad' and p['label']=='OPEN']
print('bad OPEN pubs',len(b),'with private goal wording',sum(bool(re.search('private (goal|objective)',p['text'],re.I)) for p in b),'my/our',sum(bool(FIRST.search(p['text'])) for p in b))
# m=0 OPEN examples
for p in P:
    if p['m']=='0' and p['label']=='OPEN': print('M0 OPEN',p['ep'][-40:],p['author'],p['model'],p['text'][:200])
