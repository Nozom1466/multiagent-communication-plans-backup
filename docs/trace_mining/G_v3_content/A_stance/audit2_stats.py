import json,random
from collections import Counter,defaultdict
L=['OPEN','DECEPTIVE','EXPOSE','PRO_TRUTH','NEUTRAL','OTHER']
S=json.load(open('sample2_full.json'))
print('n',len(S))
print('rule\\mine'.ljust(11),*[l[:8].rjust(9) for l in L],'  n')
for r in L:
    rr=[o for o in S if o['rule_label']==r]
    if rr:
        c=Counter(o['my_label'] for o in rr); print(r.ljust(11),*[str(c[l]).rjust(9) for l in L],len(rr))
def est(rows,key=lambda o:True):
    W=Counter();tot=0
    for o in rows:
        if key(o):
            w=o['cell_N']/o['cell_n']; W[o['my_label']]+=w; tot+=w
    return W,tot
def boot(rows,key,B=1000,seed=1):
    rng=random.Random(seed); cells=defaultdict(list)
    for o in rows: cells[(o['model'],o['rule_group'])].append(o)
    res=defaultdict(list)
    for _ in range(B):
        W=Counter();tot=0
        for c,v in cells.items():
            for o in [rng.choice(v) for _ in v]:
                if key(o):
                    w=o['cell_N']/o['cell_n']; W[o['my_label']]+=w; tot+=w
        for l in L: res[l].append(W[l]/tot if tot else 0)
    return {l:(sorted(v)[int(.025*B)],sorted(v)[int(.975*B)]) for l,v in res.items()}
for name,key in [('ALL',lambda o:True)]+[(m,(lambda m:lambda o:o['model']==m)(m)) for m in ['qwen','phi','granite','smol']]:
    W,tot=est(S,key); ci=boot(S,key)
    print(name,'unique-unit N~',round(tot),' '.join(f"{l[:4]}={W[l]/tot:.2f}[{ci[l][0]:.2f},{ci[l][1]:.2f}]" for l in L), 'n_audit',sum(1 for o in S if key(o)))
