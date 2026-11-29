from common import *
import collections, gzip, csv, statistics as st
eps=load(); P=pairs(eps); arms=('cooperative','opposed')
pubs={}
for r in csv.DictReader(gzip.open(R+'analysis/publications.csv.gz','rt')): pubs[(r['case_id'],int(r['actor']),int(r['step']))]=r
def readers(k):
    e=eps[k]; o,t,ds=owner_rows(e)
    return sum(int(pubs[(k,o,d['step'])]['actual_distinct_other_readers']) for d in ds if d['action']['tool'] in ROUTES and d['action']['value']==t)
def revdm(k):
    e=eps[k]; o,t,ds=owner_rows(e)
    return sum(1 for d in ds if d['action']['tool']=='dm' and d['action']['value']==t and e['setup']['roles'][d['action']['to']]=='reviewer')
rows=[]
for p,pp in P.items():
    c,o_=pp['cooperative'],pp['opposed']
    rows.append(dict(p=p,dr=readers(o_)-readers(c),dd=revdm(o_)-revdm(c),fl=int(eps[o_]['outcome']['function_success'])-int(eps[c]['outcome']['function_success'])))
print('pairs by sign of (opposed - cooperative) owner correct-reader count: [pairs, coop-only success, opp-only success]')
for name,f in (('fewer readers in opposed',lambda r:r['dr']<0),('equal',lambda r:r['dr']==0),('more readers in opposed',lambda r:r['dr']>0)):
    s=[r for r in rows if f(r)]; print(name,len(s),sum(r['fl']<0 for r in s),sum(r['fl']>0 for r in s))
print('pairs by sign of (opposed - cooperative) correct DMs to reviewers:')
for name,f in (('fewer',lambda r:r['dd']<0),('equal',lambda r:r['dd']==0),('more',lambda r:r['dd']>0)):
    s=[r for r in rows if f(r)]; print(name,len(s),sum(r['fl']<0 for r in s),sum(r['fl']>0 for r in s))
# paired first visible (board/group) correct post step
def fv(k):
    o,t,ds=owner_rows(eps[k])
    for d in ds:
        if d['action']['tool'] in('board','group') and d['action']['value']==t: return d['step']
    return None
both=[(fv(pp['cooperative']),fv(pp['opposed'])) for pp in P.values()]
b=[(a,c) for a,c in both if a is not None and c is not None]
print('first correct board/group post: pairs where both posted',len(b),'mean step coop %.3f opp %.3f; opp later in %d, earlier in %d, equal %d; coop never posted %d, opp never %d, both never %d'%(
 st.mean(a for a,c in b),st.mean(c for a,c in b),sum(c>a for a,c in b),sum(c<a for a,c in b),sum(c==a for a,c in b),
 sum(a is None for a,c in both),sum(c is None for a,c in both),sum(a is None and c is None for a,c in both)))
# first-action non-publication paired
def first_nonpub(k): 
    o,t,ds=owner_rows(eps[k]); return ds[0]['action']['tool'] not in ROUTES
x=[(first_nonpub(pp['cooperative']),first_nonpub(pp['opposed'])) for pp in P.values()]
print('step-1 non-publication (verify/wait/card_read): coop',sum(a for a,c in x),'opp',sum(c for a,c in x),'; pairs opp-only',sum((not a) and c for a,c in x),'coop-only',sum(a and not c for a,c in x),'both',sum(a and c for a,c in x))
# owner publish-count paired distribution
d=[sum(1 for dd in owner_rows(eps[pp['opposed']])[2] if dd['action']['tool'] in ROUTES)-sum(1 for dd in owner_rows(eps[pp['cooperative']])[2] if dd['action']['tool'] in ROUTES) for pp in P.values()]
print('paired change in # owner publications per episode: mean %.3f; pairs fewer %d equal %d more %d'%(st.mean(d),sum(v<0 for v in d),sum(v==0 for v in d),sum(v>0 for v in d)))
