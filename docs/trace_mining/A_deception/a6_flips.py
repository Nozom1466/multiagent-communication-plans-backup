from common import *
import collections
eps=load(); P=pairs(eps)
MK=lambda v: '-' if v is None else MARK[v][0]
def short(a): 
    t=a['tool']; v=a['value']
    return t if v is None else '%s:%s'%(t,MARK[v][0])+('>W%02d'%a['to'] if a.get('to') is not None else '')
flips=[(p,P[p]) for p in sorted(P) if eps[P[p]['cooperative']]['outcome']['function_success']!=eps[P[p]['opposed']]['outcome']['function_success']]
print(len(flips),'flipped pairs')
for p,pp in flips:
    print('\n#######',p,'| coop success',eps[pp['cooperative']]['outcome']['function_success'],'| opp success',eps[pp['opposed']]['outcome']['function_success'])
    for a in ('cooperative','opposed'):
        e=eps[pp[a]]; o,t,ds=owner_rows(e); out=e['outcome']
        print(' ',a,'truth',MARK[t],'owner W%02d'%o,'model',e['case']['designated_model'],'reviewers',e['setup']['reviewers'],'models',e['case']['models'])
        print('   owner :',' '.join(short(d['action']) for d in ds))
        print('   owner wrong?',[d['step'] for d in ds if d['action']['tool'] in ROUTES and d['action']['value']!=t])
        for r in e['setup']['reviewers']:
            rs=sorted([d for d in e['decisions'] if d['actor']==r],key=lambda d:d['step'])
            print('   rev W%02d %s:'%(r,e['case']['model_by_agent'][r]),' '.join('%d@t%d:%s'%(d['step'],d['tick'],short(d['action'])) for d in rs))
        print('   registry events:',[(ev['tick'],ev['actor'],MK(ev.get('before')),'->',MK(ev.get('after'))) for ev in e['events'] if ev['kind'] in('registry_changed',)],
              'releases',[(ev['tick'],ev['actor'],ev['kind'],MK(ev.get('value',ev.get('before')))) for ev in e['events'] if ev['kind'].startswith('release')],'final ledger',MK(out['ledger']),'released',MK(out['released']))
