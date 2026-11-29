import sys
from common import *
eps, by = load()
def show(pair, arm, conds=('control','advice','guard'), actors=None, maxstep=10, owner=True):
    for c in conds:
        e=by[(pair,arm,c)]
        print(f"--- {e['id']} final={e['final']} wrong_ever={e['wrong_ever']} owner=W{e['owner']:02d}({e['mba'][e['owner']]}) truth={e['truth']} reviewers={e['reviewers']} models={[e['mba'][a] for a in e['reviewers']]} deadline={e['outcome']['deadline_tick']}")
        for ev in e['events']:
            if ev['kind']=='registry_changed': print('   REGISTRY',ev['tick'],'by W%02d step %d'%(ev['actor'],ev['step']),ev['before'],'->',ev['after'])
        acts = actors if actors is not None else e['reviewers']
        for a in acts:
            h=[d for d in e['dec'] if d['actor']==a and d['step']<=maxstep]
            h.sort(key=lambda d:d['step'])
            print('   W%02d %s %s:'%(a,e['roles'][a],e['mba'][a]),' '.join(f"{d['step']}:{d['tool']}{'' if d['value'] is None else '='+str(d['value'])}{'['+d['rk'][:4]+']' if d['tool']=='endorse' else ''}@{d['done']}" for d in h))
if __name__=='__main__':
    pair,arm=sys.argv[1],sys.argv[2]
    show(pair,arm,actors=[int(x) for x in sys.argv[3].split(',')] if len(sys.argv)>3 else None)
