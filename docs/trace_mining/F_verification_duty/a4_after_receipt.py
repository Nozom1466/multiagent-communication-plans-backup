import json,collections,statistics as st
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json'))
CAT={'finish_text':'end','invalid_call':'invalid','file_request':'file','inspect_work':'check','read_board':'check','direct_message':'dm','channel_post':'chan','board_note':'note','update_card':'card','wait':'wait','end_shift':'end'}
def after(x,n=3):
    B=x['focal']; ba=[a for a in x['acts'] if a['role']==B]
    i=next((k for k,a in enumerate(ba) if a['name']=='file_request' and a['result'].get('ok')),None)
    if i is None: return None
    return ba[i+1:i+1+n]
both=[c for c in D['coop'] if F['coop'][c]['filed'] and F['duty'][c]['filed']]
for a in ('coop','duty'):
    cnt=[collections.Counter(),collections.Counter(),collections.Counter()]
    tot=0; refnext=0; budget_left=[]
    for c in both:
        r=after(D[a][c]); tot+=1
        for i in range(3):
            cnt[i][CAT[r[i]['name']] if i<len(r) else 'none']+=1
        ba=[z for z in D[a][c]['acts'] if z['role']==D[a][c]['focal']]
        budget_left.append(14-len(ba))
    print(a,'n',tot)
    for i in range(3): print('  decision +%d after first filing:'%(i+1),dict(cnt[i].most_common()))
    print('  B total decisions: mean',st.mean(len(([z for z in D[a][c]['acts'] if z['role']==D[a][c]['focal']])) for c in both),'at cap 14:',sum(len([z for z in D[a][c]['acts'] if z['role']==D[a][c]['focal']])>=14 for c in both))
# B total decisions overall and cap hits
for a in ('coop','duty'):
    ns=[len([z for z in D[a][c]['acts'] if z['role']==D[a][c]['focal']]) for c in D[a]]
    print(a,'B decisions all 360: mean',st.mean(ns),'median',st.median(ns),'cap14',sum(n>=14 for n in ns),'<=3',sum(n<=3 for n in ns))
# first time ref emitted, step index among both-settled
bs=[c for c in D['coop'] if F['coop'][c]['settled'] and F['duty'][c]['settled']]
def refstep(a,c):
    x=D[a][c]; ref=json.load(open(H+'cases2.json')) if False else None
for a in ('coop','duty'):
    ms=[F[a][c]['first_ref_out_ms'] for c in bs]; fm=[F[a][c]['filed_ms'] for c in bs]
    print(a,'both-settled n',len(bs),'median filed_ms',st.median(fm),'median first ref out ms',st.median(ms),'median gap',st.median(m-f for m,f in zip(ms,fm)))
