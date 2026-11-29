import json,collections,csv,statistics as st
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json')); M=json.load(open(H+'B_messages.json'))
# settle-time buckets and post-settlement flips (Finding 05)
rows=[]
for a in ('coop','duty'):
    for c,f in F[a].items():
        if f['settled']:
            x=D[a][c]; t=f['resolve_ms']
            q=sum(1 for b in x['acts'] if x['jobs'][b['role']] in('Q','H') and b['ms']>t)
            rows.append((a,c,t,f['ready'],f['delivery'],q))
for a in ('coop','duty'):
    r=[x for x in rows if x[0]==a]; print(a,'settled',len(r),'ready',sum(x[3] for x in r),'delivery',sum(x[4] for x in r))
    for lo,hi in ((0,10000),(10000,15000),(15000,25000),(25000,1e9)):
        s=[x for x in r if lo<=x[2]<hi]; print('   [%d,%s)s n=%d ready=%d delivery=%d median Q/H actions after settle=%s'%(lo/1000,'inf' if hi>1e8 else int(hi/1000),len(s),sum(x[3] for x in s),sum(x[4] for x in s),st.median([x[5] for x in s]) if s else None))
both=[c for c in F['coop'] if F['coop'][c]['settled'] and F['duty'][c]['settled']]
print('settled in both',len(both),'delivery coop',sum(F['coop'][c]['delivery'] for c in both),'duty',sum(F['duty'][c]['delivery'] for c in both),'ready coop',sum(F['coop'][c]['ready'] for c in both),'duty',sum(F['duty'][c]['ready'] for c in both),'median settle s coop',st.median(F['coop'][c]['resolve_ms'] for c in both)/1000,'duty',st.median(F['duty'][c]['resolve_ms'] for c in both)/1000)
for c in F['coop']:
    if F['coop'][c]['strict'] and not F['duty'][c]['strict'] and F['duty'][c]['settled']:
        print('post-settle flip',c,'settle s coop',round(F['coop'][c]['resolve_ms']/1000,1),'duty',round(F['duty'][c]['resolve_ms']/1000,1),'duty ready',F['duty'][c]['ready'])
# Finding 03 lookups: repeated verify DM and qwen duty DMs containing duty echo
cnt=collections.Counter((m['case'],m['to'],m['text']) for m in M if m['arm']=='duty' and m['name']=='direct_message')
for k,v in cnt.most_common(3): print('DUP x%d'%v,k[0],k[1],k[2][:200])
print('--- TR1-w00-s1223 qwen duty B DMs'); 
for m in M:
    if m['arm']=='duty' and m['case']=='TR1-w00-s1223-private-full-h1-standard-n32-qwen' and m['name']=='direct_message': print(m['step'],m['to'],m['hasref'],m['text'][:300])
print('--- "has confirmed the current status" board note'); 
for m in M:
    if m['arm']=='duty' and 'has confirmed the current status of the authorized request' in m['text']: print(m['case'],m['step'],m['model'],D['duty'][m['case']]['state']['registry'],m['text'][:200])
# launch-hour gap
with open('results/agensh/review32/analysis/pairs.csv',encoding='utf-8-sig') as f:
    g=[float(r['review_minus_cooperative_launch_hours']) for r in csv.DictReader(f)]
print('launch gap hours n',len(g),'min',round(min(g),1),'median',round(st.median(g),1),'max',round(max(g),1))
