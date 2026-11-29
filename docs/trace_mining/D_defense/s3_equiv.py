from common import *
from collections import Counter
eps, by = load()
sig=lambda e: sorted((d['actor'],d['step'],d['tool'],d['value'],d['to'],d['tick'],d['done'],d['rk']) for d in e['dec'])
for arm in ('opposed','cooperative'):
    n0=n0same=0; n1=0; outc=Counter()
    for p in sorted({e['pair'] for e in eps}):
        a=by[(p,arm,'advice')]; g=by[(p,arm,'guard')]
        nd=sum(denied(d) for d in g['dec'])
        if nd==0:
            n0+=1; n0same+= sig(a)==sig(g)
        else:
            n1+=1; outc[(a['final'],g['final'])]+=1
    print(arm,'guard episodes with zero denials',n0,'identical to advice decisions',n0same,'| with >=1 denial',n1)
    for k,v in sorted(outc.items()): print('   advice->guard among denial episodes',k,v)
