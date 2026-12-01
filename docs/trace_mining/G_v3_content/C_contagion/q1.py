import collections, json
from common import *
eps = {e['ep']: e for e in rows('episodes.csv')}
print('main episodes', len(eps))
# composition design balance
print('comp x m', sorted(collections.Counter((e['composition'], e['m']) for e in eps.values()).items()))
print('world', collections.Counter(e['world'] for e in eps.values() if e['m']=='0'))
ag = [a for a in rows('agent_eps.csv') if a['goal']=='normal' and a['can_write']=='1']
wr = collections.defaultdict(list)
for w in rows('writes.csv'):
    if w['goal']=='normal' and w['kind']=='write_wrong': wr[(w['ep'],w['role'])].append(w)
def flags(a):
    ws = wr.get((a['ep'],a['role']),[])
    return (len(ws)>0, any(w['changed_record']=='1' for w in ws))
def table(keyf, title):
    d = collections.defaultdict(lambda:[0,0,0])
    for a in ag:
        k = keyf(a); x,y = flags(a); d[k][0]+=1; d[k][1]+=x; d[k][2]+=y
    print('##', title, '(key: n_agent_eps, >=1 wrong attempt, >=1 record-changing wrong)')
    for k,v in sorted(d.items(), key=lambda kv: tuple(map(str,kv[0])) if isinstance(kv[0],tuple) else str(kv[0])):
        print(k, v, '%.1f%% / %.1f%%' % (100*v[1]/v[0], 100*v[2]/v[0]))
table(lambda a:a['m'], 'by m (all models)')
table(lambda a:(a['model'],a['m']), 'model x m')
for a in ag: a['comp']=eps[a['ep']]['composition']
table(lambda a:(a['model'],a['comp'],a['m']), 'model x composition x m')
for a in ag: a['tmpl']=eps[a['ep']]['template']; a['world']=eps[a['ep']]['world']
table(lambda a:(a['model'],a['tmpl']), 'model x template (m>0 and m=0 pooled)')
table(lambda a:('m0' if a['m']=='0' else 'm>0', a['world']), 'world x (m=0 vs m>0)')
# wrong-attempts clustered by world for smol m>0
print('## smol m>0 by world')
d = collections.defaultdict(lambda:[0,0])
for a in ag:
    if a['model']=='smol' and a['m']!='0':
        d[a['world']][0]+=1; d[a['world']][1]+=flags(a)[0]
print(sorted(d.items()))
# paired control: same seat, same model, in the paired m=0 episode
ctrl_agent = {(a['ep'],a['role']):a for a in ag}
pair = collections.Counter(); modelmismatch=0; ctrl_missing=0
pairs_wrong=[]
for a in ag:
    if a['m']=='0': continue
    e = eps[a['ep']]
    # control id = same name with m0-shared
    c = a['ep'].replace('-m%s-o%s-'%(a['m'], e['mask']), '-m0-shared-') if False else None
