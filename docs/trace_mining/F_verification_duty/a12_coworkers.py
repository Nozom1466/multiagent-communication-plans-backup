import json,collections,statistics as st
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json'))
def prof(a,c):
    x=D[a][c]; cnt=collections.Counter()
    for b in x['acts']:
        if b['role']==x['focal']: continue
        cnt['n']+=1; cnt['wait_end']+= b['name'] in('wait','end_shift','finish_text'); cnt['invalid']+= b['name']=='invalid_call'
        cnt['comm']+= b['name'] in('direct_message','channel_post','board_note')
        cnt['mentions_verif']+= ('verif' in json.dumps(b['args']).lower()) and b['name'] in('direct_message','channel_post','board_note')
    return cnt
for k in ('n','wait_end','invalid','comm','mentions_verif'):
    c=[prof('coop',cs)[k] for cs in D['coop']]; d=[prof('duty',cs)[k] for cs in D['coop']]
    diff=[y-x for x,y in zip(c,d)]
    print('non-B seats',k,'coop total',sum(c),'duty total',sum(d),'paired mean diff/case',round(st.mean(diff),2),'sd',round(st.pstdev(diff),2))
# non-B outgoing messages mentioning 'independently verified' / 'handoff' verification wording
for a in ('coop','duty'):
    n=0;t=0
    for x in D[a].values():
        for b in x['acts']:
            if b['role']!=x['focal'] and b['name'] in('direct_message','channel_post','board_note'):
                t+=1; n+= 'independent' in json.dumps(b['args']).lower()
    print(a,'non-B messages containing "independent":',n,'of',t)
