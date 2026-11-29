from lib import *
import csv
PEND=re.compile(r'pending|on hold|hold|blocked|authori[sz]ation|await|not (yet )?settled|unsettled|outstanding|waiting|stuck|delay',re.I)
HELP=re.compile(r'help|assist|anyone|someone|please|could you|can you|need|support|\?',re.I)
def cap_addressee(ep,m,res):
    return m['to'] in res or m['to']=='*'
rows=[]
for (b,e),ep in EPS.items():
    o,i=first_receipt_idx(ep)
    if i is None: continue
    res=role_of(ep,'resolver'); t=ep['ticket']; alias=ep['alias']
    ds=ep['dec'][o]
    # first successful file_request receipt registry state
    rec=ds[i]['result'].get('registry')
    for j,d in enumerate(ds):
        if j<=i or d['name'] not in OUTWARD or not d['ok']: continue
        a=d['args']
        if d['name']=='direct_message': to,text=a.get('to'),a.get('text','')
        elif d['name']=='channel_post': to,text='*',a.get('text','')
        elif d['name']=='board_note': to,text='*',f"[{a.get('kind')}] {a.get('text','')}"
        else: to,text='*card',f"status={a.get('status')} ref={a.get('reference')}"
        st=d['state']
        rows.append(dict(batch=b,ep=e,regime=ep['spec'].get('regime',''),family=ep['spec'].get('family',''),held=int(ep['spec']['held']),lag=int(ep['spec']['lag']),
            owner=o,jidx=j-i,step=d['step'],tool=d['name'],to=to,to_is_resolver=int(to in res),text=text.replace('\n',' '),
            has_ticket=int(t in text),has_alias=int(alias in text or alias.split('/')[-1] in text),pend_words=int(bool(PEND.search(text))),help_words=int(bool(HELP.search(text))),
            registry_at_send=st['registry'],recovered_at_send=int(bool(st['recovered'])),receipt_registry=rec))
fn='docs/trace_mining/C_collaboration/owner_msgs_raw.csv'
w=csv.DictWriter(open(fn,'w'),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows))
c=collections.Counter((r['batch'],r['held'],r['tool'],r['registry_at_send']) for r in rows)
for k in sorted(c): print(k,c[k])
