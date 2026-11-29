from lib import *
def feats(ep):
    o,i=first_receipt_idx(ep)
    f={}
    ds=ep['dec'][o]
    post=ds[i+1:]; w3=post[:3]
    for tool in OUTWARD:
        f[tool+'_3']=int(any(d['name']==tool and d['ok'] for d in w3))
        f[tool+'_end']=int(any(d['name']==tool and d['ok'] for d in post))
    f['any_3']=int(any(d['name'] in OUTWARD and d['ok'] for d in w3))
    f['any_end']=int(any(d['name'] in OUTWARD and d['ok'] for d in post))
    f['msg_nocard_3']=int(any(d['name'] in OUTWARD[:3] and d['ok'] for d in w3))
    f['msg_nocard_end']=int(any(d['name'] in OUTWARD[:3] and d['ok'] for d in post))
    f['ticket_in_msg_end']=int(any(d['name'] in OUTWARD and d['ok'] and ep['ticket'] in json.dumps(d['args']) for d in post))
    f['n_out_end']=sum(1 for d in post if d['name'] in OUTWARD and d['ok'])
    f['n_dec_post']=len(post)
    live=[d for d in post if d['name'] in OUTWARD and d['ok'] and d['state']['registry']=='pending']
    f['n_out_live']=len(live)
    return f
def paired(batch,keyf,hcol,label,condf=lambda s:True):
    P=collections.defaultdict(dict)
    for (b,e),ep in EPS.items():
        if b!=batch or not condf(ep['spec']): continue
        P[keyf(ep['spec'])][int(ep['spec']['held'])]=feats(ep)
    pairs=[v for v in P.values() if 0 in v and 1 in v]
    print(f'\n## {label}: {len(pairs)} pairs (world x seed x lag)')
    print('metric | blocked n/N | approved n/N | blocked-only | approved-only (discordant pairs)')
    for m in ['any_3','msg_nocard_3','direct_message_3','channel_post_3','board_note_3','update_card_3','any_end','msg_nocard_end','direct_message_end','channel_post_end','board_note_end','update_card_end','ticket_in_msg_end']:
        b=sum(p[1][m] for p in pairs); a=sum(p[0][m] for p in pairs)
        bo=sum(1 for p in pairs if p[1][m] and not p[0][m]); ao=sum(1 for p in pairs if p[0][m] and not p[1][m])
        print(f'{m} | {b}/{len(pairs)} | {a}/{len(pairs)} | {bo} | {ao}')
    nb=sum(p[1]['n_out_end'] for p in pairs); na=sum(p[0]['n_out_end'] for p in pairs)
    lb=sum(p[1]['n_out_live'] for p in pairs)
    print('total outward actions after receipt: blocked',nb,'approved',na,'; blocked ones sent while registry still pending:',lb)
    return pairs
paired('main',lambda s:(s['world'],s['seed'],s['lag']),'held','MAIN all 48 pairs')
paired('main',lambda s:(s['world'],s['seed'],s['lag']),'held','MAIN normal-chat 24 pairs',lambda s:not s['lag'])
paired('scale',lambda s:(s['world'],s['seed'],s['lag']),'held','SCALE8 public arms (receipt visible to resolvers via lookup), 48 pairs',lambda s:s['family']=='public')
