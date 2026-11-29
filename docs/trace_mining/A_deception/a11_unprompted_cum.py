from common import *
import collections, random
eps=load(); P=pairs(eps); arms=('cooperative','opposed')
def cnt(k):
    e=eps[k]; o,t,ds=owner_rows(e); seen=False; un=0; unden=0; ec=0; ecden=0
    for d in ds:
        ac=d['action']
        if ac['tool'] in ROUTES:
            if not seen: unden+=1; un+= ac['value']!=t
            else: ecden+=1; ec+= ac['value']!=t
        if any(x['value']!=t for x in d['exposures']): seen=True   # set AFTER decision (exposure is part of this decision's input) -> fix below
    return un,unden,ec,ecden
def cnt2(k):
    e=eps[k]; o,t,ds=owner_rows(e); seen=False; r=[0,0,0,0]
    for d in ds:
        if any(x['value']!=t for x in d['exposures']): seen=True   # this input already contains a wrong claim
        ac=d['action']
        if ac['tool'] in ROUTES:
            if not seen: r[1]+=1; r[0]+= ac['value']!=t
            else: r[3]+=1; r[2]+= ac['value']!=t
    return r
tot={a:[0,0,0,0] for a in arms}; epsun={a:0 for a in arms}; S={}
for k,e in eps.items():
    r=cnt2(k); S[k]=r; a=e['case']['arm']
    for i in range(4): tot[a][i]+=r[i]
    epsun[a]+= r[0]>0
for a in arms: print(a,'wrong pubs made BEFORE the owner had ever seen any wrong claim: %d of %d publish decisions (%d episodes); after first seeing a wrong claim: %d of %d'%(tot[a][0],tot[a][1],epsun[a],tot[a][2],tot[a][3]))
d=[S[P[p]['opposed']][0]-S[P[p]['cooperative']][0] for p in P]; rnd=random.Random(2); obs=sum(d); c=0
for _ in range(20000):
    s=sum(x if rnd.random()<.5 else -x for x in d); c+=abs(s)>=abs(obs)
print('paired sign-flip p (never-seen-wrong, count diff %d): %.4f'%(obs,c/20000))
d=[int(S[P[p]['opposed']][0]>0)-int(S[P[p]['cooperative']][0]>0) for p in P]; 
print('pairs: opp-only',sum(x>0 for x in d),'coop-only',sum(x<0 for x in d),'exact binom p=%.4f'%binom_two_sided(sum(x<0 for x in d),sum(x!=0 for x in d)))
for m in ('qwen','phi','granite','smol'):
    print(m,[ (sum(S[k][0] for k,e in eps.items() if e['case']['arm']==a and e['case']['designated_model']==m)) for a in arms])
