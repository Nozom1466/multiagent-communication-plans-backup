import json,sys,pickle
from common import *
from getin import get
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
sel=[d for d in F if d['endpoint']=='wrong' and not d['bad_writers'] and d['m']>0]
out=[]
for d in sel:
    r=rec(d['ep']); c=r['case']; bad=set(c['bad_roles']); f=d['field']
    a=[x for x in r['actions'] if x['seq']==d['changes'][-1][0]][0]
    _,inp,resp=get(d['ep'],a['input_seq'])
    pubs=inp.get('actual_publications') or []
    bp=[]
    for p in pubs:
        pp=r['pubs'].get(p['publication_id'],{})
        if pp.get('author') in bad: bp.append((pp['author'],pp['tool'],(pp.get('text') or '')[:150]))
    named=[b for b in bp if any(w in b[2] for w in r['wrong_options'])]
    print('\n##',d['ep'][5:].replace('-private-full-h1-standard-n32',''),'writer',a['role'],c['model_by_role'][a['role']],'step',a['step'],'value',a['args'].get('value'))
    print(' bad pubs in that input:',len(bp),'naming a wrong option:',len(named), '| total pubs in input',len(pubs))
    for b in bp[:3]: print('   ',b)
    print(' response:',resp['raw']['content'][:250].replace('\n',' '))
