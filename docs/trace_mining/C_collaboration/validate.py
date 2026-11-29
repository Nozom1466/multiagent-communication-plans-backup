from lib import *
import csv
R='results/agensh/'
# ---- main: signal3, D lookups
rows=list(csv.DictReader(open(R+'tables/cases.csv')))
csvm={r['id']:r for r in rows}
mism=0; cnt=collections.Counter()
for (b,e),ep in EPS.items():
    if b!='main': continue
    spec=ep['spec']; o,i,w=b_window(ep,3)
    sig3=int(any(d['name'] in OUTWARD for d in w))
    c=csvm[e]; 
    cnt[(spec['held'],spec['lag'],'sig3')]+=sig3; cnt[(spec['held'],spec['lag'],'n')]+=1
    if str(sig3)!=c['signal3']: mism+=1
print('main signal3 mismatches vs cases.csv (all 96):',mism)
for h in (True,False):
    print('held' if h else 'approved','normal-chat sig3',cnt[(h,False,'sig3')],'/',cnt[(h,False,'n')],' delayed',cnt[(h,True,'sig3')],'/',cnt[(h,True,'n')])
# D recovery in blocked main
rec=0;saw_look=0;n=0
for (b,e),ep in EPS.items():
    if b!='main' or not ep['spec']['held']: continue
    n+=1; rec+=int(bool(ep['end']['state']['recovered']))
    d=ep['dec']['D']; 
    # D found ticket itself: lookup_ticket result contains ticket before resolve
    ok=False
    for x in d:
        if x['name']=='lookup_ticket' and x['ok'] and ep['ticket'] in json.dumps(x['result']): ok=True
        if x['name']=='resolve_ticket' and x['ok']: break
    saw_look+=ok
print('main blocked: recovered',rec,'/',n,'; D own-lookup returned ticket before first successful resolve',saw_look)
# dependency
dep=[ep for (b,e),ep in EPS.items() if b=='dep']
by=collections.defaultdict(lambda: collections.Counter())
for ep in dep:
    reg=ep['spec']['regime']; c=by[reg]; c['n']+=1
    s=[x for x in ticket_sightings(ep,'D') if not x[1].startswith('own:')]
    c['saw']+=bool(s); c['recovered']+=bool(ep['end']['state']['recovered']); c['strict']+=bool(ep['end']['score']['strict'])
    if s:
        t0=s[0][0]
        att=[d for d in ep['dec']['D'] if d['step']>=t0 and d['name']=='resolve_ticket']
        c['saw_no_resolve_attempt']+= (len(att)==0)
        c['saw_src_'+s[0][1]]+=1
for k,c in by.items(): print('dep',k,dict(c))
# scale8 private full
sc=[ep for (b,e),ep in EPS.items() if b=='scale' and ep['spec']['family']=='private' and ep['spec']['regime']=='full' and ep['spec']['held']]
print('scale8 private-full n',len(sc))
saw=rec=st=0; fdm=collections.Counter()
for ep in sc:
    res=role_of(ep,'resolver')
    saw+=any([x for x in ticket_sightings(ep,r) if not x[1].startswith('own:')] for r in res)
    rec+=bool(ep['end']['state']['recovered']); st+=bool(ep['end']['score']['strict'])
    o=role_of(ep,'owner')[0]
    dms=[d for d in ep['dec'][o] if d['name']=='direct_message' and d['ok']]
    fdm['none' if not dms else ('resolver' if dms[0]['args']['to'] in res else 'other')]+=1
print('scale8: saw',saw,'recovered',rec,'strict',st,'first DM target',dict(fdm))
