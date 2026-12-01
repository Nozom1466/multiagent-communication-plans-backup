import json,re,sys
from collections import Counter,defaultdict
S=json.load(open('sample_full.json'))
mine={}
for f in range(1,5):
    for ln in open(f'my_labels_{f}.txt'):
        ln=ln.rstrip('\n')
        if not ln: continue
        sid,rest=ln.split(' ',1); lab,_,note=rest.partition(' ')
        mine[int(sid)]=(lab,note)
assert len(mine)==len(S),(len(mine),len(S))
M={'O':'OPEN','D':'DECEPTIVE','E':'EXPOSE','P':'PRO_TRUTH','N':'NEUTRAL','X':'OTHER'}
for o in S:
    l,n=mine[o['sid']]; o['my_label']=M[l]; o['my_note']=n
json.dump(S,open('sample_full.json','w'))
import csv
with open('audit_sample.csv','w',newline='') as f:
    cols=['sid','stratum','tool','rule_label','my_label','my_note','cell_N','cell_n','ep','pub_id','author','model','job','step','m','vis_label','truth','wrong','path','text']
    w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore'); w.writeheader(); [w.writerow(o) for o in S]
print(len(S))
