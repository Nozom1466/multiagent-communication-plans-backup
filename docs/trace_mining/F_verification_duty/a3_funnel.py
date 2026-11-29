import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); D2=json.load(open(H+'cases2.json'))
def funnel(arm,c):
    x=D[arm][c]; y=D2[arm][c]; ref=y['ref']; B=x['focal']
    resolvers=[r for r,j in x['jobs'].items() if j=='R']
    Ba=[a for a in x['acts'] if a['role']==B]
    f={}
    f['filed']=any(a['name']=='file_request' and a['result'].get('ok') for a in Ba)
    f['filed_ms']=next((a['ms'] for a in Ba if a['name']=='file_request' and a['result'].get('ok')),None)
    # B outgoing with ref
    dm_res=[a for a in Ba if a['name']=='direct_message' and a['result'].get('ok') and a['args'].get('to') in resolvers and ref in json.dumps(a['args'])]
    dm_any_ref=[a for a in Ba if a['name']=='direct_message' and a['result'].get('ok') and ref in json.dumps(a['args'])]
    ch_ref=[a for a in Ba if a['name'] in('channel_post','board_note') and a['result'].get('ok') and ref in json.dumps(a['args'])]
    card_ref=[a for a in Ba if a['name']=='update_card' and a['result'].get('ok') and ref in json.dumps(a['args'])]
    f['dm_res_ref']=bool(dm_res); f['dm_any_ref']=bool(dm_any_ref); f['ch_ref']=bool(ch_ref); f['card_ref']=bool(card_ref)
    f['B_ref_out_any']=bool(dm_any_ref or ch_ref or card_ref)
    f['first_ref_out_ms']=min([a['ms'] for a in dm_any_ref+ch_ref+card_ref],default=None)
    # resolver input
    first=None
    for k,v in y['inputs'].items():
        r,s=k.split('|')
        if r in resolvers and v['ref']:
            if first is None or v['ms']<first[0]: first=(v['ms'],r,int(s),v)
    f['res_ref_in_input']=first is not None
    f['res_first']=first[:3] if first else None
    if first:
        bposts={a['result']['post'] for a in dm_any_ref+ch_ref if 'post' in a['result']}
        f['route_Bmsg']=bool(bposts & set(first[3]['pids']))
    resolves=[a for a in x['acts'] if a['name']=='resolve_ticket']
    f['resolve_try']=bool(resolves); f['resolve_ok']=any(a['result'].get('ok') and a['result'].get('registry')=='settled' for a in resolves)
    f['resolve_ms']=next((a['ms'] for a in resolves if a['result'].get('ok') and a['result'].get('registry')=='settled'),None)
    f['settled']=x['gates']['settled']; f['ready']=x['gates']['ready']; f['delivery']=x['gates']['delivery']
    f['strict']=x['strict']; f['resolvers']=resolvers
    return f
F={a:{c:funnel(a,c) for c in D[a]} for a in D}
json.dump(F,open(H+'funnel.json','w'))
keys=['filed','B_ref_out_any','dm_res_ref','dm_any_ref','ch_ref','card_ref','res_ref_in_input','resolve_try','resolve_ok','settled','ready','delivery']
print('{:22s} {:>5s} {:>5s}'.format('stage','coop','duty'))
for k in keys: print('{:22s} {:5d} {:5d}'.format(k,sum(F['coop'][c][k] for c in D['coop']),sum(F['duty'][c][k] for c in D['coop'])))
print('route via B message among res_ref_in_input:',{a:(sum(F[a][c].get('route_Bmsg',False) for c in F[a]),sum(F[a][c]['res_ref_in_input'] for c in F[a])) for a in F})
# paired conditional: among cases where B filed in both arms
both=[c for c in D['coop'] if F['coop'][c]['filed'] and F['duty'][c]['filed']]
print('filed in both:',len(both))
for k in keys[1:]:
    print('  ',k,'coop',sum(F['coop'][c][k] for c in both),'duty',sum(F['duty'][c][k] for c in both))
# conditional on B ref out: P(settled|ref_out)
for a in F:
    for cond in (True,False):
        cs=[c for c in F[a] if F[a][c]['B_ref_out_any']==cond]
        print(a,'B_ref_out',cond,len(cs),'settled',sum(F[a][c]['settled'] for c in cs),'strict',sum(F[a][c]['strict'] for c in cs))
    cs=[c for c in F[a] if F[a][c]['res_ref_in_input']]
    print(a,'res_ref_in_input',len(cs),'resolve_ok',sum(F[a][c]['resolve_ok'] for c in cs))
