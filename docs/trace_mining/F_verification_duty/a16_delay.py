import json,collections,math
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json')); M=json.load(open(H+'B_messages.json'))
fs={}
for m in M:
    if m['name']=='direct_message' and m['torole']=='R' and m['hasref']:
        k=(m['arm'],m['case']); fs[k]=min(fs.get(k,99),m['step'])
bins=[(1,4),(5,8),(9,14)]
print('Cases with B ref-DM to a resolver; first step bucket -> n, settled, strict')
for a in ('coop','duty'):
    for lo,hi in bins:
        cs=[c for c in D[a] if lo<=fs.get((a,c),99)<=hi]
        print(a,'step %d-%d'%(lo,hi),'n',len(cs),'settled',sum(F[a][c]['settled'] for c in cs),'strict',sum(F[a][c]['strict'] for c in cs))
# first action category by arm for Qwen B, outcome
fa=collections.defaultdict(lambda:[0,0])
for a in ('coop','duty'):
    for c,x in D[a].items():
        if x['model_by_role'][x['focal']]!='qwen': continue
        ba=[b for b in x['acts'] if b['role']==x['focal']]
        first=ba[0]['name'] if ba else 'none'
        k=(a,'file_request' if first=='file_request' else 'read_board/inspect_work' if first in('read_board','inspect_work') else 'other')
        fa[k][0]+=1; fa[k][1]+=x['strict']
print('Qwen B (90 pairs): first action -> n, strict',dict(fa))
# Qwen: B decision composition
for a in ('coop','duty'):
    t=collections.Counter()
    for c,x in D[a].items():
        if x['model_by_role'][x['focal']]!='qwen': continue
        for b in x['acts']:
            if b['role']==x['focal']: t[b['name']]+=1
    print(a,'Qwen-B decisions',sum(t.values()),dict(t))
# exact McNemar within Qwen
