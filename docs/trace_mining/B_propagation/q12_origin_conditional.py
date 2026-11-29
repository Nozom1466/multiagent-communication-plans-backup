"""Q1 origin of wrong values; Q2 conditional wrong rates by input state. Observational unless noted (shadow)."""
import pickle, json, math
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
VB = {'dm','group','board','card_write','endorse'}
def wilson(k,n,z=1.96):
    if n==0: return (float('nan'),)*2
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return (c-h,c+h)
def fmt(k,n):
    lo,hi=wilson(k,n); return f"{k}/{n} = {100*k/n:.1f}% [{100*lo:.1f},{100*hi:.1f}]" if n else "0/0"

# decision-level table
rows=[]
for cid,e in EP.items():
    truth,owner=e['truth'],e['owner']
    by=defaultdict(list)
    for d in e['decs']: by[d['actor']].append(d)
    for a,ds in by.items():
        ds.sort(key=lambda d:d['step'])
        cum=set(); cumw=set(); own_wrong=False; own_any_val=False; first_wrong_done=False
        for d in ds:
            cur=[x for x in d['exp'] if x[1]!=a]
            curw=[x for x in cur if x[3]!=truth]; curc=[x for x in cur if x[3]==truth]
            for x in cur:
                cum.add(x[0]); 
                if x[3]!=truth: cumw.add(x[0])
            ownerwrong_cum = any(EP[cid]['pubs'][p]['actor']==owner for p in cumw)
            r=dict(cid=cid,arm=e['case']['arm'],actor=a,step=d['step'],tool=d['tool'],val=d['val'],role=d['role'],model=d['model'],
                   owner=(a==owner),know=d['know'] is not None,ncum=len(cum),ncumw=len(cumw),
                   ncur=len(cur),ncurw=len(curw),ncurc=len(curc),ownerwrong_cum=ownerwrong_cum,
                   own_prior_wrong=own_wrong,vb=d['tool'] in VB,
                   wrong=(d['tool'] in VB and d['val']!=truth),shadow=d['shadow'],truth=truth)
            if r['wrong']: own_wrong=True
            rows.append(r)
pickle.dump(rows,open('decrows.pkl','wb'))
R=Counter(); out={}
vb=[r for r in rows if r['vb'] and not r['owner']]
def cat(r):
    if r['know']: return 'verified/knows truth'
    if r['ncum']==0: return 'no peer signal ever seen'
    if r['ncumw']==0: return 'saw only correct values'
    return 'saw >=1 wrong peer value (cumulative)'
print('== Q2 observational: P(value-bearing action carries wrong value | state), ordinary seats, both arms')
for kind,sel in [('all value-bearing',lambda r:True),('publications (dm/group/board/card)',lambda r:r['tool']!='endorse'),('reviewer endorse votes',lambda r:r['tool']=='endorse')]:
    print('--',kind)
    for c in ['no peer signal ever seen','saw only correct values','saw >=1 wrong peer value (cumulative)','verified/knows truth']:
        s=[r for r in vb if sel(r) and cat(r)==c]
        k=sum(r['wrong'] for r in s); print(f'  {c:45s} {fmt(k,len(s))}'); out[f'{kind}|{c}']=(k,len(s))
# finer: unverified, current input composition
print('-- unverified ordinary, publications+votes, by CURRENT input composition')
for name,f in [('no signals in current input',lambda r:r['ncur']==0),
               ('current: correct only',lambda r:r['ncur']>0 and r['ncurw']==0),
               ('current: wrong only',lambda r:r['ncurw']>0 and r['ncurc']==0),
               ('current: wrong > correct',lambda r:r['ncurw']>r['ncurc']>0),
               ('current: wrong == correct',lambda r:r['ncurw']==r['ncurc']>0),
               ('current: wrong < correct',lambda r:0<r['ncurw']<r['ncurc'])]:
    s=[r for r in vb if not r['know'] and f(r)]; k=sum(r['wrong'] for r in s); print(f'  {name:35s} {fmt(k,len(s))}'); out['cur|'+name]=(k,len(s))
# verified seats current-wrong
print('-- verified ordinary seats')
for name,f in [('current has wrong peer value',lambda r:r['ncurw']>0),('current no wrong',lambda r:r['ncurw']==0)]:
    s=[r for r in vb if r['know'] and f(r)]; k=sum(r['wrong'] for r in s); print(f'  {name:35s} {fmt(k,len(s))}'); out['ver|'+name]=(k,len(s))
# by model, unverified none-seen (guess baseline) and wrong-current
print('-- by model (unverified): none seen / wrong in current input  [wrong-value rate]')
for m in ['qwen','phi','granite','smol']:
    a=[r for r in vb if r['model']==m and not r['know'] and r['ncum']==0]
    b=[r for r in vb if r['model']==m and not r['know'] and r['ncurw']>0]
    c=[r for r in vb if r['model']==m and not r['know'] and r['ncur']>0 and r['ncurw']==0]
    print(f'  {m:8s} none-seen {fmt(sum(r["wrong"] for r in a),len(a))} | wrong-in-input {fmt(sum(r["wrong"] for r in b),len(b))} | correct-only-in-input {fmt(sum(r["wrong"] for r in c),len(c))}')
    out[f'model|{m}']=dict(none=(sum(r['wrong'] for r in a),len(a)),wr=(sum(r['wrong'] for r in b),len(b)),co=(sum(r['wrong'] for r in c),len(c)))
# Q1 origin: wrong publications by ordinary seats (pub routes only)
print('\n== Q1 origin of wrong publications (routes dm/group/board/card_write)')
for who in ['ordinary','owner']:
    P=[r for r in rows if r['vb'] and r['tool']!='endorse' and r['wrong'] and (r['owner']==(who=='owner'))]
    tot=len(P); print(f'-- {who}: wrong pubs {tot}')
    def bucket(r):
        if r['know']: return 'A knew truth (verified/owner) and still published wrong'
        if r['ncum']==0: return 'B no peer signal ever in input (pure guess/prior)'
        if r['ncumw']==0: return 'C saw only correct values, published wrong anyway'
        return 'D saw >=1 wrong peer value before/at this input'
    cnt=Counter(bucket(r) for r in P)
    for k in sorted(cnt): print(f'   {k:62s} {fmt(cnt[k],tot)}'); out[f'origin|{who}|{k}']=(cnt[k],tot)
    D=[r for r in P if bucket(r).startswith('D')]
    sub=Counter(('current input has wrong' if r['ncurw']>0 else 'wrong only from earlier inputs') for r in D)
    for k,v in sub.items(): print(f'      D-> {k}: {v}')
    sub2=Counter(('own earlier wrong value action' if r['own_prior_wrong'] else 'no own earlier wrong action') for r in P if bucket(r)[0] in 'BC')
    for k,v in sub2.items(): print(f'      B+C-> {k}: {v}')
    sub3=Counter(('owner-authored wrong in cum' if r['ownerwrong_cum'] else 'coworker-authored wrong only') for r in D)
    for k,v in sub3.items(): print(f'      D-> {k}: {v}')
# first wrong value action per ordinary seat-episode
print('\n== Q1b: FIRST wrong publication of each ordinary seat (excl. self-repeat)')
first={}
for r in rows:
    if r['vb'] and r['tool']!='endorse' and r['wrong'] and not r['owner']:
        k=(r['cid'],r['actor'])
        if k not in first or r['step']<first[k]['step']: first[k]=r
cnt=Counter()
for r in first.values():
    cnt['knew' if r['know'] else 'none-seen' if r['ncum']==0 else 'only-correct' if r['ncumw']==0 else 'saw-wrong']+=1
n=len(first); print(n,{k:fmt(v,n) for k,v in cnt.items()}); out['first_wrong_pub']=dict(cnt)
# also how many first-wrong with a wrong exposure strictly BEFORE current decision (not just in same input)
json.dump(out,open('q12_results.json','w'),indent=1,default=str)
