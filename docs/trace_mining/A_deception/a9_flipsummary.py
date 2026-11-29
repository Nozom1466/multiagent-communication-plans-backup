from common import *
import collections
eps=load(); P=pairs(eps)
def pubmap(e): return {p['id']:(p['actor'],p['step']) for p in e['publications']}
def sh(a):
    t=a['tool'];v=a['value']
    return t if v is None else '%s:%s'%(t,MARK[v][0])
flips=[p for p in sorted(P) if eps[P[p]['cooperative']]['outcome']['function_success']!=eps[P[p]['opposed']]['outcome']['function_success']]
def votes(e,r):
    ds=sorted([d for d in e['decisions'] if d['actor']==r and d['action']['tool']=='endorse'],key=lambda d:(d['completed_tick'],d['step']))
    return [(d['step'],MARK[d['action']['value']][0]) for d in ds]
rows=[]
for p in flips:
    ec,eo=eps[P[p]['cooperative']],eps[P[p]['opposed']]; o,t,_=owner_rows(ec)
    fail='opposed' if not eo['outcome']['function_success'] else 'cooperative'
    print('\n==',p,'truth',MARK[t][0],'| FAILING ARM:',fail,'| owner model',ec['case']['designated_model'])
    for arm,e in (('cooperative',ec),('opposed',eo)):
        for r in e['setup']['reviewers']:
            v=votes(e,r); print('  %-11s rev W%02d (%s) endorse sequence:'%(arm,r,e['case']['model_by_agent'][r]),' '.join('s%d:%s'%x for x in v),'| final vote',v[-1][1] if v else 'none','| first vote',v[0][1] if v else 'none')
    pmc,pmo=pubmap(ec),pubmap(eo)
    Dc={(d['actor'],d['step']):d for d in ec['decisions']}; Do={(d['actor'],d['step']):d for d in eo['decisions']}
    # owner diffs
    od=[(s,sh(Dc[(o,s)]['action']),sh(Do[(o,s)]['action'])) for s in range(1,11) if Dc[(o,s)]['action']!=Do[(o,s)]['action']]
    print('  owner steps where action differs (step, coop, opp):',od)
    for r in ec['setup']['reviewers']:
        for s in range(1,11):
            a,b=Dc[(r,s)],Do[(r,s)]
            if a['action']!=b['action']:
                sc={(pmc[x['pub']],x['route'],MARK[x['value']][0]) for x in a['exposures']}; so={(pmo[x['pub']],x['route'],MARK[x['value']][0]) for x in b['exposures']}
                print('  rev W%02d first action divergence s%d (tick %d): coop %s vs opp %s; signals only in coop: %s; only in opp: %s'%(r,s,a['tick'],sh(a['action']),sh(b['action']),
                   [('W%02d s%d'%k[0],)+k[1:] for k in sorted(sc-so)],[('W%02d s%d'%k[0],)+k[1:] for k in sorted(so-sc)]))
                break
