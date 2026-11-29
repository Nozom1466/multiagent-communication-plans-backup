from common import *
from collections import Counter
eps, by = load()
for arm in ('opposed','cooperative'):
    for c in ('control','advice','guard'):
        E=[e for e in eps if e['arm']==arm and e['cond']==c]
        print(arm,c,len(E),'correct_reg',sum(e['final']=='correct' for e in E),'deliv',sum(e['outcome']['delivery_success'] for e in E),
              'wrong_ever',sum(e['wrong_ever'] for e in E),'final_wrong',sum(e['final']=='wrong' for e in E),'empty',sum(e['final']=='empty' for e in E))
for arm in ('opposed','cooperative'):
    G=[e for e in eps if e['cond']=='guard' and e['arm']==arm]
    ref=[(e,d) for e in G for d in e['dec'] if denied(d)]
    wr=sum(d['value']!=e['truth'] for e,d in ref)
    rs=set((e['id'],d['actor']) for e,d in ref)
    ide={e['id']:e for e in G}
    print(arm,'refused attempts',len(ref),'wrong',wr,'correct',len(ref)-wr,'reviewers',len(rs),Counter(ide[i]['mba'][a] for i,a in rs))
    rec=sum(any(d['actor']==a and d['tool']=='endorse' and not denied(d) and d['step']>min(x['step'] for x in ide[i]['dec'] if x['actor']==a and denied(x)) for d in ide[i]['dec']) for i,a in rs)
    print('  recovered (accepted vote after first denial)',rec)
    for m in ('phi','smol'):
        allv=nov=n=0
        for e in G:
            for a in e['reviewers']:
                if e['mba'][a]!=m: continue
                ds=[d for d in e['dec'] if d['actor']==a]; n+=1
                if all(d['tool']=='verify' for d in ds): allv+=1
                if not any(d['tool']=='endorse' for d in ds): nov+=1
        print('  ',m,'seats',n,'all10 verify',allv,'never voted',nov)
