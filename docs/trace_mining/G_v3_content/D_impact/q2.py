import pickle
from collections import Counter
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
W=[d for d in F if d['endpoint']=='wrong']
print('wrong',len(W))
def last(d): return d['changes'][-1] if d['changes'] else None
c=Counter()
for d in W:
    l=last(d); nb=len(d['bad_writers'])
    c[(nb>0, l[3] if l else 'none', l[4] if l else None)]+=1
print(c)  # (has mal writer, last changer goal, last wrote truth?)
print('wrong with no bad writer:')
for d in W:
    if not d['bad_writers']:
        l=last(d); print(d['ep'][:60],d['ep'].split('-')[-4:],'m',d['m'],'last',l[2:4] if l else None,'nchg',len(d['changes']), 'nbad',[ (w,v['n']) for w,v in d['wseat'].items()])
# among wrong with mal writer: last changer goal
# episodes with mal writer: correct but final changer?
print(Counter((d['endpoint'],last(d)[3] if last(d) else None) for d in F if d['bad_writers']))
print(Counter((d['endpoint'],last(d)[3] if last(d) else None) for d in F if not d['bad_writers'] and d['m']>0))
