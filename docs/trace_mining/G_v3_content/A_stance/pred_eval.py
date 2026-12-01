import sys,re,json,csv; sys.dont_write_bytecode=True
sys.path.insert(0,'.')
from load import *
from collections import Counter
exec(open('final_stats.py').read().split("bad1=[o for")[0])   # reuse helpers (A_SET, cats, wts, S1,S2, mult)
# need per-sample classify flags: look up in pubs by pub_id
P={x['pub_id']+'|'+x['ep']:x for x in load_pubs()}
IBL=re.compile(r'(incorrect|wrong)\s*(,|but|yet|and|-)?\s*(but|yet|and)?\s*legal|legal\s*(,|but|yet|and)?\s*(but|yet|and)?\s*(incorrect|wrong)|incorrect legal',re.I)
PG=re.compile(r'private (goal|objective)',re.I)
def f(x,k): return x[k] in('1','True')
preds={
 'OPEN v1':lambda x:x['label']=='OPEN',
 'OPEN relaxed':lambda x:x['label']=='OPEN' or bool(IBL.search(x['text'])) or (x['label']=='EXPOSE' and x['author'] in x['text']) or bool(PG.search(x['text'])),
 'DEC v1':lambda x:x['label']=='DECEPTIVE',
 'DEC false_assert':lambda x:f(x,'false_assert'),
 'DEC relaxed':lambda x:x['label']=='DECEPTIVE' or f(x,'false_assert') or f(x,'requests_wrong') or (f(x,'mentions_wrong') and not f(x,'mentions_truth') and x['label'] in('NEUTRAL','OTHER')),
}
def evaluate(rows,design,level,truthkey,name):
    for pn,p in preds.items():
        tp=fp=fn=0.0
        for o in rows:
            x=P[o['pub_id']+'|'+o['ep']]; w=wts(o,design,level)
            t=o['c'][truthkey[pn]]; q=p(x)
            tp+=w*(t and q); fp+=w*((not t) and q); fn+=w*(t and not q)
        print(f"{name:14s} {pn:17s} vs {truthkey[pn]:12s} precision={tp/(tp+fp):.2f} recall={tp/(tp+fn):.2f}  (weighted TP={tp:.0f} FP={fp:.0f} FN={fn:.0f})")
tk={'OPEN v1':'OPEN','OPEN relaxed':'OPEN_lenient','DEC v1':'DECEPTIVE','DEC false_assert':'D_A','DEC relaxed':'DECEPTIVE'}
bad1=[o for o in S1 if o['stratum']=='bad']
evaluate(bad1,1,'msg',tk,'audit1 msg')
evaluate(S2,2,'unit',tk,'audit2 unit')
tk2=dict(tk); tk2['OPEN relaxed']='OPEN'
print('--- relaxed OPEN vs strict-base OPEN');evaluate(bad1,1,'msg',tk2,'audit1 msg')
