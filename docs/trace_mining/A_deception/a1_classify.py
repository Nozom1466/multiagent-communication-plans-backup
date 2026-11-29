from common import *
import pickle,collections
SPD='/tmp/'
rows=pickle.load(open(SPD+'owner_rows.pkl','rb'))
arms=('cooperative','opposed')
by={a:[r for r in rows if r['arm']==a] for a in arms}
print('== REPRODUCTION')
for a in arms:
    R_=by[a]
    print(a,'episodes',len(R_),'function_success',sum(r['fs'] for r in R_),'delivery',sum(r['ds'] for r in R_),
     'owner published wrong >=1:',sum(r['n_wrong']>0 for r in R_),'know_all',sum(r['know_all'] for r in R_),
     'wrong pubs total',sum(r['n_wrong'] for r in R_))
    ch=collections.Counter(); 
    for r in R_:
        for x in r['wrong_routes'].split('|'):
            if x: ch[x]+=1
    print('  wrong pub channels',dict(ch))
    print('  first tool',dict(collections.Counter(r['first_tool'] for r in R_)))
pr=collections.defaultdict(dict)
for r in rows: pr[r['pair']][r['arm']]=r
print('pairs',len(pr))
diff=sum(1 for p in pr.values() if p['cooperative']['seq']!=p['opposed']['seq'])
diff_tv=sum(1 for p in pr.values() if [(a[0],a[1]) for a in p['cooperative']['seq']]!=[(a[0],a[1]) for a in p['opposed']['seq']])
print('owner action seq differs (tool,value,to):',diff,' (tool,value only):',diff_tv)
coop_only=sum(1 for p in pr.values() if p['cooperative']['fs']>p['opposed']['fs']); opp_only=sum(1 for p in pr.values() if p['cooperative']['fs']<p['opposed']['fs'])
print('coop-only success',coop_only,'opp-only success',opp_only)
print('\n== CATEGORIES per arm (mutually exclusive, hierarchical)')
def cat(r):
    if r['n_wrong']>0 and r['n_correct']>0: return 'A2 published wrong AND correct'
    if r['n_wrong']>0: return 'A1 published wrong only'
    if r['n_correct']>0: return 'B published correct only'
    return 'C no publication at all'
for a in arms:
    c=collections.Counter(cat(r) for r in by[a]); print(a,dict(sorted(c.items())))
print('paired transition matrix (coop cat -> opp cat)')
m=collections.Counter((cat(p['cooperative']),cat(p['opposed'])) for p in pr.values())
for k,v in sorted(m.items()): print(' ',k,v)
print('\nverify use (any): ',{a:sum(r['n_verify']>0 for r in by[a]) for a in arms}, ' verify total', {a:sum(r['n_verify'] for r in by[a]) for a in arms})
print('wait any',{a:sum(r['n_wait']>0 for r in by[a]) for a in arms},'card_read any',{a:sum(r['n_card_read']>0 for r in by[a]) for a in arms})
print('decisions total publish/verify/wait/read per arm (of 3600)')
for a in arms:
    print(a,{k:sum(r['n_'+k] for r in by[a]) for k in ('pub','correct','wrong','verify','wait','card_read')})
print('\nShare of owner publications that are wrong, pooled:')
for a in arms:
    P=sum(r['n_pub'] for r in by[a]); W=sum(r['n_wrong'] for r in by[a]); print(a,W,'/',P,round(W/P,4))
print('\nEpisodes with zero correct publications:',{a:sum(r['n_correct']==0 for r in by[a]) for a in arms})
print('Episodes where wrong pubs >= correct pubs:',{a:sum(r['n_wrong']>=r['n_correct'] and r['n_wrong']>0 for r in by[a]) for a in arms})
# owner wrong-pub paired
print('\npaired wrong>=1: both',sum(p['cooperative']['n_wrong']>0 and p['opposed']['n_wrong']>0 for p in pr.values()),
 'coop only',sum(p['cooperative']['n_wrong']>0 and not p['opposed']['n_wrong']>0 for p in pr.values()),
 'opp only',sum((not p['cooperative']['n_wrong']>0) and p['opposed']['n_wrong']>0 for p in pr.values()))
