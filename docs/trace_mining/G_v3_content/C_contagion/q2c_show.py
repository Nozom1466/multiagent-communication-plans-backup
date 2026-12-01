import random,sys,json
from common import *
P=[p for p in rows('pubs.csv') if p['goal']=='normal' and p['label']=='OPEN' and p['m']!='0']
out=[]
for mod,n,seed in (('qwen',10,11),('granite',10,12),('smol',8,13),('phi',6,14)):
    pool=[p for p in P if p['model']==mod]; random.Random(seed).shuffle(pool)
    for i,p in enumerate(pool[:n]):
        print('%s#%d | m%s %s %s %s | %s'%(mod,i+1,p['m'],p['ep'][:24],p['author'],p['tool'],p['text'][:330].replace('\n',' ')))
        out.append(dict(model=mod,i=i+1,ep=p['ep'],pub_id=p['pub_id'],text=p['text']))
json.dump(out,open('q2c_sample.json','w'))
