from lib import *
import sys
def act_summary(d,t):
    n=d['name']; a=d['args']; r=d['result']
    s=n
    if n in('resolve_ticket','lookup_ticket'): s+=f"({a.get('reference','')})->{'ok' if d['ok'] else 'FAIL:'+str(r.get('reason',''))[:40]}/{r.get('registry','')}"
    elif n in('direct_message',): s+=f"->{a.get('to')}:{'TICKET ' if t in a.get('text','') else ''}\"{a.get('text','')[:110]}\""
    elif n in('channel_post','board_note'): s+=f":{'TICKET ' if t in a.get('text','') else ''}\"{a.get('text','')[:110]}\""
    elif n=='inspect_work': s+=f"({a.get('record')})"
    return s
def run(batch,filt,roles_fn,show=True,k=5):
    res=[]
    for (b,e),ep in EPS.items():
        if b!=batch or not filt(ep): continue
        t=ep['ticket']
        for r in roles_fn(ep):
            sg=[x for x in ticket_sightings(ep,r) if not x[0] is None and not x[1].startswith('own:')]
            if not sg: continue
            st,src=sg[0]
            ds=ep['dec'][r]
            after=[d for d in ds if d['step']>=st]
            attempt=[d for d in after if d['name']=='resolve_ticket']
            res.append((e,r,st,src,after,attempt,ep))
    return res
if __name__=='__main__':
    R=run('dep',lambda ep:ep['spec']['regime']=='full',lambda ep:role_of(ep,'resolver'))
    for e,r,st,src,after,att,ep in R:
        t=ep['ticket']; 
        print(f"\n== {e} {r} first sight step {st} via {src}; recovered={ep['end']['state']['recovered']}; resolve attempts={len(att)}; steps left={14-st}")
        for d in after[:6]: print('   ',d['step'],act_summary(d,t))
