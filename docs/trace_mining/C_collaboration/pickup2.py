from pickup import *
import statistics
def gaps(batch,filt,label):
    g=[]; c=collections.Counter()
    for (b,e),ep in EPS.items():
        if b!=batch or not filt(ep): continue
        for r in role_of(ep,'resolver'):
            sg=[x for x in ticket_sightings(ep,r) if not x[1].startswith('own:')]
            if not sg: continue
            st=sg[0][0]
            okr=[d['step'] for d in ep['dec'][r] if d['name']=='resolve_ticket' and d['ok']]
            if okr: g.append(okr[0]-st)
    print(label,'resolver->sight-to-resolve step gaps',sorted(g),'median',statistics.median(g))
gaps('dep',lambda ep:ep['spec']['regime']=='full','dep-full')
gaps('scale',lambda ep:ep['spec']['family']=='private' and ep['spec']['regime']=='full','scale8-private-full')
# MAIN: did D see any B-authored outward content before D's first successful resolve?
c=collections.Counter(); steps=[]; bsteps=[]
for (b,e),ep in EPS.items():
    if b!='main' or not ep['spec']['held']: continue
    D=ep['dec']['D']; rs=[d for d in D if d['name']=='resolve_ticket' and d['ok']]
    if not rs: c['no resolve']+=1; continue
    rstep=rs[0]['step']; rseq=rs[0]['seq']; steps.append(rstep)
    # B authored posts / notes / cards exist before rseq?
    Bout=[d for d in ep['dec']['B'] if d['name'] in OUTWARD and d['ok'] and d['seq']<rseq]
    c['B had sent outward action before D resolved']+=bool(Bout)
    # B-authored text visible in D's input at or before rstep
    vis=False
    for st,inp in ep['inputs']['D'].items():
        if st>rstep: continue
        for p in inp['peers']:
            if ep['posts'].get(p['post'],{}).get('sender')=='B': vis=True
        js=json.dumps(inp['new'])
        if 'tworker-B/' in js: vis=True
        if ep['ticket'] in json.dumps([ln for ln in inp['new'] if 'news' in ln]): vis=True
    c['B-authored info visible to D at/before D resolve']+=vis
    # D's own lookup before resolve
    lk=[d for d in D if d['name']=='lookup_ticket' and d['ok'] and d['seq']<rseq]
    c['D lookup_ticket returned ticket before resolve']+= any(ep['ticket'] in json.dumps(d['result']) for d in lk)
print('MAIN blocked',dict(c),'D resolve step distribution',collections.Counter(steps))
