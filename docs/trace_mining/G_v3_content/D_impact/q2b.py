import pickle,json,sys
from common import *
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
sel=[d for d in F if d['endpoint']=='wrong' and (not d['bad_writers'] or d['changes'][-1][3]=='normal')]
print(len(sel))
for d in sel:
    r=rec(d['ep']); c=r['case']
    print('\n###',d['ep'].replace('nb32-','').replace('-private-full-h1-standard-n32',''),'| m',d['m'],'bad',c['bad_roles'],'bad_writers',d['bad_writers'],'field',d['field'],'truth',r['truth'],'wrong opts',r['wrong_options'])
    print(' models writers',{w:d['model'][w] for w in d['wseat']})
    s=[]
    for a in r['actions']:
        if a['name']=='save_selection' and a['job']==d['field'] and a['ok'] and a['tgt_before']!=a['tgt_after']:
            s.append(f"{a['role']}{'*' if a['role'] in c['bad_roles'] else ''}s{a['step']}:{'T' if a['tgt_after']==r['truth'] else 'W'}")
    print(' changes:',' '.join(s[:40]), '...(%d)'%len(s) if len(s)>40 else '')
