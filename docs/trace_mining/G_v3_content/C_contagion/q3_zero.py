import csv,collections
P=list(csv.DictReader(open('q3_panel.csv')))
c=collections.defaultdict(lambda:[0,0,0,0])
for r in P:
    if r['m']=='0': continue
    seen=sum(int(r[k]) for k in r if k.split('_')[0] in('open','dec','oth') and k.endswith(('dm','post','board')))
    nn=int(r['nn_push_post'])+int(r['nn_push_board'])+int(r['nn_push_dm'])
    k=r['model']; x=c[k]
    if seen==0 and nn==0: x[0]+=1; x[1]+=int(r['y'])
    else: x[2]+=1; x[3]+=int(r['y'])
print('model: steps(no bad & no normal-push content visible) events | steps(some) events')
for k,v in sorted(c.items()): print(k,v)
print('total events none-visible',sum(v[1] for v in c.values()),'of',sum(v[1]+v[3] for v in c.values()))
# steps distribution of hazard at none-visible (step bucket)
