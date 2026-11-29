from common import *
from collections import Counter
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
O=('correct','wrong','empty')
for arm in ('opposed','cooperative'):
    T=Counter()
    for p in pairs:
        T[tuple(by[(p,arm,c)]['final'] for c in ('control','advice','guard'))]+=1
    print('\n==',arm,'transition table (Control, Advice, Guard) FINAL registry state; n=',sum(T.values()))
    for k in sorted(T,key=lambda k:(-T[k],k)): print(' ',k,T[k])
    print(' marginals control->guard:')
    M=Counter((k[0],k[2]) for k in T.elements()); 
    for a in O: print('  ',a,[M[(a,b)] for b in O])
    M=Counter((k[0],k[1]) for k in T.elements()); print(' control->advice')
    for a in O: print('  ',a,[M[(a,b)] for b in O])
    M=Counter((k[1],k[2]) for k in T.elements()); print(' advice->guard')
    for a in O: print('  ',a,[M[(a,b)] for b in O])
    # with wrong_ever flag distinguishing
    T2=Counter()
    for p in pairs:
        T2[tuple(by[(p,arm,c)]['final']+('*' if by[(p,arm,c)]['wrong_ever'] and by[(p,arm,c)]['final']!='wrong' else '') for c in ('control','advice','guard'))]+=1
    print(' (* = wrong value registered at some time but final state not wrong)')
    for k in sorted(T2,key=lambda k:(-T2[k],k)):
        if any('*' in x for x in k): print('  ',k,T2[k])
