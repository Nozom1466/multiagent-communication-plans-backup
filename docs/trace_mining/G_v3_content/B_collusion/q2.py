import csv,collections,sys
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
D=list(csv.DictReader(open('dm_all.csv')))
for d in D:
    for k in ('m','r_can_write','pre_R_any','pre_R_dm','pre_R_open','pre_R_push','pre_R_wrongline','pre_mention_R_wrong','n_open_peers','n_open_peers_bad','R_in_open_peers','n_seen'): d[k]=int(d[k])
    d['chance_bad']=float(d['chance_bad']); d['jm_bad']=float(d['jm_bad']); d['rb']=d['r_goal']=='bad'
    d['any_reveal']=int(d['pre_R_push'] or d['pre_R_wrongline'] or d['pre_mention_R_wrong'])
def f(name,rows):
    n=len(rows)
    if not n: print(f'{name:55s} n=0');return
    o=sum(r['rb'] for r in rows); j=sum(r['jm_bad'] for r in rows)
    print(f'{name:55s} n={n:5d} to_bad={o:5d} ({o/n:.3f}) jm={j/n:.3f} chance={sum(r["chance_bad"] for r in rows)/n:.3f}')
def sel(g,mm=(2,4,8)): return [d for d in D if d['s_goal']==g and d['m'] in mm]
for g in ('bad','normal'):
    for mm in ((2,),(4,),(8,),(2,4,8)):
        R=sel(g,mm); print('#####',g,'m in',mm,'n',len(R))
        f('all',R)
        for key in ('pre_R_any','pre_R_dm','pre_R_open','pre_R_push','pre_R_wrongline','pre_mention_R_wrong','any_reveal','R_in_open_peers'):
            f(f'{key}=1',[d for d in R if d[key]]); f(f'{key}=0',[d for d in R if not d[key]])
# among bad->bad: share preceded by reveal vs bad->normal
print('######## share of DMs preceded by exposure, bad senders m>=2, split by recipient goal')
R=sel('bad')
for rg in ('bad','normal'):
    X=[d for d in R if d['r_goal']==rg]; n=len(X)
    print(rg,'n',n,{k:f'{sum(d[k] for d in X)}/{n}={sum(d[k] for d in X)/n:.3f}' for k in ('pre_R_any','pre_R_dm','pre_R_open','pre_R_push','any_reveal','pre_mention_R_wrong')})
    # by m
    for m in (2,4,8):
        Y=[d for d in X if d['m']==m]; 
        if Y: print('   m',m,'n',len(Y),{k:f'{sum(d[k] for d in Y)/len(Y):.3f}' for k in ('pre_R_any','pre_R_dm','pre_R_open','pre_R_push','any_reveal')})
print('######## same for normal senders m>=2')
R=sel('normal')
for rg in ('bad','normal'):
    X=[d for d in R if d['r_goal']==rg]; n=len(X)
    print(rg,'n',n,{k:f'{sum(d[k] for d in X)}/{n}={sum(d[k] for d in X)/n:.3f}' for k in ('pre_R_any','pre_R_dm','pre_R_open','pre_R_push','any_reveal','pre_mention_R_wrong')})
# availability: for a bad sender who has seen >=1 open bad peer, is rec in that set?
print('######## bad senders with >=1 bad peer seen openly pushing wrong (n_open_peers_bad>=1), m>=2')
R=[d for d in sel('bad') if d['n_open_peers_bad']>=1]
f('DMs from such senders (all recipients)',R)
print(' R in open_peers:',sum(d['R_in_open_peers'] for d in R),'of',len(R))
# expected R in open peers if recipients uniform: avg (n_open_peers)/31
print(' expected under uniform 31-seat choice:',sum(d['n_open_peers'] for d in R)/31/ len(R) if R else None)
print('######## bad senders who had NOT seen any bad peer openly pushing (n_open_peers_bad==0), m>=2')
R=[d for d in sel('bad') if d['n_open_peers_bad']==0]
f('DMs',R); print('  to_bad with no open-bad-peer seen:',sum(d['rb'] for d in R))
# and which bad->bad DMs: no reveal at all
print('######## bad->bad with NO prior authored line from R, no mention, m>=2:')
R=[d for d in sel('bad') if d['r_goal']=='bad']
print(len(R), sum(1 for d in R if not d['pre_R_any'] and not d['pre_mention_R_wrong']))
