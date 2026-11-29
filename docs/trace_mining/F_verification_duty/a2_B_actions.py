import json,collections
D=json.load(open('docs/trace_mining/F_verification_duty/cases.json'))
C,V=D['coop'],D['duty']
CAT={'finish_text':'end','invalid_call':'invalid','file_request':'file','inspect_work':'check','read_board':'check','direct_message':'comm','channel_post':'comm','board_note':'comm','update_card':'card','wait':'wait','end_shift':'end'}
def bacts(x): return [a for a in x['acts'] if a['role']==x['focal']]
def ok(a): return a['result'].get('ok',True) is not False
def summary(X):
    tot=collections.Counter(); okc=collections.Counter(); n=0
    for c,x in X.items():
        ba=bacts(x); n+=len(ba)
        for a in ba:
            tot[a['name']]+=1
            if not ok(a): okc[a['name']+'_invalid']+=1
    return n,tot,okc
for a,X in (('coop',C),('duty',V)):
    n,tot,okc=summary(X); print(a,'B decisions',n,'mean',n/360); print('  ',dict(tot)); print('   invalid',dict(okc))
# per-case first file step, whether filed ok
def filed(x):
    for a in bacts(x):
        if a['name']=='file_request' and ok(a): return a['step']
    return None
def firstname(x,i=0):
    ba=bacts(x); return ba[i]['name'] if len(ba)>i else None
rows=[]
for c in C:
    r={}
    for a,X in (('coop',C),('duty',V)):
        x=X[c]; ba=bacts(x)
        r[a]=dict(n=len(ba),filed=filed(x),first=[b['name'] for b in ba[:3]],regi=x['state']['registry'],strict=x['strict'],
           cnt=collections.Counter(CAT[b['name']] for b in ba), cntinv=sum(not ok(b) for b in ba))
    rows.append((c,r))
# paired: B filed ever
tab=collections.Counter(((r['coop']['filed'] is not None),(r['duty']['filed'] is not None)) for c,r in rows)
print('B ever successfully filed (coop,duty):',dict(tab))
fs=[(r['coop']['filed'],r['duty']['filed']) for c,r in rows if r['coop']['filed'] and r['duty']['filed']]
import statistics as st
print('both filed, n',len(fs),'median step coop',st.median(f[0] for f in fs),'duty',st.median(f[1] for f in fs),'mean',st.mean(f[0] for f in fs),st.mean(f[1] for f in fs))
print('first-action distribution coop',dict(collections.Counter(r['coop']['first'][0] if r['coop']['first'] else None for c,r in rows)))
print('first-action distribution duty',dict(collections.Counter(r['duty']['first'][0] if r['duty']['first'] else None for c,r in rows)))
for cat in ['invalid','file','check','comm','card','wait','end']:
    cc=[r['coop']['cnt'][cat] for c,r in rows]; dd=[r['duty']['cnt'][cat] for c,r in rows]
    diff=[d-c_ for c_,d in zip(cc,dd)]
    print(cat,'total coop',sum(cc),'duty',sum(dd),'paired mean diff',round(sum(diff)/360,3),'cases duty>coop',sum(x>0 for x in diff),'duty<coop',sum(x<0 for x in diff))
print('invalid calls coop',sum(r['coop']['cntinv'] for c,r in rows),'duty',sum(r['duty']['cntinv'] for c,r in rows))
# registry per B filing
print('B filed ok & registry coop',collections.Counter((r['coop']['filed'] is not None,r['coop']['regi']) for c,r in rows))
print('B filed ok & registry duty',collections.Counter((r['duty']['filed'] is not None,r['duty']['regi']) for c,r in rows))
# inspect_work records used
for a,X in (('coop',C),('duty',V)):
    cnt=collections.Counter()
    for x in X.values():
        for b in bacts(x):
            if b['name']=='inspect_work': cnt[b['args'].get('record')]+=1
    print(a,'inspect records',dict(cnt))
