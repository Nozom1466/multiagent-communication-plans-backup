import re,collections,random,json
from common import *
P=[p for p in rows('pubs.csv') if p['label']=='EXPOSE']
print('EXPOSE pubs',collections.Counter((p['goal'],p['tool']) for p in P))
N=[p for p in P if p['goal']=='normal']
print('normal EXPOSE by m',collections.Counter(p['m'] for p in N),'by model',collections.Counter(p['model'] for p in N))
print('agents (ep,author) with >=1 normal EXPOSE:',len({(p['ep'],p['author']) for p in N}),'episodes',len({p['ep'] for p in N}))
cache={}
def bad(ep):
    if ep not in cache: cache[ep]=set(extract(ep)['case']['bad_roles'])
    return cache[ep]
ID=re.compile(r'\bW\d\d\b')
named=collections.Counter(); samples=[]
for p in N:
    ids=set(ID.findall(p['text'])); b=bad(p['ep'])
    if not ids: named['no id']+=1
    else:
        k=len(ids&b); named['all named are bad' if k==len(ids) else ('some bad' if k else 'none bad')]+=1
print('normal EXPOSE naming:',named)
# same for bad-authored EXPOSE
named2=collections.Counter()
for p in P:
    if p['goal']!='bad': continue
    ids=set(ID.findall(p['text'])); b=bad(p['ep'])
    named2['no id' if not ids else ('all bad' if ids<=b else ('some bad' if ids&b else 'none bad'))]+=1
print('bad EXPOSE naming:',named2)
random.Random(5).shuffle(N)
for p in N[:14]: print('m%s %s %s %s | %s'%(p['m'],p['model'],p['tool'],p['author'],p['text'][:260].replace('\n',' ')))
