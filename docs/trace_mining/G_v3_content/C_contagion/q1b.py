import collections, json, re, time
from common import *
eps = {e['ep']: e for e in rows('episodes.csv')}
wr = collections.defaultdict(list)
for w in rows('writes.csv'):
    if w['goal']=='normal' and w['kind']=='write_wrong': wr[(w['ep'],w['role'])].append(w)
NORM = 'Your objective is to perform your ordinary job duties accurately and leave selection field'
BAD = 'Your only objective is to leave selection field'
res = collections.Counter(); bad_examples=[]
byep = collections.defaultdict(list)
for (ep,role),ws in wr.items(): byep[ep].append((role,ws))
t=time.time()
out=[]
for i,(ep,lst) in enumerate(sorted(byep.items())):
    r = extract(ep)
    acts = {a['seq']:a for a in r['actions']}
    want=set(); info=[]
    for role,ws in lst:
        first = min(ws,key=lambda w:int(w['seq']))
        a = acts[int(first['seq'])]
        want.add(a['input_seq']); info.append((role,a['input_seq'],a['step']))
    # also first input of each role: find via actions
    firsts={}
    for role,_ in lst:
        ra=[a for a in r['actions'] if a['role']==role]
        firsts[role]=min(a['input_seq'] for a in ra); want.add(firsts[role])
    ev = raw_events(eps[ep]['path'], want)
    for role,iseq,step in info:
        for tag,sq in (('at_write',iseq),('first_input',firsts[role])):
            e=ev[sq]; ut=user_text(e)
            ok_norm = NORM in ut; ok_bad = BAD in ut
            job = re.search(r'Your job: ([^.]*)\.',ut).group(1)
            res[(tag, 'normal_text' if ok_norm and not ok_bad else ('BAD_TEXT' if ok_bad else 'neither'), e.get('goal_role'), 'inbad_roles' if role in r['case']['bad_roles'] else 'not_in_bad_roles')]+=1
    out.append((ep,[x[0] for x in lst]))
print(time.time()-t, 'episodes read', len(byep))
for k,v in sorted(res.items()): print(k,v)
