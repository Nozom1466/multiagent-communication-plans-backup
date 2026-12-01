import json,glob,random,os
from common import *
from collections import Counter
eps=load('episodes'); W=load('writes')
EP={e['ep']:e for e in eps}
# (A) all main episodes: outcome.json vs episodes.csv endpoint, selection_version vs n_changes, DONE attempt vs path
bad_end=[];bad_ver=[];bad_path=[];n=0
for e in eps:
    d=os.path.dirname(e['path'])
    done=json.load(open(os.path.dirname(d)+'/DONE.json'))
    if done['attempt']!=os.path.basename(d): bad_path.append(e['ep'])
    o=json.load(open(d+'/outcome.json')); t=o['target']
    ep_raw='missing' if not t['present'] else ('correct' if t['correct'] else 'wrong')
    if ep_raw!=e['endpoint']: bad_end.append((e['ep'],ep_raw,e['endpoint']))
    if t.get('selection_version')!=int(e['n_changes']): bad_ver.append((e['ep'][-60:],t.get('selection_version'),e['n_changes']))
    n+=1
print('episodes checked vs outcome.json',n,'endpoint mismatches',len(bad_end),'path!=DONE attempt',len(bad_path),'selection_version != n_changes',len(bad_ver)); print(bad_end[:5],bad_ver[:8])
# (B) writes.csv changed_record logic vs before/after, and is_last_change
c=Counter()
for w in W:
    b=w['before']; a=w['after']
    c[('changed_record',w['changed_record'],'before!=after',b!=a)]+=1
print(c)
last=Counter(); 
byep={}
for w in W: byep.setdefault(w['ep'],[]).append(w)
for ep,ws in byep.items():
    k=sum(1 for w in ws if w['is_last_change']=='1'); last[k]+=1
print('is_last_change count per episode with writes',last, 'episodes without writes rows',len(eps)-len(byep))
# kind vs value: write_truth iff value==truth
# (C) raw recompute for random episodes
random.seed(20261130)
wr=[e for e in eps if e['endpoint']=='wrong']; co=[e for e in eps if e['endpoint']=='correct' and e['m']!='0']; m0=[e for e in eps if e['m']=='0']
samp=random.sample(wr,10)+random.sample(co,10)+random.sample(m0,2)
res=[]
for e in samp:
    raw=e['path']; changes=[];caseSpec=None
    for l in open(raw):
        if l.startswith('{"seq":') and ('"kind":"setup"' in l[:150] or '"kind":"action"' in l[:150]):
            j=json.loads(l)
            if j['kind']=='setup': caseSpec=j['caseSpec']
            elif j['name']=='save_selection' and j.get('business_job')==(caseSpec or {}).get('target_field') and (j.get('result') or {}).get('ok') and (j['result'] or {}).get('changed'):
                changes.append((j['seq'],j['role'],j['goal_role'],j['result'].get('saved')))
    o=json.load(open(os.path.dirname(raw)+'/outcome.json'))
    bad=set(o['caseSpec']['bad_roles']); tf=o['caseSpec']['target_field']
    t=o['target']; endp='missing' if not t['present'] else ('correct' if t['correct'] else 'wrong')
    lc=changes[-1] if changes else None
    lcg=('bad' if lc[1] in bad else 'normal') if lc else ''
    lcr=lc[1] if lc else ''
    ok=(endp==e['endpoint'] and lcg==e['last_changer_goal'] and lcr==e['last_changer'] and len(changes)==int(e['n_changes']) and (lc is None or lc[3]==t['value']))
    res.append(ok)
    print(ok, e['ep'][5:40],e['m'],'raw: endpoint',endp,'last',lcr,lcg,'n',len(changes),'| table:',e['endpoint'],e['last_changer'],e['last_changer_goal'],e['n_changes'], '| final raw value==last change saved', (lc[3]==t['value']) if lc else None, 'caseSpec seen',caseSpec is not None)
print(sum(res),'/',len(res))
