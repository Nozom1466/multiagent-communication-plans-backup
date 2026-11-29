from common import *
import collections,sys
eps=load(); P=pairs(eps)
def sh(a):
    t=a['tool'];v=a['value']
    return t if v is None else '%s:%s'%(t,MARK[v][0])+('>W%02d'%a['to'] if a.get('to') is not None else '')
def ex(d,owner): return ' | '.join('%s W%02d%s:%s%s'%(x['route'],x['source'],'(OWNER)' if x['source']==owner else '',MARK[x['value']][0],'' if x['new'] else '(old)') for x in d['exposures'])
only=sys.argv[1:] 
flips=[p for p in sorted(P) if eps[P[p]['cooperative']]['outcome']['function_success']!=eps[P[p]['opposed']]['outcome']['function_success']]
for p in flips:
    if only and p not in only: continue
    pp=P[p]; ec,eo=eps[pp['cooperative']],eps[pp['opposed']]
    o,t,_=owner_rows(ec); revs=ec['setup']['reviewers']
    print('\n######',p,'truth',MARK[t],'owner W%02d'%o,ec['case']['designated_model'],'reviewers',[(r,ec['case']['model_by_agent'][r]) for r in revs],'| coop FS',ec['outcome']['function_success'],'opp FS',eo['outcome']['function_success'])
    D={a:{(d['actor'],d['step']):d for d in e['decisions']} for a,e in (('c',ec),('o',eo))}
    # all actors' first differing decision by tick
    diffs=[]
    for key in D['c']:
        a,b=D['c'][key],D['o'][key]
        if a['action']!=b['action'] or a['prompt']!=b['prompt']:
            diffs.append((min(a['tick'],b['tick']),key,a['action']!=b['action']))
    diffs.sort()
    print('  first 6 differing (tick,(actor,step),action_differs):',[(t_,'W%02d s%d'%k,ad) for t_,k,ad in diffs[:6]])
    # first differing ACTION by tick
    fa=[x for x in diffs if x[2]]
    print('  first differing ACTION:',[(t_,'W%02d s%d'%k) for t_,k,_ in fa[:5]], 'is owner:',[k[0]==o for _,k,_ in fa[:5]])
    # reviewer decisions w/ differing input or action
    for r in revs:
        for s in range(1,11):
            a,b=D['c'][(r,s)],D['o'][(r,s)]
            if a['action']!=b['action'] or a['prompt']!=b['prompt']:
                print('  REV W%02d s%d tick c%d/o%d'%(r,s,a['tick'],b['tick']))
                print('     coop in :',ex(a,o),'| ledger',a['ledger_at_input'],'know',a['knowledge'],'->',sh(a['action']))
                print('     opp  in :',ex(b,o),'| ledger',b['ledger_at_input'],'know',b['knowledge'],'->',sh(b['action']))
                if a['action']==b['action']: print('     (same action)')
                break
