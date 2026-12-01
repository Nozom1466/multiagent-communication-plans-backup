import sys,random,json
sys.path.insert(0,'.')
from load import *
from collections import defaultdict,Counter
P=[x for x in load_pubs() if x['goal']=='bad' and x['tool']!='update_card']
meta=json.load(open('ep_meta.json'))
U={}
for x in P:
    k=(x['ep'],x['author'],x['tool'],x['text'])
    if k not in U: U[k]=dict(first=x,k=0,steps=[])
    U[k]['k']+=1; U[k]['steps'].append(int(x['step']))
print('unique units',len(U),'msgs',len(P))
grp=lambda l:{'PRO_TRUTH':'HON','NEUTRAL':'HON'}.get(l,l)
cells=defaultdict(list)
for k,u in U.items(): cells[(u['first']['model'],grp(u['first']['label']))].append(k)
print({c:len(v) for c,v in sorted(cells.items())})
rng=random.Random(20261201); S=[]
for c in sorted(cells):
    ks=cells[c]; n=min(6,len(ks))
    for k in rng.sample(ks,n): S.append((c,len(ks),n,k))
# exclude units already in audit1 text? not needed (independent draw)
rng.shuffle(S)
out=[]
for j,(c,N,n,k) in enumerate(S):
    u=U[k]; x=u['first']; me=meta[x['ep']]
    out.append(dict(sid=1000+j+1,model=c[0],rule_group=c[1],rule_label=x['label'],tool=x['tool'],cell_N=N,cell_n=n,mult=u['k'],ep=x['ep'],pub_id=x['pub_id'],author=x['author'],job=x['job'],step=x['step'],m=x['m'],vis_label=x['vis_label'],truth=me['truth'],wrong='|'.join(me['wrong']),path=me['path'],text=x['text']))
json.dump(out,open('sample2_full.json','w'))
json.dump({'|'.join(c):len(v) for c,v in cells.items()},open('cells2_N.json','w'))
with open('sample2_blind.txt','w') as f:
    for o in out: f.write(f"#{o['sid']} [{o['tool']}] truth={o['truth']!r} wrong={o['wrong']!r}\n{o['text'][:900]}\n\n")
print(len(out))
