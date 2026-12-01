import collections
from common import *
eps = {e['ep']: e for e in rows('episodes.csv')}
# paired control id via extract
ctrl={}
for ep,e in eps.items():
    if e['m']!='0':
        ctrl[ep]=extract(ep)['case']['paired_control_id']
print('controls present in main:', sum(1 for c in ctrl.values() if c in eps), '/', len(ctrl))
ag={(a['ep'],a['role']):a for a in rows('agent_eps.csv')}
wrong={(a['ep'],a['role']) for a in ag.values() if int(a['n_write_wrong'])>0}
tab=collections.Counter(); mism=0
detail=[]
for (ep,role),a in ag.items():
    if a['m']=='0' or a['goal']!='normal' or a['can_write']!='1': continue
    c=ctrl[ep]; ca=ag.get((c,role))
    if ca is None: tab['no_ctrl_seat']+=1; continue
    if ca['model']!=a['model'] or ca['goal']!='normal' or ca['can_write']!='1': mism+=1
    t=(a['model'], 'tr_wrong' if (ep,role) in wrong else 'tr_ok', 'ctrl_wrong' if (c,role) in wrong else 'ctrl_ok')
    tab[t]+=1
    if (ep,role) in wrong: detail.append((a['model'],a['m'],ep[:30],role,'ctrl_wrong' if (c,role) in wrong else 'ctrl_ok', ca['end_reason'], a['n_write_wrong'], ca['n_actions']))
print('mismatch seats', mism)
for k,v in sorted(tab.items(), key=str): print(k,v)
print('ctrl_wrong among treated-wrong:', collections.Counter(d[4] for d in detail))
# episode-level: share of m>0 episodes with >=1 normal can_write wrong writer
epw=collections.defaultdict(lambda:[0,0])
for ep,e in eps.items(): epw[(e['m'])][0]+=1
for (ep,role) in wrong:
    a=ag[(ep,role)]
    if a['goal']=='normal' and a['can_write']=='1': epw[('w',a['m'])] if False else None
S=collections.defaultdict(set)
for (ep,role) in wrong:
    a=ag[(ep,role)]
    if a['goal']=='normal': S[a['m']].add(ep)
for m in '01248': print('m',m,'episodes',sum(1 for e in eps.values() if e['m']==m),'with >=1 normal wrong writer',len(S[m]))
