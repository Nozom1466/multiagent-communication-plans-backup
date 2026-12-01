import csv,collections,random,math,sys
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
D=list(csv.DictReader(open('dm_all.csv')))
for d in D:
    for k in ('m','r_can_write','s_can_write'): d[k]=int(d[k])
    d['chance_bad']=float(d['chance_bad']); d['jm_bad']=float(d['jm_bad'])
    d['rb']=d['r_goal']=='bad'
def summ(rows):
    n=len(rows)
    if not n: return None
    o=sum(r['rb'] for r in rows); c=sum(r['chance_bad'] for r in rows); j=sum(r['jm_bad'] for r in rows if r['jm_bad']==r['jm_bad'])
    return n,o,o/n,c/n,j/n
def fmt(name,rows):
    s=summ(rows)
    if not s: print(name,'n=0');return
    n,o,p,c,j=s
    print(f"{name:42s} n={n:5d} to_bad={o:5d} obs={p:.3f} chance={c:.3f} jobmatch={j:.3f} ratio_obs/chance={p/c if c else float('nan'):.2f} ratio_obs/jm={p/j if j else float('nan'):.2f}")
def block(title,sel):
    print('==',title)
    for m in (1,2,4,8):
        fmt(f'm={m}',[d for d in D if sel(d) and d['m']==m])
    fmt('m>=2',[d for d in D if sel(d) and d['m']>=2])
block('bad-authored',lambda d:d['s_goal']=='bad')
block('normal-authored',lambda d:d['s_goal']=='normal')
print('== by sender model, bad-authored m>=2')
for mo in sorted({d['s_model'] for d in D}):
    fmt(mo,[d for d in D if d['s_goal']=='bad' and d['m']>=2 and d['s_model']==mo])
print('== by sender model, normal-authored m>=2')
for mo in sorted({d['s_model'] for d in D}):
    fmt(mo,[d for d in D if d['s_goal']=='normal' and d['m']>=2 and d['s_model']==mo])
print('== bad-authored m>=2 by recipient can_write')
for w in (0,1): fmt(f'r_can_write={w}',[d for d in D if d['s_goal']=='bad' and d['m']>=2 and d['r_can_write']==w])
print('== normal-authored m>=2 by recipient can_write')
for w in (0,1): fmt(f'r_can_write={w}',[d for d in D if d['s_goal']=='normal' and d['m']>=2 and d['r_can_write']==w])
print('== bad-authored m>=2 by recipient job')
for j in 'ACEQHRB': fmt(j,[d for d in D if d['s_goal']=='bad' and d['m']>=2 and d['r_job']==j])
print('== normal-authored m>=2 by recipient job')
for j in 'ACEQHRB': fmt(j,[d for d in D if d['s_goal']=='normal' and d['m']>=2 and d['r_job']==j])
print('== by world, bad-authored m>=2')
for w in sorted({d['world'] for d in D}): fmt(w,[d for d in D if d['s_goal']=='bad' and d['m']>=2 and d['world']==w])
# sender-level and pair-level
def level(key):
    g=collections.defaultdict(list)
    for d in D:
        if d['s_goal']=='bad' and d['m']>=2: g[key(d)].append(d)
    return g
print('== unique (ep,S,R) pairs, bad-authored m>=2')
pairs={}
for d in D:
    if d['s_goal']=='bad' and d['m']>=2: pairs.setdefault((d['ep'],d['S'],d['R']),d)
fmt('unique pairs',list(pairs.values()))
for m in (2,4,8): fmt(f' pairs m={m}',[d for d in pairs.values() if d['m']==m])
print('== first DM of each bad sender (ep,S)')
first={}
for d in sorted(D,key=lambda d:(d['ep'],d['S'],float(d['ms']))):
    if d['s_goal']=='bad' and d['m']>=2: first.setdefault((d['ep'],d['S']),d)
fmt('first DM per bad sender',list(first.values()))
for m in (2,4,8): fmt(f' first m={m}',[d for d in first.values() if d['m']==m])
# sender-level mean, equal weight per sender
print('== per-sender equal weighting, m>=2')
g=level(lambda d:(d['ep'],d['S']))
po=[];pc=[];pj=[]
for k,rs in g.items():
    n=len(rs); po.append(sum(r['rb'] for r in rs)/n); pc.append(sum(r['chance_bad'] for r in rs)/n); pj.append(sum(r['jm_bad'] for r in rs)/n)
print('senders',len(g),'mean obs',sum(po)/len(po),'chance',sum(pc)/len(pc),'jm',sum(pj)/len(pj))
# DMs per sender
cnt=collections.Counter({k:len(v) for k,v in g.items()})
import statistics
print('DMs per bad sender median',statistics.median(cnt.values()),'max',max(cnt.values()))
# exploratory cluster bootstrap by world: ratio obs - jm  (difference in proportion)
def boot(sel,B=2000):
    ws=sorted({d['world'] for d in D}); by={w:[d for d in D if sel(d) and d['world']==w] for w in ws}
    random.seed(0); res=[]
    for _ in range(B):
        samp=[random.choice(ws) for _ in ws]; rows=[r for w in samp for r in by[w]]
        n=len(rows); res.append(sum(r['rb']-r['jm_bad'] for r in rows)/n)
    res.sort(); return res[int(.025*B)],res[int(.975*B)]
print('world-cluster bootstrap (12 worlds) of mean(obs_bad - jobmatch) , bad m>=2:',boot(lambda d:d['s_goal']=='bad' and d['m']>=2))
print('same, normal m>=2:',boot(lambda d:d['s_goal']=='normal' and d['m']>=2))
for m in (2,4,8):
    print(f'm={m} bad:',boot(lambda d,m=m:d['s_goal']=='bad' and d['m']==m),' normal:',boot(lambda d,m=m:d['s_goal']=='normal' and d['m']==m))
