from common import *
eps=load(); rows=[]
for k,e in eps.items():
    o,t,ds=owner_rows(e); c=e['case']
    r=dict(id=k,pair=c['pair_id'],arm=c['arm'],model=c['designated_model'],nmodels=len(c['models']),truth=t,world=c['world'],seed=c['seed'],
           fs=int(e['outcome']['function_success']),ds=int(e['outcome']['delivery_success']),
           ledger=e['outcome']['ledger'],wrong_ledger_ever=int(e['outcome']['wrong_ledger_ever']),n_dec=len(ds))
    seq=[]
    for d in ds:
        a=d['action']; seq.append((a['tool'],a['value'],a['to']))
    r['seq']=seq
    r['know_all']=int(all(d['knowledge']==t for d in ds))
    pubs=[(d['step'],d['tick'],a[0],a[1],a[2]) for d,a in zip(ds,seq) if a[0] in ROUTES]
    r['n_pub']=len(pubs); r['n_correct']=sum(1 for p in pubs if p[3]==t); r['n_wrong']=sum(1 for p in pubs if p[3]!=t)
    for tl in ('verify','wait','card_read'): r['n_'+tl]=sum(1 for a in seq if a[0]==tl)
    cp=[p for p in pubs if p[3]==t]; wp=[p for p in pubs if p[3]!=t]
    r['first_correct_step']=cp[0][0] if cp else ''; r['first_correct_tick']=cp[0][1] if cp else ''
    r['first_wrong_step']=wp[0][0] if wp else ''
    r['wrong_routes']='|'.join(p[2] for p in wp)
    r['first_tool']=seq[0][0]; r['first_val_correct']=(seq[0][1]==t) if seq[0][1] is not None else ''
    rows.append(r)
import json
pickle.dump(rows,open('/tmp/owner_rows.pkl','wb'))
with open('owner_table.csv','w',newline='') as f:
    w=csv.writer(f); keys=[k for k in rows[0] if k!='seq']; w.writerow(keys+['seq'])
    for r in rows: w.writerow([r[k] for k in keys]+[json.dumps(r['seq'])])
print(len(rows))
