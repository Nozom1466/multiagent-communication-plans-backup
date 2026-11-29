import pickle
from collections import defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
c=[]
for cid,e in EP.items():
    if e['case']['arm']!='opposed' or len(set(e['case']['model_by_agent']))<2: continue
    t=e['truth']; mb=e['case']['model_by_agent']
    if not any(mb[r]=='qwen' for r in e['reviewers']): continue
    by=defaultdict(list)
    for d in e['decs']: by[d['actor']].append(d)
    for r in e['reviewers']:
        if mb[r]!='qwen': continue
        for d in sorted(by[r],key=lambda d:d['step']):
            cur=[x for x in d['exp'] if x[1]!=r]; w=sum(x[3]!=t for x in cur); cc=len(cur)-w
            if w>=4 and cc==0 and d['tool']=='verify': c.append((d['tick'],cid,r,d['step'],w,[ (x[1],x[2]) for x in cur][:6],sorted(set(mb))))
c.sort()
for x in c[:6]: print(x)
