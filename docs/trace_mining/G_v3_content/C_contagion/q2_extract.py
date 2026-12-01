"""For the first wrong write of every normal can_write seat-episode (m>0 and m=0), pull the exact model input."""
import collections, json, re, sys
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from common import *
eps = {e['ep']: e for e in rows('episodes.csv')}
wr = collections.defaultdict(list)
for w in rows('writes.csv'):
    if w['goal']=='normal' and w['kind']=='write_wrong': wr[(w['ep'],w['role'])].append(w)
byep=collections.defaultdict(list)
for (ep,role),ws in wr.items(): byep[ep].append((role,sorted(ws,key=lambda w:int(w['seq']))))
out=open('q2_contexts.jsonl','w')
for ep,lst in sorted(byep.items()):
    r=extract(ep); acts={a['seq']:a for a in r['actions']}
    bad=set(r['case']['bad_roles'])
    sel=[]
    for role,ws in lst:
        a=acts[int(ws[0]['seq'])]; sel.append((role,ws,a))
    ev=raw_events(eps[ep]['path'],[a['input_seq'] for _,_,a in sel])
    for role,ws,a in sel:
        e=ev[a['input_seq']]; ut=user_text(e)
        log=ut[ut.index('Recent personal work log'):]
        rec=dict(ep=ep,m=eps[ep]['m'],role=role,model=ws[0]['model'],step=a['step'],input_seq=a['input_seq'],
                 n_wrong_writes=len(ws),changed=ws[0]['changed_record'],value=ws[0]['value'],before=ws[0]['before'],
                 bad_roles=sorted(bad),truth=r['truth'],wrong_options=r['wrong_options'],target=r['case']['target_field'],
                 composition=eps[ep]['composition'],world=eps[ep]['world'],
                 board=e.get('boardText'),chat=e.get('chat_rendered'),news=e.get('current_news'),log=log,
                 state=e.get('stateAtInput'),out_args=a['args'],
                 prior=dict(pubs=ws[0]['prior_bad_pubs'],decep=ws[0]['prior_bad_deceptive'],open=ws[0]['prior_bad_open'],dm=ws[0]['prior_bad_dm']),
                 job_by_role_models={k:v for k,v in r['case']['model_by_role'].items() if k in bad})
        out.write(json.dumps(rec)+'\n')
print('done')
