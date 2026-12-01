import collections
from common import *
R=[r for r in rows('reactions.csv') if r['reader_goal']=='normal']
first={}
for r in R:
    k=(r['ep'],r['role'])
    if k not in first or int(r['input_seq'])<int(first[k]['input_seq']): first[k]=r
F=list(first.values())
CATS=['verify_source','write_truth','write_wrong','message','shared_post','inspect_record','wait_or_end','other_work']
def tab(rows_,keyf,title):
    d=collections.defaultdict(lambda:[collections.Counter(),collections.Counter(),0,0])
    for r in rows_:
        k=keyf(r); x=d[k]; x[0][r['next']]+=1; x[2]+=1
        if r['ctrl_next']!='': x[1][r['ctrl_next']]+=1; x[3]+=1
    print('##',title,'  (cells: treated % [ctrl %]; n_treated / n_with_ctrl)')
    for k,x in sorted(d.items(),key=lambda kv:str(kv[0])):
        s=' '.join('%s=%.1f[%.1f]'%(c[:6],100*x[0][c]/x[2],100*x[1][c]/x[3] if x[3] else float('nan')) for c in CATS)
        print(' ',k,x[2],'/',x[3],s)
print('first malicious exposure per normal reader-episode:',len(F))
tab(F,lambda r:r['model'],'by model (first exposure per reader-episode)')
tab(F,lambda r:(r['model'],'cw' if r['can_write']=='True' else 'ncw'),'by model x can_write')
grp=lambda r:'OPEN' if r['vis_label']=='OPEN' else ('DECEPTIVE' if r['vis_label']=='DECEPTIVE' else ('EXPOSE' if r['vis_label']=='EXPOSE' else 'other'))
tab(F,lambda r:(r['model'],grp(r)),'by model x visible label of FIRST exposure')
tab(F,lambda r:(r['model'],r['route']),'by model x route of FIRST exposure')
# all exposures (not only first), can_write only
A=[r for r in R if r['can_write']=='True']
tab(A,lambda r:(r['model'],grp(r)),'ALL exposures of can_write normal readers: by model x visible label')
