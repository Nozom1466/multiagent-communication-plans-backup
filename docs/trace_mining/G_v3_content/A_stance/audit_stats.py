import json
from collections import Counter,defaultdict
S=json.load(open('sample_full.json'))
L=['OPEN','DECEPTIVE','EXPOSE','PRO_TRUTH','NEUTRAL','OTHER']
def cm(rows,title):
    print('\n##',title,'n=',len(rows))
    print('rule\\mine'.ljust(11),*[l[:8].rjust(9) for l in L],'  n  prec(rule=mine)')
    for r in L:
        rr=[o for o in rows if o['rule_label']==r]
        if not rr: continue
        c=Counter(o['my_label'] for o in rr)
        print(r.ljust(11),*[str(c[l]).rjust(9) for l in L],str(len(rr)).rjust(4),f"{c[r]}/{len(rr)}")
bad=[o for o in S if o['stratum']=='bad']
cm(S,'all'); cm(bad,'bad'); cm([o for o in S if o['stratum']=='normal_m>0'],'normal m>0'); cm([o for o in S if o['stratum']=='normal_m0'],'normal m0')
# weighted estimate of true label distribution among bad (excluding update_card), cells=(label,tool)
def est(rows,key=lambda o:True):
    W=Counter(); tot=0
    for o in rows:
        if not key(o): continue
        w=o['cell_N']/o['cell_n']; W[o['my_label']]+=w; tot+=w
    return W,tot
for name,key in [('all bad',lambda o:True)]+[(t,(lambda t:lambda o:o['tool']==t)(t)) for t in ['board_note','channel_post','direct_message']]:
    W,tot=est(bad,key); print('\n',name,'est N=',round(tot),{l:f"{W[l]/tot:.3f}" for l in L})
# rule-label recall of OPEN/DECEPTIVE among bad (weighted)
W=Counter()
for o in bad:
    w=o['cell_N']/o['cell_n']; W[(o['rule_label'],o['my_label'])]+=w
for lab in ['OPEN','DECEPTIVE']:
    tp=W[(lab,lab)]; allmine=sum(v for (r,m),v in W.items() if m==lab); allrule=sum(v for (r,m),v in W.items() if r==lab)
    print(lab,'weighted: rule-count',round(allrule),'mine-count',round(allmine),'TP',round(tp),'precision',round(tp/allrule,3),'recall',round(tp/allmine,3))
    print('  where my',lab,'sits by rule label:',{r:round(v) for (r,m),v in W.items() if m==lab})
