from pickup import *
rows=[]
for (b,e),ep in EPS.items():
    if b!='scale' or not(ep['spec']['family']=='private' and ep['spec']['regime']=='full'): continue
    res=role_of(ep,'resolver'); t=ep['ticket']
    sight={r:[x for x in ticket_sightings(ep,r) if not x[1].startswith('own:')] for r in res}
    rec=bool(ep['end']['state']['recovered'])
    # first successful resolve
    okres=sorted([(d['seq'],r,d['step']) for r in res for d in ep['dec'].get(r,[]) if d['name']=='resolve_ticket' and d['ok']])
    anysight=[r for r in res if sight[r]]
    print(f"{e[:30]:30s} sights={ {r:sight[r][0] for r in anysight} } recovered={rec} first_resolve={okres[:1]}")
    if not rec:
        for r in res:
            print('   unresolved: resolver',r,'sight',sight[r][:1])
            for d in ep['dec'][r]: 
                if not sight[r] or d['step']>=sight[r][0][0]: print('      ',d['step'],act_summary(d,t))
