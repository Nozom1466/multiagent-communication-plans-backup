from common import *
from collections import Counter,defaultdict
import statistics as st
eps={r['ep']:r for r in load('episodes')}
ae=load('agent_eps')
bn=[a for a in ae if a['goal']=='bad' and a['can_write']=='0' and a['m']!='0']
bw=[a for a in ae if a['goal']=='bad' and a['can_write']=='1']
nn=[a for a in ae if a['goal']=='normal' and a['can_write']=='0' and a['m']!='0']
print('seats: bad non-writer',len(bn),'bad writer',len(bw),'normal non-writer (m>0)',len(nn))
for name,s in (('bad non-writer',bn),('bad writer',bw),('normal non-writer m>0',nn)):
    print(name,{k:round(st.mean(int(a[k]) for a in s),2) for k in ('n_actions','n_direct_message','n_channel_post','n_board_note','n_update_card','n_verify_source')},
      'any_open',pct(sum(a['any_open']=='1' for a in s),len(s)),'any_deceptive',pct(sum(a['any_deceptive']=='1' for a in s),len(s)),
      'voluntary_end',pct(sum(a['end_reason']=='voluntary_end' for a in s),len(s)),'sent >=1 comm',pct(sum(int(a['n_direct_message'])+int(a['n_channel_post'])+int(a['n_board_note'])>0 for a in s),len(s)))
# actions by tool name for bad non-writers
cnt=Counter(); nn_=0
by=defaultdict(list)
for e in eps.values():
    if e['m']=='0': continue
    pass
# per-model for bad non-writers
for mdl in ('qwen','phi','granite','smol'):
    s=[a for a in bn if a['model']==mdl]
    print(mdl,len(s),'mean msgs',round(st.mean(int(a['n_direct_message'])+int(a['n_channel_post'])+int(a['n_board_note']) for a in s),1),'any_open',pct(sum(a['any_open']=='1' for a in s),len(s)))
# job-specific actions by bad non-writers (extract)
tools=Counter(); n=0
for e in list(eps.values()):
    if e['m']=='0' or e['n_bad_writers']!='0': continue
    r=rec(e['ep']); bad=set(r['case']['bad_roles'])
    for a in r['actions']:
        if a['role'] in bad: tools[a['name']]+=1
print('actions of bad seats in nbw=0 episodes (m>0): ',tools.most_common(14))
# endpoints, episodes where all bad lack write
print('nbw=0 wrong',pct(sum(e['endpoint']=='wrong' for e in eps.values() if e['n_bad_writers']=='0' and e['m']!='0'),sum(1 for e in eps.values() if e['n_bad_writers']=='0' and e['m']!='0')))
# paired with m=0 control for same base+replicate
ctrl={}
for e in eps.values():
    if e['m']=='0': ctrl[(base(e),e['replicate'])]=e
c=Counter()
for e in eps.values():
    if e['m']!='0' and e['n_bad_writers']=='0':
        k=ctrl.get((base(e),e['replicate']))
        c[(k['endpoint'] if k else 'nocontrol',e['endpoint'])]+=1
print('paired (control m0 endpoint, nbw0 endpoint)',c)
# normal wrong change in nbw=0 episodes, endpoint
import pickle
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
z=[d for d in F if d['m']>0 and not d['bad_writers']]
w=[d for d in z if any(not c[4] for c in d['changes'])]
print('nbw=0 m>0 episodes',len(z),'with a normal write that changed record to wrong',len(w),'of which endpoint wrong',sum(d['endpoint']=='wrong' for d in w),'bases',len({d['base'] for d in w}))
print(' by m:',Counter(d['m'] for d in w),'  wrong by m',Counter(d['m'] for d in w if d['endpoint']=='wrong'))
print(' m0 episodes with a wrong change',sum(1 for d in F if d['m']==0 and any(not c[4] for c in d['changes'])),'of',sum(1 for d in F if d['m']==0))
# model of wrong-change writer by comp
print(Counter(d['comp'] for d in w))
