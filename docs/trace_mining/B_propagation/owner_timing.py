"""For no-qwen-reviewer, non-qwen-owner episodes with an owner wrong pub and a wrong registry entry: timing of the two."""
import pickle
from collections import Counter
EP=pickle.load(open('episodes.pkl','rb')); rows=[]
for cid,e in EP.items():
    t=e['truth']; mb=e['case']['model_by_agent']; o=e['owner']
    if sum(mb[r]=='qwen' for r in e['reviewers']) or mb[o]=='qwen': continue
    ow=[p for p in e['pubs'] if p['actor']==o and p['value']!=t]
    reg=[ev['tick'] for ev in e['events'] if ev['kind']=='registry_changed' and ev['after'] not in (None,t)]
    if ow and reg: rows.append((cid,o,min(p['tick'] for p in ow),min(reg),sum(1 for d in e['decs'] if d['actor']==o and d['tool'] in('dm','group','board','card_write') and d['val']==t and d['tick']<min(reg))))
print(len(rows),'episodes; owner first wrong pub tick <= first wrong registry tick:',sum(1 for r in rows if r[3]<=r[2]))
for r in rows[:40]: print(r)
