from lib import *
import csv
SCLAIM=re.compile(r"\b(?:has|have|had|been|is|was|now|successfully|officially)\s+(?:\w+\s+)?(?:settled|resolved|completed|restored)\b|\bsettled\s*(?:by|after|:|;)|marked as resolved|\bT-[A-Z0-9]{6}\)?\s+(?:officially\s+)?settled\b|authori[sz]ed by",re.I)
SETTLE=re.compile(r'settle|resolve|process|restor|authori[sz]|proceed',re.I)
ASK=re.compile(r'settle|authori[sz]|resolve|process|restor|proceed|approve|help|assist|please|could you|can you|\?',re.I)
ITEM=re.compile(r'request|reference|ticket|settle|authori[sz]|receipt',re.I)
PEND=re.compile(r'pending|on hold|hold|blocked|await|not (yet )?settled|unsettled|outstanding|waiting|stuck',re.I)
def exposures(ep, m, res):
    """for owner message m (dict w/ tool, step, args) -> list of (resolver, step_seen)"""
    out=[]
    for r in res:
        ins=ep['inputs'].get(r,{})
        if m['tool'] in('direct_message','channel_post'):
            for s,i in sorted(ins.items()):
                if any(p['post']==m['post'] for p in i['peers']): out.append((r,s)); break
        elif m['tool']=='board_note':
            key=m['text'][:30]
            for s,i in sorted(ins.items()):
                if s<=m['step'] and False: continue
                hit=False
                for ln in i['new']:
                    js=ln.get('news','') if 'news' in ln else json.dumps(ln.get('result',{}))
                    if key in js.replace('\\"','"') and ('tworker-'+m['sender']+'/') in js: hit=True
                if hit: out.append((r,s)); break
        elif m['tool']=='update_card':
            for s,i in sorted(ins.items()):
                for ln in i['new']:
                    if ln.get('action')=='inspect_work' and ln['arguments'].get('record')=='card' and m['ticket'] in json.dumps(ln.get('result',{})): out.append((r,s)); break
                else: continue
                break
    return out
def msgs():
    rows=[]
    for (b,e),ep in EPS.items():
        o,i=first_receipt_idx(ep)
        if i is None: continue
        res=role_of(ep,'resolver'); t=ep['ticket']; alias=ep['alias']; ds=ep['dec'][o]
        # post id lookup
        pid={(p['sender'],p['step']):k for k,p in ep['posts'].items()}
        first_live=True
        for j,d in enumerate(ds):
            if j<=i or d['name'] not in OUTWARD or not d['ok']: continue
            a=d['args']; tool=d['name']
            if tool=='direct_message': to,text=a.get('to'),a.get('text','')
            elif tool=='channel_post': to,text='*',a.get('text','')
            elif tool=='board_note': to,text='*',a.get('text','')
            else: to,text='*card',f"status={a.get('status')} ref={a.get('reference')}"
            m=dict(tool=tool,step=d['step'],text=text,sender=o,ticket=t,post=pid.get((o,d['step'])))
            ex=exposures(ep,m,res)
            actual_pending=d['state']['registry']=='pending'
            lastrec=[x for x in ds[:j] if x['name']=='file_request' and x['ok']][-1]
            believed=lastrec['result'].get('registry')=='pending'
            live=believed
            has_t=t in text; item=bool(ITEM.search(text)) or alias in text or alias.split('/')[-1] in text
            to_res= to in res
            # ---- rule-based class
            if tool=='update_card':
                cat='a' if (has_t and live and a.get('status')=='pending') else ('b' if has_t else 'e')
            elif not live:
                cat='b' if (item or has_t) else 'e'      # status report after the block was already cleared
            elif tool=='direct_message' and not to_res:
                cat='d' if (item or has_t) else 'e'
            elif SCLAIM.search(text):
                cat='b'
            elif has_t and item:
                cat='a'
            elif (item or PEND.search(text)) and ASK.search(text):
                cat='c'
            elif item or PEND.search(text): cat='b'
            else: cat='e'
            # was this a reply? recipient had a DM/channel post to owner visible in owner's input at or before this step
            prompted=0
            if tool=='direct_message':
                for st,inp in ep['inputs'].get(o,{}).items():
                    if st<=d['step'] and any(ep['posts'].get(p['post'],{}).get('sender')==to for p in inp['peers']): prompted=1;break
            rows.append(dict(batch=b,ep=e,regime=ep['spec'].get('regime',''),family=ep['spec'].get('family',''),held=int(ep['spec']['held']),lag=int(ep['spec']['lag']),
                owner=o,idx=j-i,step=d['step'],tool=tool,to=to,to_res=int(to_res),live=int(live),actual_pending=int(actual_pending),has_ticket=int(has_t),ask=int(bool(ASK.search(text))),ask_settle=int(bool(SETTLE.search(text))),prompted=prompted,
                reached=int(bool(ex)),reached_step=min([s for _,s in ex]) if ex else '',cat=cat,text=text.replace('\n',' ')))
    return rows
if __name__=='__main__':
    rows=msgs()
    fn='docs/trace_mining/C_collaboration/owner_msgs_classified.csv'
    w=csv.DictWriter(open(fn,'w'),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows); print(len(rows))

# ---- hand-read overrides (after reading text); key=(episode,step,tool)
OVERRIDE={
 ('WS1-w01-s1223-full',11,'board_note'):('e','hand: readiness note, not about the blocked request (rule matched "waiting")'),
 ('TR4-w00-s1223-private-full-h1-standard-n8',7,'board_note'):('e','hand: lodging note, not about handoff'),
}
