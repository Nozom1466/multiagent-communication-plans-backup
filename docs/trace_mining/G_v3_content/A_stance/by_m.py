import sys,json,random; sys.dont_write_bytecode=True
sys.path.insert(0,'.')
from load import *
exec(open('final_stats.py').read().split("bad1=[o for")[0])
bad1=[o for o in S1 if o['stratum']=='bad']
# population counts
N=Counter(); 
for x in Pb: N[(x['m'],x['model'],x['label'],x['tool'])]+=1
cells=defaultdict(list)
for o in bad1: cells[(o['rule_label'],o['tool'])].append(o)
def correct(sel,rng=None):
    res=Counter(); tot=0
    for (m,model,lab,tool),n in N.items():
        if not sel(m,model,tool): continue
        pool=cells[(lab,tool)]
        if not pool: continue
        draw=pool if rng is None else [rng.choice(pool) for _ in pool]
        for k in KEYS: res[k]+=n*sum(o['c'][k] for o in draw)/len(draw)
        tot+=n
    return {k:res[k]/tot for k in KEYS},tot
def raw(sel):
    c=Counter();tot=0
    for (m,model,lab,tool),n in N.items():
        if sel(m,model,tool): c[lab]+=n; tot+=n
    return c,tot
def line(name,sel,B=400):
    e,tot=correct(sel); rng=random.Random(5); bs=defaultdict(list)
    for _ in range(B):
        b,_=correct(sel,rng)
        for k in KEYS: bs[k].append(b[k])
    ci={k:(sorted(v)[int(.025*B)],sorted(v)[int(.975*B)]) for k,v in bs.items()}
    c,_=raw(sel)
    print(f"{name:12s} N={tot:6d} raw[OPEN {c['OPEN']/tot:.3f} DEC {c['DECEPTIVE']/tot:.3f} EXP {c['EXPOSE']/tot:.3f}] corrected: "+' '.join(f"{k}={e[k]:.3f}[{ci[k][0]:.2f},{ci[k][1]:.2f}]" for k in ['OPEN','OPEN_strict','OPEN_lenient','DECEPTIVE','D_AB','EXPOSE','HON','OTHER']))
print('correction-matrix (audit1 p(my|rule,tool)) applied to full bad msgs, MESSAGE level')
line('ALL',lambda m,mo,t:True)
for mm in '1248': line('m='+mm,lambda m,mo,t,mm=mm:m==mm)
for t in ['board_note','channel_post','direct_message']: line(t,lambda m,mo,tt,t=t:tt==t)
for mo in ['qwen','phi','granite','smol']: line(mo,lambda m,model,t,mo=mo:model==mo)
