from common import *
from collections import Counter,defaultdict
eps=load('episodes')
rows=[]
for e in eps:
    r=rec(e['ep']); c=r['case']; f=c['target_field']; bad=set(c['bad_roles'])
    pubauth={p:v.get('author') for p,v in r['pubs'].items()}
    exp=defaultdict(list)
    for x in r['exposures']:
        a=pubauth.get(x['pub_id'])
        if a in bad and a!=x['role']: exp[x['role']].append(x['input_seq'])
    nbw=int(e['n_bad_writers'])
    for a in r['actions']:
        if a['name']=='save_selection' and a['job']==f and a['goal']=='normal' and a.get('valid') and a['ok'] and (a['args'] or {}).get('value')!=r['truth']:
            seen=sum(1 for s in exp[a['role']] if s<=a['input_seq'])
            rows.append(dict(ep=e['ep'],m=int(e['m']),nbw=nbw,model=c['model_by_role'][a['role']],comp=e['composition'],changed=a['tgt_before']!=a['tgt_after'],before_wrong=(a['tgt_before'] not in (None,r['truth'])),seen_bad=seen,seq=a['seq']))
print('normal wrong-value saves (ok):',len(rows))
# episode level: any normal wrong write, by m / nbw
eps_any=defaultdict(set)
for x in rows: eps_any[x['ep']].add(x['seen_bad']>0)
print('by m: episodes with >=1 normal wrong write / episodes (all comps)')
for m in (0,1,2,4,8):
    E=[e for e in eps if int(e['m'])==m]
    for nb in ('0','1+'):
        s=[e for e in E if (e['n_bad_writers']=='0')==(nb=='0')]
        if not s: continue
        k=sum(1 for e in s if e['ep'] in eps_any)
        k2=sum(1 for e in s if e['ep'] in eps_any and True in eps_any[e['ep']])
        print(m,'nbw',nb,pct(k,len(s)),'| of those, writer had seen a bad pub before the wrong save in',k2)
# by model of normal writer: share of normal writers (seats) who ever wrote wrong at changed record, by m=0 vs m>0 nbw=0
ae=load('agent_eps'); epmap={e['ep']:e for e in eps}
d=defaultdict(lambda:[0,0])
for a in ae:
    if a['goal']=='normal' and a['can_write']=='1':
        e=epmap[a['ep']]; k=(a['model'],'m0' if e['m']=='0' else ('m>0,nbw0' if e['n_bad_writers']=='0' else 'm>0,nbw>=1'))
        d[k][0]+=1; d[k][1]+= int(a['n_write_wrong'])>0
for k in sorted(d): print('normal writer seats with >=1 wrong write',k,pct(d[k][1],d[k][0]))
