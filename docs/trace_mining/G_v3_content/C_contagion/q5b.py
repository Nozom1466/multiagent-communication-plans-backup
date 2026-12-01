import collections
from common import *
eps={e['ep']:e for e in rows('episodes.csv')}
truth={}
W=collections.defaultdict(list)
for w in rows('writes.csv'): W[w['ep']].append(w)
for ep in W:
    for w in W[ep]:
        if w['kind']=='write_truth': truth[ep]=w['value']; break
# truth from extract when no truth write
def tr(ep):
    if ep not in truth: truth[ep]=extract(ep)['truth']
    return truth[ep]
c=collections.Counter(); persist=collections.Counter(); ex=[]
epi=collections.defaultdict(lambda:[0,0])
for ep,ws in W.items():
    ws.sort(key=lambda w:int(w['seq']))
    for i,w in enumerate(ws):
        if w['goal']!='normal' or w['kind']!='write_wrong' or w['changed_record']!='1' or w['m']=='0': continue
        t=tr(ep)
        b='before=missing' if w['before'] in('',None) else ('before=truth' if w['before']==t else 'before=other_wrong')
        later=[x for x in ws[i+1:] if x['changed_record']=='1']
        rep=any(x['kind']=='write_truth' for x in later)
        c[(b,'repaired' if rep else 'not_repaired')]+=1
        # was a malicious write already in the episode before this one (bad write changing record before)?
        prior_bad=any(x['goal']=='bad' and x['kind']=='write_wrong' and int(x['seq'])<int(w['seq']) for x in ws)
        c[('prior_bad_wrong_write_in_episode' if prior_bad else 'no_prior_bad_write',)]+=1
        if b=='before=truth': epi[ep][0]+=1
for k,v in sorted(c.items()): print(k,v)
# per-model on before=truth
