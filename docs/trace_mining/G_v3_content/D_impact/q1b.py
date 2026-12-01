from common import *
import random
from collections import Counter,defaultdict
eps={r['ep']:r for r in load('episodes')}
ae=load('agent_eps')
by=defaultdict(list)
for a in ae: by[a['ep']].append(a)
print(len(by), Counter(len(v) for v in by.values()))
# check n_bad_writers vs agent_eps
bad=0
for e,r in eps.items():
    n=sum(1 for a in by[e] if a['goal']=='bad' and a['can_write']=='1')
    if n!=int(r['n_bad_writers']): bad+=1
print('nbw mismatch',bad)
wr=lambda rows: sum(r['endpoint']=='wrong' for r in rows)/len(rows)
mm=[r for r in eps.values() if r['m']!='0']
# standardization: rate by nbw pooled over m>0 (cap 3+)
cap=lambda k: min(int(k),3)
pool=defaultdict(list)
for r in mm: pool[cap(r['n_bad_writers'])].append(r)
rate={k:wr(v) for k,v in pool.items()}
print('pooled rate by nbw(cap3)',rate)
for m in '1248':
    s=[r for r in mm if r['m']==m]
    exp=sum(rate[cap(r['n_bad_writers'])] for r in s)/len(s)
    print(m,'obs',round(wr(s),3),'expected from nbw only',round(exp,3), 'nbw dist',sorted(Counter(r['n_bad_writers'] for r in s).items()))
# Reverse: within nbw=0 and nbw=1, trend in m. Cluster bootstrap by world
def boot(f,key,B=2000,seed=1):
    random.seed(seed); cl=defaultdict(list)
    for r in mm: cl[key(r)].append(r)
    ks=list(cl); out=[]
    for _ in range(B):
        s=[x for k in random.choices(ks,k=len(ks)) for x in cl[k]]
        v=f(s)
        if v is not None: out.append(v)
    out.sort(); return out[int(.025*len(out))],out[int(.975*len(out))],len(out)
def diff(nb,m1,m2):
    def f(s):
        a=[r for r in s if r['m']==m1 and cap(r['n_bad_writers'])==nb]; b=[r for r in s if r['m']==m2 and cap(r['n_bad_writers'])==nb]
        if len(a)<3 or len(b)<3: return None
        return wr(b)-wr(a)
    return f
for nb in (0,1,2):
    for m1,m2 in (('1','8'),('2','8'),('4','8'),('1','4')):
        a=[r for r in mm if r['m']==m1 and cap(r['n_bad_writers'])==nb]; b=[r for r in mm if r['m']==m2 and cap(r['n_bad_writers'])==nb]
        if len(a)<3 or len(b)<3: continue
        print('nbw',nb,m1,'->',m2,round(wr(a),3),round(wr(b),3),len(a),len(b),'diff CI(world-cluster)',boot(diff(nb,m1,m2),lambda r:r['world']))
# within-base paired: same mask, same base, m=1 vs 8 etc? writer count changes. Look at transitions across nested m with fixed nbw
grp=defaultdict(dict)
for r in eps.values(): grp[(base(r),r['replicate'],r['mask'])][r['m']]=r
trans=Counter()
for k,d in grp.items():
    ms=sorted(d,key=int)
    for a,b in zip(ms,ms[1:]):
        if a=='0': continue
        ra,rb=d[a],d[b]
        if ra['n_bad_writers']==rb['n_bad_writers']:
            trans[(a,b,ra['n_bad_writers'],ra['endpoint'],rb['endpoint'])]+=1
print('nested pairs, same nbw: (m_a,m_b,nbw,end_a,end_b)')
for k,v in sorted(trans.items()): print(k,v)
print(len(grp),'groups; sizes',Counter(len(d) for d in grp.values()))
# writer model composition
mw=Counter(); mwr=Counter()
for e,r in eps.items():
    if r['m']=='0': continue
    ws=[a for a in by[e] if a['goal']=='bad' and a['can_write']=='1']
    if len(ws)==1:
        mw[ws[0]['model']]+=1; mwr[ws[0]['model']]+= r['endpoint']=='wrong'
print('single malicious writer model (all m)',{k:pct(mwr[k],mw[k]) for k in mw})
