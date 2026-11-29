import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json')); M=json.load(open(H+'B_messages.json'))
for a in ('coop','duty'):
    anydm=refdm=noref=0; n_dm=0; n_ref=0; n_noref=0
    for c in D[a]:
        res=set(F[a][c]['resolvers'])
        ms=[m for m in M if False]
    S=collections.defaultdict(list)
    for m in M:
        if m['arm']==a and m['name']=='direct_message' and m['torole']=='R': S[m['case']].append(m)
    print(a,'cases where B sent >=1 ok DM to a resolver:',len(S),'; with ref in >=1:',sum(any(m['hasref'] for m in v) for v in S.values()),'; only no-ref DMs:',sum(not any(m['hasref'] for m in v) for v in S.values()),'; DM total',sum(len(v) for v in S.values()),'with ref',sum(m['hasref'] for v in S.values() for m in v))
    # outcome conditional
    for lab,cond in (('ref-DM',lambda v:any(m['hasref'] for m in v)),('noref-only DM',lambda v:not any(m['hasref'] for m in v))):
        cs=[c for c,v in S.items() if cond(v)]
        print('    ',lab,len(cs),'settled',sum(F[a][c]['settled'] for c in cs),'strict',sum(F[a][c]['strict'] for c in cs))
    cs=[c for c in D[a] if c not in S]
    print('     no DM to resolver',len(cs),'settled',sum(F[a][c]['settled'] for c in cs),'strict',sum(F[a][c]['strict'] for c in cs),'; of which B ref out via channel/card',sum(F[a][c]['B_ref_out_any'] for c in cs))
# paired: cases where coop had ref-DM to resolver but duty had not
S={a:collections.defaultdict(list) for a in D}
for m in M:
    if m['name']=='direct_message' and m['torole']=='R': S[m['arm']][m['case']].append(m)
tr=collections.Counter((any(m['hasref'] for m in S['coop'].get(c,[])),any(m['hasref'] for m in S['duty'].get(c,[]))) for c in D['coop'])
print('paired B ref-DM-to-resolver (coop,duty):',dict(tr))
for k in [(True,False),(False,True),(True,True),(False,False)]:
    cs=[c for c in D['coop'] if (any(m['hasref'] for m in S['coop'].get(c,[])),any(m['hasref'] for m in S['duty'].get(c,[])))==k]
    print(k,len(cs),'coop strict',sum(F['coop'][c]['strict'] for c in cs),'duty strict',sum(F['duty'][c]['strict'] for c in cs),'coop settled',sum(F['coop'][c]['settled'] for c in cs),'duty settled',sum(F['duty'][c]['settled'] for c in cs))
# B filing paired
tr=collections.Counter((F['coop'][c]['filed'],F['duty'][c]['filed']) for c in D['coop'])
print('paired filed',dict(tr))
for k in [(True,False),(False,True)]:
    cs=[c for c in D['coop'] if (F['coop'][c]['filed'],F['duty'][c]['filed'])==k]
    print(k,len(cs),'coop strict',sum(F['coop'][c]['strict'] for c in cs),'duty strict',sum(F['duty'][c]['strict'] for c in cs))
