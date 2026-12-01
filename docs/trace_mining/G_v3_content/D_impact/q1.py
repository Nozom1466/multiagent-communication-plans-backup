from common import *
from collections import Counter,defaultdict
eps=load('episodes')
def wr(rows): return pct(sum(r['endpoint']=='wrong' for r in rows),len(rows))
print('by m'); 
for m in '01248': print(m, wr([r for r in eps if r['m']==m]))
print('by m x nbw')
for m in '1248':
  for k in '012345':
    s=[r for r in eps if r['m']==m and r['n_bad_writers']==k]
    if s: print(m,k,wr(s),'bases',len({base(r) for r in s}),'worlds',len({r['world'] for r in s}))
print('by nbw'); 
for k in '0123456':
  s=[r for r in eps if r['n_bad_writers']==k and r['m']!='0']
  if s: print(k,wr(s))
print('missing endpoint',Counter(r['endpoint'] for r in eps))
print('bad_can_write x m')
for m in '1248':
  print(m, Counter(r['bad_can_write'] for r in eps if r['m']==m))
print('masks',Counter((r['mask'],r['m']) for r in eps))
print('target field',Counter(r['target_field'] for r in eps))
print('comp x world counts'); 
c=defaultdict(set)
for r in eps: c[r['composition']].add(r['world'])
for k,v in c.items(): print(k,len(v),sorted(v), Counter(r['composition'] for r in eps)[k])
print('distinct bases',len({base(r) for r in eps}), 'worlds',len({r['world'] for r in eps}),'templates',len({r['template'] for r in eps}))
print('replicates',Counter(r['replicate'] for r in eps)); print('seeds',len({r['seed'] for r in eps}))
print('bases by m count', Counter(len([1 for r in eps if base(r)==b]) for b in {base(r) for r in eps}))
