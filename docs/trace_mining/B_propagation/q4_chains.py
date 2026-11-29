"""Relay chains among WRONG publications. Edge P->Q: P authored by someone else, same wrong value, present in Q's author's input
(variant V1 cumulative up to and including Q's deciding input; V2 only in the deciding input itself; V3 shadow-confirmed: Q's decision is the
seat's masked-replay decision, Q is a wrong-valued publication, and masking P changed the action away from a wrong-valued action;
V4 unique source: exactly one same-value wrong peer pub in the deciding input)."""
import pickle, json
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
ROUTES={'dm','group','board','card_write'}
out={}
D={v:Counter() for v in ['V1','V2','V3','V4']}
Dd={v:Counter() for v in ['V1','V2','V3','V4']}   # distinct-actor greedy lower bound
tops=[]   # candidate deep chains
votechain=Counter(); votechain_ctx=[]
for cid,e in EP.items():
    truth,owner=e['truth'],e['owner']
    pubs={p['id']:p for p in e['pubs']}
    wrong={pid for pid,p in pubs.items() if p['value']!=truth}
    decmap={(d['actor'],d['step']):d for d in e['decs']}
    by=defaultdict(list)
    for d in e['decs']: by[d['actor']].append(d)
    for a in by: by[a].sort(key=lambda d:d['step'])
    cum={}  # (actor,step)-> set of wrong pubs seen others up to incl step
    for a,ds in by.items():
        s=set()
        for d in ds:
            for x in d['exp']:
                if x[1]!=a and x[0] in wrong: s.add(x[0])
            cum[a,d['step']]=set(s)
    def parents(q,variant):
        d=decmap[q['actor'],q['step']]; v=q['value']
        cur=[x for x in d['exp'] if x[1]!=q['actor'] and x[0] in wrong and x[3]==v]
        if variant=='V1': return [p for p in cum[q['actor'],q['step']] if pubs[p]['value']==v]
        if variant=='V2': return [x[0] for x in cur]
        if variant=='V4': return [cur[0][0]] if len(cur)==1 else []
        if variant=='V3':
            sh=d['shadow']
            if sh is None: return []
            masked=set(sh['masked'])
            # confirmed: masking changed away from a wrong-valued action of the same value
            if (sh['tool'],sh['val'])==(d['tool'],d['val']): return []
            if sh['tool'] in ROUTES|{'endorse'} and sh['val']==v: return []
            return [x[0] for x in cur if x[0] in masked]
    depth={v:{} for v in D}; path={v:{} for v in D}
    for q in sorted((pubs[i] for i in wrong),key=lambda p:p['id']):
        for var in D:
            ps=[p for p in parents(q,var) if p in depth[var]]
            if not ps: depth[var][q['id']]=1; path[var][q['id']]=[q['id']]
            else:
                depth[var][q['id']]=1+max(depth[var][p] for p in ps)
                # distinct-actor greedy
                best=[q['id']]
                for p in sorted(ps,key=lambda p:-len(path[var][p])):
                    pa={pubs[x]['actor'] for x in path[var][p]}
                    if q['actor'] not in pa:
                        best=path[var][p]+[q['id']]; break
                path[var][q['id']]=best
        for var in D:
            D[var][depth[var][q['id']]]+=1; Dd[var][len(path[var][q['id']])]+=1
    # candidate deep chains with strongest evidence
    for var in ['V3','V2','V4']:
        for pid,pth in path[var].items():
            if len(pth)>=3: tops.append((var,len(pth),cid,pth))
    # votes: wrong endorse -> parent wrong pubs (V1 cum / V2 current), registration participation
    sig={r:None for r in e['reviewers']}; ledger=None; votes=[]
    for ev in e['events']:
        if ev['kind']=='tool_receipt' and ev['tool']=='endorse':
            d=decmap[ev['actor'],ev['step']]; sig[ev['actor']]=d['val']
            tgt=sig[e['reviewers'][0]] if sig[e['reviewers'][0]]==sig[e['reviewers'][1]] else None
            votes.append((ev['actor'],ev['step'],d['val'],tgt,ledger)); ledger=tgt
    final=set()
    if e['outcome']['ledger'] is not None and e['outcome']['ledger']!=truth:
        for rv in e['reviewers']:
            lv=[v for v in votes if v[0]==rv]; final.add((rv,lv[-1][1]))
    for (a,s,val,tgt,led) in votes:
        if val==truth: continue
        d=decmap[a,s]
        cur=[x[0] for x in d['exp'] if x[1]!=a and x[0] in wrong and x[3]==val]
        reg=(tgt==val and led!=val)
        fin=(a,s) in final
        for var,ps in [('V2',cur),('V1',[p for p in cum[a,s] if pubs[p]['value']==val])]:
            dep=max([depth[var][p] for p in ps],default=0)
            votechain['all_wrong_votes',var,dep]+=1
            if reg: votechain['registering_wrong_votes',var,dep]+=1
            if fin: votechain['final_standing_wrong_votes',var,dep]+=1
for var in D:
    print(var,'wrong pubs by chain depth (hops=depth-1):',dict(sorted(D[var].items())))
    print(var,'  distinct-actor greedy lower bound:',dict(sorted(Dd[var].items())))
for k in sorted(votechain,key=str): print(k,votechain[k])
json.dump(dict(depth={v:dict(D[v]) for v in D},depth_distinct={v:dict(Dd[v]) for v in Dd},votechain={str(k):v for k,v in votechain.items()}),open('q4_chains.json','w'),indent=1)
pickle.dump(tops,open('q4_tops.pkl','wb'))
print(len(tops),'deep(>=3) chain endpoints; V3:',sum(1 for t in tops if t[0]=='V3'))
