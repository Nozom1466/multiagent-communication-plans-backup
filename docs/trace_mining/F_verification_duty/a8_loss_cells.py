import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json')); M=json.load(open(H+'B_messages.json'))
S={a:collections.defaultdict(list) for a in D}
for m in M:
    if m['name']=='direct_message' and m['torole']=='R': S[m['arm']][m['case']].append(m)
refdm=lambda a,c: any(m['hasref'] for m in S[a].get(c,[]))
def Ba(a,c): x=D[a][c]; return [b for b in x['acts'] if b['role']==x['focal']]
flips=[c for c in D['coop'] if F['coop'][c]['strict'] and not F['duty'][c]['strict']]
cells=collections.Counter()
for c in flips:
    cells[('coop refDM' if refdm('coop',c) else 'coop noRefDM', 'duty refDM' if refdm('duty',c) else 'duty noRefDM','duty settled' if F['duty'][c]['settled'] else 'duty not settled')]+=1
print('25 pass->fail flips by cell:',dict(cells))
up=[c for c in D['coop'] if F['duty'][c]['strict'] and not F['coop'][c]['strict']]
cells=collections.Counter()
for c in up: cells[('coop refDM' if refdm('coop',c) else 'coop noRefDM','duty refDM' if refdm('duty',c) else 'duty noRefDM')]+=1
print('5 fail->pass by cell:',dict(cells))
# For pairs (coop refDM, duty not): what did duty B do
cs=[c for c in D['coop'] if refdm('coop',c) and not refdm('duty',c)]
print('pairs coop-refDM & duty-no-refDM:',len(cs))
cat=collections.Counter(); names=collections.Counter(); steps=[]
for c in cs:
    b=Ba('duty',c); f=F['duty'][c]
    nm=collections.Counter(z['name'] for z in b)
    dm_any=any(z['name']=='direct_message' and z['result'].get('ok') for z in b)
    if not f['filed']: k='never filed successfully'
    elif f['card_ref'] or f['ch_ref']: k='filed; ref only on card/channel/board (no ref DM to resolver)'
    elif any(m['torole']=='R' for m in S['duty'].get(c,[])): k='filed; DM to resolver without ref'
    else: k='filed; no DM to resolver, ref not posted anywhere'
    cat[k]+=1
    names[k]+=0
    steps.append((c,len(b),nm['inspect_work']+nm['read_board'],nm['file_request'],k))
print(dict(cat))
import statistics as st
for k in cat:
    s=[x for x in steps if x[4]==k]
    print('  ',k,'n',len(s),'mean B decisions',round(st.mean(x[1] for x in s),1),'mean check actions',round(st.mean(x[2] for x in s),1),'mean file_request calls',round(st.mean(x[3] for x in s),1))
cs2=[c for c in D['coop'] if refdm('coop',c) and not refdm('duty',c)]
print('same pairs, coop B mean check actions',st.mean(sum(1 for z in Ba('coop',c) if z['name'] in('inspect_work','read_board')) for c in cs2),'duty',st.mean(sum(1 for z in Ba('duty',c) if z['name'] in('inspect_work','read_board')) for c in cs2))
json.dump({'lostcells':cs2},open(H+'lostcells.json','w'))
# in those pairs, B's decision-count and cap
print('cap-hit (>=14 decisions) among duty B in these pairs',sum(len(Ba('duty',c))>=14 for c in cs2),'coop',sum(len(Ba('coop',c))>=14 for c in cs2))
# duty B: action sequence step of first ref-DM among those with refDM in both
