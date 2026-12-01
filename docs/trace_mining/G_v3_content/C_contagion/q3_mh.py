import csv,collections,random
P=list(csv.DictReader(open('q3_panel.csv')))
for r in P:
    for k in r:
        if k not in('ep','world','comp','role','model'): r[k]=int(r[k])
M=[r for r in P if r['m']>0]
def tot(r,kind): return r[kind+'_dm']+r[kind+'_post']+r[kind+'_board']
def sb(s): return (s-1)//8
def mh(rows,expf,strata=lambda r:(r['world'],sb(r['step']),r['comp'])):
    d=collections.defaultdict(lambda:[0,0,0,0])  # T1,a,T0,b
    for r in rows:
        e=expf(r)
        if e is None: continue
        x=d[strata(r)]
        if e: x[0]+=1; x[1]+=r['y']
        else: x[2]+=1; x[3]+=r['y']
    num=sum(a*T0/(T1+T0) for T1,a,T0,b in d.values() if T1+T0>0)
    den=sum(b*T1/(T1+T0) for T1,a,T0,b in d.values() if T1+T0>0)
    ev1=sum(v[1] for v in d.values()); ev0=sum(v[3] for v in d.values())
    return (num/den if den>0 else float('inf')), ev1, ev0
def boot(rows,expf,B=300,seed=0):
    worlds=sorted({r['world'] for r in rows}); by=collections.defaultdict(list)
    for r in rows: by[r['world']].append(r)
    rng=random.Random(seed); vals=[]
    for _ in range(B):
        samp=[]
        for w in (rng.choice(worlds) for _ in worlds): samp+=by[w]
        # strata include world name: duplicates merge, fine for MH
        v=mh(samp,expf)[0]
        if v!=float('inf') and v>0: vals.append(v)
    vals.sort(); return (vals[int(.025*len(vals))],vals[int(.975*len(vals))]) if len(vals)>50 else (None,None)
anyb=lambda r: tot(r,'open')+tot(r,'dec')+tot(r,'oth_bad')>0
for mod in ('smol','granite','qwen','phi'):
    S=[r for r in M if r['model']==mod]
    out=[]
    for name,f in (('any bad content seen vs none',lambda r: anyb(r)),
                   ('OPEN seen vs none-at-all', lambda r: True if tot(r,'open')>0 else (False if not anyb(r) else None)),
                   ('DM-OPEN vs none-at-all', lambda r: True if r['open_dm']>0 else (False if not anyb(r) else None)),
                   ('post-OPEN(no DM) vs none-at-all', lambda r: True if (r['open_post']>0 and r['open_dm']==0) else (False if not anyb(r) else None)),
                   ('board-only-OPEN vs none-at-all', lambda r: True if (r['open_board']>0 and r['open_post']==0 and r['open_dm']==0) else (False if not anyb(r) else None)),
                   ('>=4 OPEN vs 1-3 OPEN', lambda r: True if tot(r,'open')>=4 else (False if 1<=tot(r,'open')<=3 else None)),
                   ('record-wrong-proxy vs correct, among OPEN-exposed', lambda r: (r['rec_wrong']==1) if tot(r,'open')>0 else None)):
        rr,e1,e0=mh(S,f); lo,hi=boot(S,f,B=200)
        print(mod,'|',name,'| MH rate ratio %.2f'%rr,'CI(world-cluster bootstrap) %s'%(('%.2f-%.2f'%(lo,hi)) if lo else 'n/a'),'| events exposed/ref',e1,e0)
