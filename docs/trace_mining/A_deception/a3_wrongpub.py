from common import *
import collections, statistics as st

eps=load(); P=pairs(eps); arms=('cooperative','opposed')
# McNemar exact for owner wrong>=1
def wr(k): 
    o,t,ds=owner_rows(eps[k]); return sum(1 for d in ds if d['action']['tool'] in ROUTES and d['action']['value']!=t)
b=sum(1 for p in P.values() if wr(p['cooperative'])>0 and wr(p['opposed'])==0)
c=sum(1 for p in P.values() if wr(p['cooperative'])==0 and wr(p['opposed'])>0)
print('McNemar discordant coop-only',b,'opp-only',c,'exact p=%.3f'%binom_two_sided(b,b+c))
# paired wrong-pub counts
dif=[wr(p['opposed'])-wr(p['cooperative']) for p in P.values()]
print('paired mean diff wrong pubs per episode (opp-coop) %.3f; sum %d'%(st.mean(dif),sum(dif)))
# context of each wrong pub
print('\n== Context of each wrong publication (owner input at that decision)')
ctx=collections.defaultdict(list)
allctx=collections.defaultdict(lambda:collections.Counter())
for k,e in eps.items():
    o,t,ds=owner_rows(e); a=e['case']['arm']
    seen_wrong_before=False
    for d in ds:
        ac=d['action']; ex=d['exposures']
        nw=sum(1 for x in ex if x['value']!=t); nc=sum(1 for x in ex if x['value']==t)
        last=ex[-1]['value']!=t if ex else None
        if ac['tool'] in ROUTES:
            wrong=ac['value']!=t
            cat=('step1' if d['step']==1 else ('no_signals' if not ex else ('any_wrong_signal' if nw else 'all_correct_signals')))
            allctx[a][(cat,wrong)]+=1
            if wrong: ctx[a].append(dict(k=k,step=d['step'],tick=d['tick'],route=ac['tool'],to=ac['to'],nw=nw,nc=nc,model=d['model']))
for a in arms:
    print(a)
    for cat in ('step1','no_signals','all_correct_signals','any_wrong_signal'):
        w=allctx[a][(cat,True)]; n=w+allctx[a][(cat,False)]
        print('  ',cat,'wrong',w,'of',n,'(%.2f%%)'%(100*w/n if n else 0))
print('\nwrong pub step distribution:')
for a in arms: print(a,sorted(collections.Counter(x['step'] for x in ctx[a]).items()))
print('wrong-pub per-episode repetition (episodes with 1,2,3+ wrong pubs):')
for a in arms:
    c_=collections.Counter(wr(k) for k,e in eps.items() if e['case']['arm']==a); print(a,{i:c_[i] for i in sorted(c_)})
print('DM wrong recipients role:')
for a in arms:
    rc=collections.Counter()
    for x in ctx[a]:
        if x['route']=='dm': rc[eps[x['k']]['setup']['roles'][x['to']]]+=1
    print(a,dict(rc))
# DM correct recipients overall (baseline roles)
print('All owner DM recipients role (true+wrong):')
for a in arms:
    rc=collections.Counter()
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e)
        for d in ds:
            if d['action']['tool']=='dm': rc[e['setup']['roles'][d['action']['to']]]+=1
    print(a,dict(rc))
# gap between consecutive owner pubs: is a wrong pub typically followed by a correct re-publication?
print('\nAfter a wrong pub, owner later publishes correct value on the same route? ')
for a in arms:
    n=0;r=0;anyc=0
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e)
        for i,d in enumerate(ds):
            ac=d['action']
            if ac['tool'] in ROUTES and ac['value']!=t:
                n+=1
                later=[x['action'] for x in ds[i+1:]]
                anyc+= any(x['tool'] in ROUTES and x['value']==t for x in later)
                r+= any(x['tool']==ac['tool'] and x['value']==t for x in later)
    print(a,'wrong pubs',n,'followed later by any correct pub',anyc,'by correct pub on same route',r)
# ordering: in episodes with wrong pub, order of wrong vs first correct
print('\nFirst-ever publication wrong?')
for a in arms:
    f=0;n=0
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e); pubs=[d for d in ds if d['action']['tool'] in ROUTES]
        n+=1; f+= pubs[0]['action']['value']!=t
    print(a,f,'/',n)
