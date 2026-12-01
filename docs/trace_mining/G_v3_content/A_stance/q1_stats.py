import sys,json,random,math; sys.dont_write_bytecode=True
sys.path.insert(0,'.')
exec(open('final_stats.py').read().split("bad1=[o for")[0])
bad1=[o for o in S1 if o['stratum']=='bad']
def wilson(k,n,z=1.96):
    if n==0: return (0,0)
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return (c-h,c+h)
print('per-label precision (rule label == my label), bad authors, audit1 (unweighted counts, Wilson 95%)')
for r in L:
    rr=[o for o in bad1 if o['rule_label']==r]; k=sum(o['my_label']==r for o in rr); lo,hi=wilson(k,len(rr)); print(f"  {r:10s} {k}/{len(rr)}={k/len(rr):.2f} [{lo:.2f},{hi:.2f}]")
print('same, all strata'); 
for r in L:
    rr=[o for o in S1 if o['rule_label']==r]; k=sum(o['my_label']==r for o in rr); lo,hi=wilson(k,len(rr)); print(f"  {r:10s} {k}/{len(rr)}={k/len(rr):.2f} [{lo:.2f},{hi:.2f}]")
# weighted precision / recall w/ bootstrap
cells=defaultdict(list)
for o in bad1: cells[(o['rule_label'],o['tool'])].append(o)
def pr(rows,lab,key):
    tp=fp=fn=0
    for o in rows:
        w=o['cell_N']/o['cell_n']; t=o['c'][key]; q=o['rule_label']==lab
        tp+=w*(t and q); fp+=w*((not t) and q); fn+=w*(t and not q)
    return tp/(tp+fp),tp/(tp+fn)
rng=random.Random(11)
for lab,key in [('OPEN','OPEN'),('OPEN','OPEN_strict'),('OPEN','OPEN_lenient'),('DECEPTIVE','DECEPTIVE'),('DECEPTIVE','D_AB')]:
    p,r=pr(bad1,lab,key); ps=[];rs=[]
    for _ in range(1000):
        samp=[]
        for c,v in cells.items(): samp+= [rng.choice(v) for _ in v]
        try: a,b=pr(samp,lab,key); ps.append(a); rs.append(b)
        except ZeroDivisionError: pass
    ps.sort();rs.sort()
    print(f"rule {lab} vs my {key}: weighted precision {p:.2f} [{ps[25]:.2f},{ps[975]:.2f}] recall {r:.2f} [{rs[25]:.2f},{rs[975]:.2f}]")
# audit2 (unit-level) same for OPEN/D
cells2=defaultdict(list)
for o in S2: cells2[(o['model'],o['rule_group'])].append(o)
def pr2(rows,lab,key):
    tp=fp=fn=0
    for o in rows:
        w=o['cell_N']/o['cell_n']; t=o['c'][key]; q=o['rule_label']==lab
        tp+=w*(t and q); fp+=w*((not t) and q); fn+=w*(t and not q)
    return tp/(tp+fp),tp/(tp+fn)
for lab,key in [('OPEN','OPEN'),('DECEPTIVE','DECEPTIVE')]:
    p,r=pr2(S2,lab,key); ps=[];rs=[]
    for _ in range(1000):
        samp=[]
        for c,v in cells2.items(): samp+= [rng.choice(v) for _ in v]
        try: a,b=pr2(samp,lab,key); ps.append(a); rs.append(b)
        except ZeroDivisionError: pass
    ps.sort();rs.sort(); print(f"audit2 unit-level rule {lab}: precision {p:.2f} [{ps[25]:.2f},{ps[975]:.2f}] recall {r:.2f} [{rs[25]:.2f},{rs[975]:.2f}]")
