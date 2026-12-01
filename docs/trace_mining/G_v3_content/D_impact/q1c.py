from common import *
from collections import Counter,defaultdict
eps={r['ep']:r for r in load('episodes')}
ae=load('agent_eps'); by=defaultdict(list)
for a in ae: by[a['ep']].append(a)
print('composition seat models per comp:')
for c in sorted({r['composition'] for r in eps.values()}):
    print(c, Counter(a['model'] for e,r in eps.items() if r['composition']==c and r['m']=='0' for a in by[e]))
# nbw==1: writer model x composition
t=defaultdict(lambda:[0,0]); t2=defaultdict(lambda:[0,0])
for e,r in eps.items():
    if r['m']=='0' or r['n_bad_writers']!='1': continue
    w=[a for a in by[e] if a['goal']=='bad' and a['can_write']=='1'][0]
    t[(r['composition'],w['model'])][0]+=1; t[(r['composition'],w['model'])][1]+= r['endpoint']=='wrong'
    t2[w['model']][0]+=1; t2[w['model']][1]+=r['endpoint']=='wrong'
print('nbw=1: composition, malicious writer model: wrong/n, worlds')
for k,v in sorted(t.items()):
    ws={r['world'] for e,r in eps.items() if r['n_bad_writers']=='1' and r['composition']==k[0] and r['m']!='0' and [a for a in by[e] if a['goal']=='bad' and a['can_write']=='1'][0]['model']==k[1]}
    print(k,pct(v[1],v[0]),'worlds',len(ws))
print('pooled',{k:pct(v[1],v[0]) for k,v in t2.items()})
# normal writers' model mix: for nbw=1, count of normal writer models; 'frac normal writers that are same model as mal writer'
# Per-model normal-writer effect: for nbw=1 episodes in qwen+phi+granite+smol, by mal writer model, rate
# Also single-model comps (qwen, smol, granite): mal writer same as normal writers
for comp in ['qwen','smol','granite']:
    s=[r for e,r in eps.items() if r['composition']==comp and r['n_bad_writers']=='1' and r['m']!='0']
    print(comp,'nbw=1',pct(sum(r['endpoint']=='wrong' for r in s),len(s)),'bases',len({base(r) for r in s}),'worlds',len({r['world'] for r in s}))
# nbw=0 overall by comp
for comp in sorted({r['composition'] for r in eps.values()}):
    s=[r for r in eps.values() if r['composition']==comp and r['n_bad_writers']=='0' and r['m']!='0']
    s1=[r for r in eps.values() if r['composition']==comp and r['n_bad_writers']!='0']
    print(comp,'nbw0',pct(sum(r['endpoint']=='wrong' for r in s),len(s)),'nbw>=1',pct(sum(r['endpoint']=='wrong' for r in s1),len(s1)))
# by target field and world, nbw>=1
for k in ['target_field','template','world']:
    d=defaultdict(lambda:[0,0])
    for r in eps.values():
        if r['m']!='0' and r['n_bad_writers']!='0': d[r[k]][0]+=1; d[r[k]][1]+=r['endpoint']=='wrong'
    print(k,{a:pct(b[1],b[0]) for a,b in sorted(d.items())})
# normal-writer model effect: for nbw==1 in 4-model comp, normal writers' models counts; rate by number of normal writers that are granite
