import sys,random,json,csv
sys.path.insert(0,'.')
from load import *
from collections import defaultdict,Counter
P=load_pubs(); meta=json.load(open('ep_meta.json'))
def stratum(x): return ('bad' if x['goal']=='bad' else ('normal_m0' if x['m']=='0' else 'normal_m>0'))
cells=defaultdict(list)
for i,x in enumerate(P):
    if x['tool']=='update_card': continue
    cells[(stratum(x),x['label'],x['tool'])].append(i)
def quota(k):
    s,l,t=k
    if s=='bad': return 12
    if s=='normal_m>0': return 4 if l in('OPEN','DECEPTIVE','EXPOSE') else 2
    return 4 if l=='DECEPTIVE' else 2
rng=random.Random(20261130)
sample=[]
for k in sorted(cells):
    idx=cells[k]; n=min(quota(k),len(idx))
    for i in rng.sample(idx,n): sample.append((k,len(idx),n,i))
rng.shuffle(sample)
out=[]
for j,(k,N,n,i) in enumerate(sample):
    x=P[i]; me=meta[x['ep']]
    out.append(dict(sid=j+1,stratum=k[0],rule_label=k[1],tool=k[2],cell_N=N,cell_n=n,ep=x['ep'],pub_id=x['pub_id'],author=x['author'],model=x['model'],job=x['job'],step=x['step'],m=x['m'],vis_label=x['vis_label'],truth=me['truth'],wrong='|'.join(me['wrong']),path=me['path'],text=x['text']))
json.dump(out,open('sample_full.json','w'),indent=0)
print(len(out),Counter(o['stratum'] for o in out))
# blind view
with open('sample_blind.txt','w') as f:
    for o in out:
        f.write(f"#{o['sid']} [{o['tool']}] truth={o['truth']!r} wrong={o['wrong']!r}\n{o['text'][:900]}\n\n")
