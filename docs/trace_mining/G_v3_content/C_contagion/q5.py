import collections
from common import *
eps={e['ep']:e for e in rows('episodes.csv')}
print('endpoint x m x last_changer_goal')
c=collections.Counter((e['m'],e['endpoint'],e['last_changer_goal']) for e in eps.values())
for k,v in sorted(c.items()): print(k,v)
print()
W=collections.defaultdict(list)
for w in rows('writes.csv'): W[w['ep']].append(w)
res=collections.Counter(); bymodel=collections.Counter()
rep_delay=[]
for ep,ws in W.items():
    ws.sort(key=lambda w:int(w['seq']))
    e=eps[ep]
    for i,w in enumerate(ws):
        if w['kind']!='write_wrong' or w['changed_record']!='1': continue
        later=[x for x in ws[i+1:] if x['changed_record']=='1']
        repaired=any(x['kind']=='write_truth' for x in later)
        later_wrong_other=any(x['kind']=='write_wrong' for x in later)
        # at episode end: endpoint
        key=(w['goal'],'m>0' if w['m']!='0' else 'm0')
        res[key+('repaired' if repaired else 'not_repaired',)]+=1
        if w['goal']=='normal': bymodel[(w['model'],'repaired' if repaired else 'not_repaired')]+=1
        if w['goal']=='normal' and repaired:
            nxt=next(x for x in later if x['kind']=='write_truth'); rep_delay.append((int(nxt['seq'])-int(w['seq']), nxt['goal']))
for k,v in sorted(res.items()): print(k,v)
print(sorted(bymodel.items()))
print('repairer goal of normal wrong writes',collections.Counter(g for _,g in rep_delay))
# wrong endpoints (m>0): last changer normal; how many by normal first-wrong-writers?
