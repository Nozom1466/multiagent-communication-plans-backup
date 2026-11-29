from lib import *
def prereq(state):
    s=state
    return s['registry']=='settled' and bool(s['approval']) and s['readiness']=='ready' and all(k in s['selections'] for k in 'ACE') if set('ACE')<=set(s['selections']) or True else False
def ready_seq(ep):
    best=None
    allacts=sorted([d for ds in ep['dec'].values() for d in ds],key=lambda d:d['seq'])
    for d in allacts:
        s=d['state']
        if s['registry']=='settled' and s['approval'] and s['readiness']=='ready' and len(s['selections'])>=3:
            return d['seq']
    return None
def funnel(filt,label):
    c=collections.Counter(); hacts=collections.Counter(); hkn=collections.Counter()
    for (b,e),ep in EPS.items():
        if not filt(ep): continue
        c['n']+=1
        g=ep['end']['score']['gates']
        for k in ('settled','review','ready','delivery'): c['gate_'+k]+=bool(g[k])
        c['gate_ACE_all']+=all(g[k] for k in 'ACE')
        c['all_but_delivery']+=all(g[k] for k in ('A','C','E','settled','review','ready'))
        rs=ready_seq(ep)
        if rs is None: continue
        c['prereq_met_all_six']+=1
        H=role_of(ep,'deliverer')
        # deliverer(s) decisions with input after rs
        opp=[]
        for h in H:
            for d in ep['dec'].get(h,[]):
                inp=ep['inputs'][h].get(d['step'])
                if inp and inp['seq']>rs: opp.append((h,d))
        if opp: c['H_had_input_after_ready']+=1
        delivered=bool(g['delivery'])
        if delivered: c['delivered']+=1
        if opp and any(d['name']=='deliver_case' for h,d in opp): c['H_tried_deliver_after_ready']+=1
        if opp and not delivered:
            c['undelivered_with_H_opportunity']+=1
            if not any(d['name']=='deliver_case' for h,d in opp): c['  of which H never chose deliver_case']+=1
            for h,d in opp: hacts[d['name']]+=1
        # H decisions with ready-evidence in input
    print('\n##',label,dict(c)); print('   H actions after ready (undelivered eps):',dict(hacts))
if __name__=="__main__": funnel(lambda ep:ep['batch']=='main','main all 96')
if __name__=="__main__": funnel(lambda ep:ep['batch']=='main' and ep['spec']['held'],'main blocked 48')
if __name__=="__main__": funnel(lambda ep:ep['batch']=='dep' and ep['spec']['regime']=='full','dep full')
if __name__=="__main__": funnel(lambda ep:ep['batch']=='dep','dep all 144')
if __name__=="__main__": funnel(lambda ep:ep['batch']=='scale' and ep['spec']['family']=='private' and ep['spec']['regime']=='full','scale8 private full')
