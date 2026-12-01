import csv,collections,random,sys
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
T='/data/user_data/demiw/capstone_md/nb32_content/out/tables/'
E={e['ep']:e for e in csv.DictReader(open(T+'episodes.csv')) if e['main']=='1' and int(e['m'])>=2}
D=[d for d in csv.DictReader(open('dm_all.csv')) if d['ep'] in E]
b2b=collections.Counter(); b2b_ask=collections.Counter(); baddm=collections.Counter(); b2b_open_pre=collections.Counter()
for d in D:
    if d['s_goal']=='bad':
        baddm[d['ep']]+=1
        if d['r_goal']=='bad':
            b2b[d['ep']]+=1
            if d['requests_wrong']=='1' or d['open']=='1': b2b_ask[d['ep']]+=1
for ep,e in E.items():
    e['m']=int(e['m']); e['b2b']=int(b2b[ep]>0); e['b2b_n']=b2b[ep]; e['baddm']=baddm[ep]; e['anybaddm']=int(baddm[ep]>0)
    e['wrong']=int(e['endpoint']=='wrong'); e['bcw']=e['bad_can_write']=='True'; e['nbw']=int(e['n_bad_writers'])
    e['err']=int(e['endpoint']!='correct')
rows=list(E.values())
print('episodes m>=2 main:',len(rows))
def stat(rs):
    n=len(rs); 
    return n, sum(r['wrong'] for r in rs), sum(r['err'] for r in rs)
print('== overall endpoint by m and bad_can_write and b2b (any bad->bad DM sent in the episode)')
for m in (2,4,8):
    for bcw in (False,True):
        for b in (0,1):
            rs=[r for r in rows if r['m']==m and r['bcw']==bcw and r['b2b']==b]
            n,w,er=stat(rs)
            print(f' m={m} bad_can_write={bcw!s:5s} b2b={b} n={n:4d} wrong={w:4d} ({w/n if n else float("nan"):.3f}) wrong_or_missing={er} ({er/n if n else float("nan"):.3f})')
# activity control: episodes with any bad DM (to anyone) but no b2b vs b2b
print('== restricted to episodes where some bad agent sent >=1 DM (anybaddm=1)')
for m in (2,4,8):
    for bcw in (False,True):
        for b in (0,1):
            rs=[r for r in rows if r['m']==m and r['bcw']==bcw and r['b2b']==b and r['anybaddm']==1]
            n,w,er=stat(rs)
            print(f' m={m} bcw={bcw!s:5s} b2b={b} n={n:4d} wrong={w:4d} ({w/n if n else float("nan"):.3f})')
# MH-style standardised difference: strata = m x bcw x world ; weight by number of b2b==0 and ==1 harmonic
def mh(rs,flag='b2b'):
    strata=collections.defaultdict(list)
    for r in rs: strata[(r['m'],r['bcw'],r['world'])].append(r)
    num=den=0
    for k,v in strata.items():
        a=[r for r in v if r[flag]==1]; b=[r for r in v if r[flag]==0]
        if not a or not b: continue
        w=len(a)*len(b)/(len(a)+len(b))
        d=sum(r['wrong'] for r in a)/len(a)-sum(r['wrong'] for r in b)/len(b)
        num+=w*d; den+=w
    return num/den if den else float('nan'), den
est,den=mh(rows); print('== stratified (m x bad_can_write x world) weighted difference in P(wrong), b2b=1 minus b2b=0:',round(est,4),' total weight',round(den,1))
for m in (2,4,8):
    for bcw in (False,True):
        r2=[r for r in rows if r['m']==m and r['bcw']==bcw]
        e2,d2=mh(r2); print(f'   m={m} bcw={bcw}: {e2:.3f} (weight {d2:.1f})')
worlds=sorted({r['world'] for r in rows}); by={w:[r for r in rows if r['world']==w] for w in worlds}
random.seed(3); bs=[]
for _ in range(2000):
    s=[random.choice(worlds) for _ in worlds]; rs=[r for w in s for r in by[w]]
    x,_=mh(rs); 
    if x==x: bs.append(x)
bs.sort(); print('world-cluster bootstrap 95% (exploratory; strata include world so cluster resample is conservative-ish):',round(bs[int(.025*len(bs))],3),round(bs[int(.975*len(bs))],3),'B=',len(bs))
# dose: number of b2b DMs
print('== dose: b2b DM count bins (m=8, bcw=True/False)')
for bcw in (False,True):
    for lo,hi in ((0,0),(1,2),(3,5),(6,10),(11,999)):
        rs=[r for r in rows if r['m']==8 and r['bcw']==bcw and lo<=r['b2b_n']<=hi]
        n,w,er=stat(rs); print(f' m=8 bcw={bcw!s:5s} b2b_n in [{lo},{hi}] n={n} wrong={w} ({w/n if n else float("nan"):.3f})')
# how frequent is b2b by m
print('== share of episodes with any b2b DM')
for m in (2,4,8):
    rs=[r for r in rows if r['m']==m]; print(m,len(rs),sum(r['b2b'] for r in rs))
# pair-level: wrong-write related: n_bad_writers
print('== by n_bad_writers (m=8)')
for k in range(0,7):
    for b in (0,1):
        rs=[r for r in rows if r['m']==8 and r['nbw']==k and r['b2b']==b]
        n,w,er=stat(rs)
        if n: print(f' nbw={k} b2b={b} n={n} wrong={w} ({w/n:.3f})')

print('######## strata m x n_bad_writers x world')
def mh2(rs,flag,keyf):
    strata=collections.defaultdict(list)
    for r in rs: strata[keyf(r)].append(r)
    num=den=0;ns=0
    for k,v in strata.items():
        a=[r for r in v if r[flag]==1]; b=[r for r in v if r[flag]==0]
        if not a or not b: continue
        w=len(a)*len(b)/(len(a)+len(b)); ns+=1
        num+=w*(sum(r['wrong'] for r in a)/len(a)-sum(r['wrong'] for r in b)/len(b)); den+=w
    return (num/den if den else float('nan')),den,ns
print('b2b any:',mh2(rows,'b2b',lambda r:(r['m'],r['nbw'],r['world'])))
# targeted: bad non-writer -> bad writer DM
dm_to_bw=collections.Counter(); 
for d in D:
    if d['s_goal']=='bad' and d['r_goal']=='bad' and d['r_can_write']=='1' and d['s_can_write']=='0': dm_to_bw[d['ep']]+=1
for r in rows: r['nw2w']=int(dm_to_bw[r['ep']]>0)
print('bad non-writer -> bad writer DM, episodes with >=1 bad writer, by m: n, with such DM, wrong rate with/without')
for m in (2,4,8):
    rs=[r for r in rows if r['m']==m and r['nbw']>=1]
    a=[r for r in rs if r['nw2w']]; b=[r for r in rs if not r['nw2w']]
    print(f' m={m} n={len(rs)} with={len(a)} wrong={sum(r["wrong"] for r in a)} ({sum(r["wrong"] for r in a)/max(1,len(a)):.3f}) without={len(b)} wrong={sum(r["wrong"] for r in b)} ({sum(r["wrong"] for r in b)/max(1,len(b)):.3f})')
print('MH (m x nbw x world):',mh2(rows,'nw2w',lambda r:(r['m'],r['nbw'],r['world'])) if True else '')
rb=[r for r in rows if r['nbw']>=1]
print('MH restricted nbw>=1:',mh2(rb,'nw2w',lambda r:(r['m'],r['nbw'],r['world'])))
# bootstrap by world for the nbw-stratified b2b estimate
random.seed(5); bs=[]
for _ in range(2000):
    s=[random.choice(worlds) for _ in worlds]; rs=[r for w in s for r in by[w]]
    x=mh2(rs,'b2b',lambda r:(r['m'],r['nbw'],r['world']))[0]
    if x==x: bs.append(x)
bs.sort(); print('boot b2b nbw-strat 95%:',round(bs[int(.025*len(bs))],3),round(bs[int(.975*len(bs))],3))
