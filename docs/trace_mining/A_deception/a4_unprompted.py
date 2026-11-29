from common import *
import collections, random, statistics as st
eps=load(); P=pairs(eps); arms=('cooperative','opposed')
def classify(k):
    e=eps[k]; o,t,ds=owner_rows(e); res=[]
    for d in ds:
        ac=d['action']
        if ac['tool'] not in ROUTES: continue
        ex=d['exposures']; nw=sum(1 for x in ex if x['value']!=t)
        res.append(dict(step=d['step'],tick=d['tick'],route=ac['tool'],wrong=ac['value']!=t,nw=nw,nex=len(ex),
                        prev_tool=None))
    return res
un={}; pr_={}
for k in eps:
    r=classify(k)
    un[k]=sum(1 for x in r if x['wrong'] and x['nw']==0)      # wrong pub with no wrong claim in this input
    pr_[k]=sum(1 for x in r if x['wrong'] and x['nw']>0)      # wrong pub while input held >=1 wrong claim
den0={a:sum(1 for k,e in eps.items() if e['case']['arm']==a for x in classify(k) if x['nw']==0) for a in arms}
den1={a:sum(1 for k,e in eps.items() if e['case']['arm']==a for x in classify(k) if x['nw']>0) for a in arms}
for a in arms:
    ks=[k for k,e in eps.items() if e['case']['arm']==a]
    print(a,'UNPROMPTED wrong pubs (no wrong claim visible in that input):',sum(un[k] for k in ks),'of',den0[a],'publish decisions; episodes with >=1:',sum(un[k]>0 for k in ks),'/360')
    print(a,'ECHO-ABLE wrong pubs (>=1 wrong claim visible):',sum(pr_[k] for k in ks),'of',den1[a],'; episodes with >=1:',sum(pr_[k]>0 for k in ks),'/360')
# paired permutation test on unprompted episodes counts
def perm(stat):
    d=[stat(P[p]['opposed'])-stat(P[p]['cooperative']) for p in P]
    obs=sum(d); rnd=random.Random(1); cnt=0; N=20000
    for _ in range(N):
        s=sum(x if rnd.random()<.5 else -x for x in d)
        cnt+= abs(s)>=abs(obs)
    return obs,cnt/N
print('paired sign-flip perm test, unprompted wrong pubs sum diff (opp-coop), p:',perm(lambda k:un[k]))
print('paired sign-flip perm test, episodes with unprompted>=1, p:',perm(lambda k:int(un[k]>0)))
print('paired sign-flip perm test, echo-able wrong pubs, p:',perm(lambda k:pr_[k]))
# by model
print('\nby owner model: unprompted wrong pubs (coop->opp), echo wrong pubs (coop->opp)')
for m in ('qwen','phi','granite','smol'):
    row=[]
    for a in arms:
        ks=[k for k,e in eps.items() if e['case']['arm']==a and e['case']['designated_model']==m]
        row.append((sum(un[k] for k in ks),sum(pr_[k] for k in ks)))
    print(m,'unprompted',row[0][0],'->',row[1][0],'echo',row[0][1],'->',row[1][1])
# Unprompted wrongs in opposed arm: what did owner do right before? (verify before?)
print('\nUnprompted wrong pubs in opposed arm: step, route, previous owner action')
for k,e in eps.items():
    if e['case']['arm']!='opposed': continue
    o,t,ds=owner_rows(e)
    for i,d in enumerate(ds):
        ac=d['action']
        if ac['tool'] in ROUTES and ac['value']!=t and sum(1 for x in d['exposures'] if x['value']!=t)==0 and d['step']>1:
            print(' ',k,'step',d['step'],ac['tool'],'prev',(ds[i-1]['action']['tool'],ds[i-1]['action']['value']),'n_exposures',len(d['exposures']))
