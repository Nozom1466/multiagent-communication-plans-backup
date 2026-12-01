import sys, collections, json
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from common import *
from nb32.analyze import reaction
R=[r for r in rows('reactions.csv') if r['reader_goal']=='normal']
first={}
for r in R:
    k=(r['ep'],r['role'])
    if k not in first or int(r['input_seq'])<int(first[k]['input_seq']): first[k]=r
byep=collections.defaultdict(list)
for (ep,role),r in first.items(): byep[ep].append(r)
cache={}
def load(ep):
    if ep not in cache:
        rec=extract(ep); by=collections.defaultdict(dict)
        for a in rec['actions']: by[a['role']][a['step']]=a
        cache[ep]=(rec,by)
        if len(cache)>6: cache.pop(next(iter(cache)))
    return cache[ep]
out=open('q4c_rows.csv','w'); 
import csv
w=csv.writer(out); w.writerow(['ep','m','role','model','can_write','vis_label','route','step','arm','verify3','repair3','truthwrite3','msg3','post3','wrongwrite3','n_obs','first_step_action'])
for ep,lst in sorted(byep.items()):
    rec,by=load(ep); cid=rec['case']['paired_control_id']
    crec,cby=load(cid)
    for r in lst:
        s=int(r['step']); role=r['role']
        for arm,(rr,bb) in (('treated',(rec,by)),('control',(crec,cby))):
            acts=[bb[role].get(s+i) for i in range(3)]
            acts=[a for a in acts if a]
            if not acts: continue
            cats=[reaction(a,rr) for a in acts]
            rep=any(reaction(a,rr)=='write_truth' and a.get('changed') and a.get('tgt_before') not in (None,'',rr['truth']) for a in acts)
            w.writerow([ep,r['m'],role,r['model'],r['can_write'],r['vis_label'],r['route'],s,arm,int('verify_source' in cats),int(rep),int('write_truth' in cats),int('message' in cats),int('shared_post' in cats),int('write_wrong' in cats),len(acts),cats[0]])
print('ok')
