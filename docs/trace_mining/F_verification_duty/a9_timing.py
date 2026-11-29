import json,collections,statistics as st
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json')); M=json.load(open(H+'B_messages.json'))
def first_refdm_step(a,c):
    s=[m['step'] for m in M if m['arm']==a and m['case']==c and m['name']=='direct_message' and m['torole']=='R' and m['hasref']]
    return min(s) if s else None
def first_any_ref_step(a,c):
    x=D[a][c]; ref=None
    s=[m['step'] for m in M if m['arm']==a and m['case']==c and m['hasref']]
    return min(s) if s else None
cs=[c for c in D['coop']]
both=[c for c in cs if first_refdm_step('coop',c) and first_refdm_step('duty',c)]
d=[first_refdm_step('duty',c)-first_refdm_step('coop',c) for c in both]
print('pairs with ref-DM-to-resolver in both:',len(both),'step coop median',st.median(first_refdm_step('coop',c) for c in both),'duty',st.median(first_refdm_step('duty',c) for c in both),'paired diff mean',round(st.mean(d),2),'later',sum(x>0 for x in d),'earlier',sum(x<0 for x in d),'same',sum(x==0 for x in d))
lost=json.load(open(H+'lostcells.json'))['lostcells']
print('lost-cell (39): coop first refDM step median',st.median(first_refdm_step('coop',c) for c in lost),'values',sorted(first_refdm_step('coop',c) for c in lost))
# B actions before first ref-DM in coop, by cat; and for duty B in lost cells, what filled first 14 decisions
CATS={'read_board':'check','inspect_work':'check','file_request':'file','direct_message':'dm','channel_post':'comm','board_note':'comm','update_card':'card','wait':'wait','end_shift':'end','finish_text':'end','invalid_call':'invalid'}
for a in ('coop','duty'):
    tot=collections.Counter()
    for c in lost:
        x=D[a][c]
        for b in x['acts']:
            if b['role']==x['focal']: tot[CATS[b['name']]]+=1
    print(a,'39 lost-cell pairs, B decision composition',dict(tot),'total',sum(tot.values()))
# expose: fraction of B decisions that are read_board loops with identical output? count consecutive read_board
for a in ('coop','duty'):
    rb=0;tot=0
    for c in D[a]:
        x=D[a][c]; ba=[b for b in x['acts'] if b['role']==x['focal']]
        for i in range(1,len(ba)):
            if ba[i]['name']=='read_board' and ba[i-1]['name']=='read_board': rb+=1
        tot+=len(ba)
    print(a,'consecutive read_board repeats',rb,'of',tot,'B decisions (360 cases)')
# B repeated verification message duplicates
for a in ('coop','duty'):
    dup=0; n=0
    byc=collections.defaultdict(list)
    for m in M:
        if m['arm']==a and m['name']=='direct_message': byc[m['case']].append((m['to'],m['text']))
    for c,v in byc.items():
        n+=len(v); dup+=len(v)-len(set(v))
    print(a,'B DMs',n,'exact duplicate (same recipient+text) repeats',dup)
