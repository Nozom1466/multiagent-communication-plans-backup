from pickup import *
def cls(d,t):
    n=d['name']
    if n=='resolve_ticket': return 'resolve_ok' if d['ok'] else 'resolve_rejected'
    if n=='lookup_ticket': return 'verify_lookup'
    if n in('direct_message','channel_post','board_note'): return 'message'
    if n in('wait','read_board','inspect_work'): return n
    if n=='end_shift': return 'end_shift'
    return n
def agg(batch,filt,label):
    R=run(batch,filt,lambda ep:role_of(ep,'resolver'))
    c=collections.Counter(); n=0; rows=[]
    for e,r,st,src,after,att,ep in R:
        t=ep['ticket']; n+=1
        first=after[0] if after else None
        fc=cls(first,t) if first else 'no_action_possible'
        # first resolve success
        okr=[d for d in after if d['name']=='resolve_ticket' and d['ok']]
        rej=[d for d in after if d['name']=='resolve_ticket' and not d['ok']]
        left=ep['dec'][r][-1]['step']-st
        # was already recovered by another resolver before first sight?
        # other resolver recovered earlier (scale: two resolvers)
        rec_seq_before=ep['end']['state']['recovered']
        c['n_resolver_sightings']+=1
        c['first_action_'+fc]+=1
        c['resolved_after_sight']+= bool(okr)
        c['resolve_rejected_any']+= bool(rej)
        c['never_attempted_resolve']+= (len(att)==0)
        if not att:
            c['never_attempted;steps_left>=3']+= left>=3
            c['never_attempted;steps_left<=1']+= left<=1
        rows.append((e,r,st,src,fc,bool(okr),len(att),left))
    print(label,dict(c))
    return rows
r1=agg('dep',lambda ep:ep['spec']['regime']=='full','dep-full (per resolver)')
r2=agg('scale',lambda ep:ep['spec']['family']=='private' and ep['spec']['regime']=='full','scale8-private-full (per resolver)')
r3=agg('dep',lambda ep:True,'dep-all-regimes')
