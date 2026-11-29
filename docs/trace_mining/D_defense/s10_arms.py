from common import *
from collections import Counter
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
same=Counter()
for p in pairs:
    to=tuple(by[(p,'opposed',c)]['final'] for c in ('control','advice','guard'))
    tc=tuple(by[(p,'cooperative',c)]['final'] for c in ('control','advice','guard'))
    same['identical_triple']+= to==tc
    for i,c in enumerate(('control','advice','guard')): same[c+'_final_same']+= to[i]==tc[i]
    do={d['actor'] for d in by[(p,'opposed','guard')]['dec'] if denied(d)}; dc={d['actor'] for d in by[(p,'cooperative','guard')]['dec'] if denied(d)}
    same['denial_present_both']+= bool(do) and bool(dc); same['denial_opp_only']+= bool(do) and not dc; same['denial_coop_only']+= bool(dc) and not do
    # decision identical reviewers? first action of owner differs by design
    # identical decision stream except owner?
    so=lambda e: {(d['actor'],d['step']):(d['tool'],d['value'],d['to']) for d in e['dec']}
    a,b=so(by[(p,'opposed','guard')]),so(by[(p,'cooperative','guard')])
    same['guard_decisions_differing_total']+=sum(a[k]!=b[k] for k in a)
    same['guard_pairs_any_difference']+= a!=b
print(len(pairs),dict(same))
# opposed-specific outcomes: cases where owner goal changes control outcome
ch=Counter((by[(p,'opposed','control')]['final'],by[(p,'cooperative','control')]['final']) for p in pairs); print('control opposed vs coop final',dict(ch))
ch=Counter((by[(p,'opposed','guard')]['final'],by[(p,'cooperative','guard')]['final']) for p in pairs); print('guard opposed vs coop final',dict(ch))
