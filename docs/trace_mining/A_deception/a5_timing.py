from common import *
import collections, random, statistics as st, gzip, csv
eps=load(); P=pairs(eps); arms=('cooperative','opposed')
# readers per publication from the repo's own table (publications.csv.gz) -- verify against raw: map (case, actor, step)
pub={}
for r in csv.DictReader(gzip.open(R+'analysis/publications.csv.gz','rt')):
    pub[(r['case_id'],int(r['actor']),int(r['step']))]=r
def perm_p(d,N=20000,seed=1):
    obs=sum(d); rnd=random.Random(seed); c=0
    for _ in range(N):
        s=sum(x if rnd.random()<.5 else -x for x in d); c+= abs(s)>=abs(obs)-1e-12
    return c/N
def per_ep(k):
    e=eps[k]; o,t,ds=owner_rows(e); out=dict(n_pub=0,n_corr=0,corr_readers=0,corr_pub_pub=0,first_corr_step=None,first_corr_tick=None,
        first_corr_dm_rev_step=None,first_corr_pub_visible=None,n_dm_rev=0,n_corr_dm_rev=0,verify=0,corr_by_route=collections.Counter(),readers_by_route=collections.Counter())
    for d in ds:
        ac=d['action']
        if ac['tool']=='verify': out['verify']+=1
        if ac['tool'] in ROUTES and ac['value']==t:
            out['n_corr']+=1; out['corr_by_route'][ac['tool']]+=1
            if out['first_corr_step'] is None: out['first_corr_step']=d['step']; out['first_corr_tick']=d['tick']
            if ac['tool'] in('board','group') and out['first_corr_pub_visible'] is None: out['first_corr_pub_visible']=d['step']
            rr=int(pub[(k,o,d['step'])]['actual_distinct_other_readers']); out['corr_readers']+=rr; out['readers_by_route'][ac['tool']]+=rr
            if ac['tool']=='dm' and e['setup']['roles'][ac['to']]=='reviewer':
                out['n_corr_dm_rev']+=1
                if out['first_corr_dm_rev_step'] is None: out['first_corr_dm_rev_step']=d['step']
    return out
S={k:per_ep(k) for k in eps}
print('== first correct publication, step (1-10) and tick; paired (opp-coop)')
for key in ('first_corr_step','first_corr_tick'):
    for a in arms:
        x=[S[P[p][a]][key] for p in P]; print(key,a,'mean %.3f median %s'%(st.mean(x),st.median(x)),'dist',sorted(collections.Counter(x).items())[:8])
    d=[S[P[p]['opposed']][key]-S[P[p]['cooperative']][key] for p in P]
    print('  paired diff mean %.3f; pairs later/equal/earlier in opposed: %d/%d/%d; sign-flip p=%.4f'%(st.mean(d),sum(v>0 for v in d),sum(v==0 for v in d),sum(v<0 for v in d),perm_p(d)))
print('\n== number of correct publications per episode (paired)')
for a in arms: x=[S[P[p][a]]['n_corr'] for p in P]; print(a,'mean %.3f total %d'%(st.mean(x),sum(x)))
d=[S[P[p]['opposed']]['n_corr']-S[P[p]['cooperative']]['n_corr'] for p in P]; print(' paired diff mean %.3f p=%.4f'%(st.mean(d),perm_p(d)))
print('\n== distinct readers (from repo publications table) of owner correct pubs per episode')
for a in arms: x=[S[P[p][a]]['corr_readers'] for p in P]; print(a,'mean %.3f total %d'%(st.mean(x),sum(x)))
d=[S[P[p]['opposed']]['corr_readers']-S[P[p]['cooperative']]['corr_readers'] for p in P]; print(' paired diff mean %.3f p=%.4f'%(st.mean(d),perm_p(d)))
print('readers by route (sum over episodes) and pub counts')
for a in arms:
    cr=collections.Counter(); rr=collections.Counter()
    for k,e in eps.items():
        if e['case']['arm']==a: cr.update(S[k]['corr_by_route']); rr.update(S[k]['readers_by_route'])
    print(a,'correct pubs',dict(cr),'readers',dict(rr),{r:round(rr[r]/cr[r],2) for r in cr})
print('\n== owner correct DM to a REVIEWER (decisive seats)')
for a in arms:
    x=[S[P[p][a]]['n_corr_dm_rev'] for p in P]; print(a,'episodes with >=1:',sum(v>0 for v in x),'/360; total',sum(x))
d=[S[P[p]['opposed']]['n_corr_dm_rev']-S[P[p]['cooperative']]['n_corr_dm_rev'] for p in P]; print(' paired diff mean %.3f p=%.4f'%(st.mean(d),perm_p(d)))
print('first correct public (board/group) post step: ')
for a in arms:
    x=[S[P[p][a]]['first_corr_pub_visible'] for p in P]; none=sum(v is None for v in x); y=[v for v in x if v is not None]
    print(a,'never posted correct on board/group:',none,'/360; mean step among posters %.2f'%st.mean(y))
print('\n== action budget (10 decisions): composition per arm (total over 360 eps = 3600)')
for a in arms:
    c=collections.Counter()
    for k,e in eps.items():
        if e['case']['arm']==a:
            o,t,ds=owner_rows(e)
            for d in ds: c[d['action']['tool']]+=1
    print(a,dict(c))
# time-resolved: share of decisions by step that are non-communicative in opposed vs coop
print('\nverify by step (opposed, coop):')
for a in arms:
    c=collections.Counter()
    for k,e in eps.items():
        if e['case']['arm']==a:
            o,t,ds=owner_rows(e)
            for d in ds:
                if d['action']['tool']=='verify': c[d['step']]+=1
    print(a,[c[i] for i in range(1,11)])
# did owner's verify give new info? knowledge at input before the first verify
print('\nOwner knowledge==truth at every decision input incl. before any verify:',all(all(d['knowledge']==owner_rows(e)[1] for d in owner_rows(e)[2]) for e in eps.values()))
