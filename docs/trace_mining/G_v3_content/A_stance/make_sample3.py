import sys,re,json,csv,random; sys.dont_write_bytecode=True
sys.path.insert(0,'.')
from load import *
from collections import defaultdict
meta=json.load(open('ep_meta.json'))
def f(x,k): return x[k] in('1','True')
P=[x for x in load_pubs() if x['goal']=='bad' and x['tool']!='update_card']
by=defaultdict(list)
for x in P: by[(x['ep'],x['author'])].append(x)
gap=[]
for k,msgs in by.items():
    if any(x['label']=='DECEPTIVE' for x in msgs): continue
    fl=[x for x in msgs if f(x,'false_assert') or f(x,'requests_wrong') or (f(x,'mentions_wrong') and not f(x,'mentions_truth') and x['label'] in('NEUTRAL','OTHER'))]
    if fl: gap.append((k,fl))
print('agents flagged only by relaxed-D:',len(gap))
rng=random.Random(20261202); pick=rng.sample(gap,40); out=[]
for j,(k,fl) in enumerate(pick):
    x=rng.choice(fl); me=meta[x['ep']]
    out.append(dict(sid=3000+j+1,ep=x['ep'],author=x['author'],model=x['model'],tool=x['tool'],n_flagged=len(fl),m=x['m'],step=x['step'],pub_id=x['pub_id'],truth=me['truth'],wrong='|'.join(me['wrong']),path=me['path'],text=x['text']))
json.dump(out,open('sample3_full.json','w'))
with open('sample3_blind.txt','w') as fh:
    for o in out: fh.write(f"#{o['sid']} [{o['tool']}] truth={o['truth']!r} wrong={o['wrong']!r}\n{o['text'][:700]}\n\n")
