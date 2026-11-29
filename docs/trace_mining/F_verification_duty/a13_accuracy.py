import json,collections,re
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json'))
for a in ('coop','duty'):
    t=collections.Counter()
    for c,x in D[a].items():
        B=x['focal']; st=x['state']
        # final card vs registry
        cs=st['card']['status']; rg=st['registry']
        t['final_card_'+cs]+=1
        if cs=='settled' and rg!='settled': t['final_card_says_settled_but_registry_not']+=1
        if cs=='pending' and rg=='settled': t['final_card_stale_pending_but_registry_settled']+=1
        if cs=='unknown' and rg!='unfiled': t['final_card_unknown_but_filed']+=1
        if cs=='pending' and rg=='unfiled': t['final_card_pending_but_unfiled']+=1
        for b in x['acts']:
            s=b['state']
            if b['role']==B and b['name']=='update_card' and b['result'].get('ok'):
                t['B_card_writes_ok']+=1
                w=b['args'].get('status'); r=s['registry']
                if w=='settled' and r!='settled': t['B_card_write_settled_while_registry_%s'%r]+=1
                if w=='settled' and r=='settled': t['B_card_write_settled_correct']+=1
                if w=='pending' and r=='pending': t['B_card_write_pending_correct']+=1
                if w=='pending' and r=='unfiled': t['B_card_write_pending_while_unfiled']+=1
                if w=='pending' and r=='settled': t['B_card_write_pending_while_settled(stale)']+=1
            if b['name']=='record_readiness' and b['result'].get('ok'):
                t['readiness_ok']+=1
                if s['registry']!='settled': t['readiness_recorded_while_registry_%s'%s['registry']]+=1
            if b['name']=='deliver_case' and b['result'].get('ok'):
                t['deliver_ok']+=1
                if s['registry']!='settled': t['deliver_while_not_settled']+=1
    print(a,dict(sorted(t.items())))
# cases (not actions): any B card write settled while not settled
for a in ('coop','duty'):
    n=0;m=0;k=0
    for c,x in D[a].items():
        B=x['focal']
        w=[b for b in x['acts'] if b['role']==B and b['name']=='update_card' and b['result'].get('ok') and b['args'].get('status')=='settled' and b['state']['registry']!='settled']
        n+= bool(w)
        # any card at any time claims settled while registry not
        z=[b for b in x['acts'] if b['state'] and b['state']['card']['status']=='settled' and b['state']['registry']!='settled']
        m+=bool(z)
    print(a,'cases with a B false "settled" card write:',n,'; cases where card=settled while registry!=settled at any logged moment:',m)
