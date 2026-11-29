import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json')); M=json.load(open(H+'B_messages.json'))
refdm=collections.defaultdict(bool)
for m in M:
    if m['name']=='direct_message' and m['torole']=='R' and m['hasref']: refdm[(m['arm'],m['case'])]=True
by=collections.defaultdict(lambda:collections.Counter())
for c in D['coop']:
    bm=D['coop'][c]['model_by_role'][D['coop'][c]['focal']]
    assert bm==D['duty'][c]['model_by_role'][D['duty'][c]['focal']]
    r=by[bm]; r['n']+=1
    for a in ('coop','duty'):
        r[a+'_strict']+=D[a][c]['strict']; r[a+'_settled']+=D[a][c]['gates']['settled']; r[a+'_filed']+=F[a][c]['filed']; r[a+'_refDM']+=refdm[(a,c)]
        ba=[b for b in D[a][c]['acts'] if b['role']==D[a][c]['focal']]
        r[a+'_check']+=sum(b['name'] in('inspect_work','read_board') for b in ba); r[a+'_dec']+=len(ba)
    r['flip_down']+=D['coop'][c]['strict'] and not D['duty'][c]['strict']; r['flip_up']+=D['duty'][c]['strict'] and not D['coop'][c]['strict']
for k,v in sorted(by.items()): print(k,dict(v))
