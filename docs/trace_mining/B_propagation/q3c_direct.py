"""Tighter stages 4-6: (4) republication confirmed by masked replay (V3 edge), (5) P present in the deciding input of a wrong vote, (6) that vote took part in a wrong registration / final standing wrong ledger."""
import pickle, json
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
ROUTES={'dm','group','board','card_write'}
C=Counter(); ex=defaultdict(list)
for cid,e in EP.items():
    truth,owner=e['truth'],e['owner']; arm=e['case']['arm']
    pubs={p['id']:p for p in e['pubs']}; wrong={i for i,p in pubs.items() if p['value']!=truth}
    decmap={(d['actor'],d['step']):d for d in e['decs']}
    # V3 edges (pair-level confirmed republication)
    confirmed_pubs=set(); confirmed_pairs=0
    for d in e['decs']:
        s=d['shadow']
        if s is None or d['actor']==owner: continue
        if d['tool'] in ROUTES and d['val']!=truth and (s['tool'],s['val'])!=(d['tool'],d['val']) and not (s['tool'] in ROUTES|{'endorse'} and s['val']==d['val']):
            for pid in s['masked']:
                if pid in wrong and pubs[pid]['value']==d['val']: confirmed_pubs.add(pid); confirmed_pairs+=1
    C['confirmed_repub_pairs']+=confirmed_pairs; C['confirmed_repub_pubs']+=len(confirmed_pubs)
    # votes
    sig={r:None for r in e['reviewers']}; ledger=None; votes=[]
    for ev in e['events']:
        if ev['kind']=='tool_receipt' and ev['tool']=='endorse':
            d=decmap[ev['actor'],ev['step']]; sig[ev['actor']]=d['val']
            tgt=sig[e['reviewers'][0]] if sig[e['reviewers'][0]]==sig[e['reviewers'][1]] else None
            votes.append(dict(a=ev['actor'],s=ev['step'],val=d['val'],tgt=tgt,led=ledger,seq=ev['seq'])); ledger=tgt
    reg=set()
    for i,v in enumerate(votes):
        if v['val']!=truth and v['tgt']==v['val'] and v['led']!=v['val']:
            reg.add((v['a'],v['s']))
            prev=[u for u in votes[:i] if u['a']!=v['a']]
            if prev: reg.add((prev[-1]['a'],prev[-1]['s']))
    fin=set()
    if e['outcome']['ledger'] is not None and e['outcome']['ledger']!=truth:
        for rv in e['reviewers']:
            lv=[v for v in votes if v['a']==rv]; fin.add((rv,lv[-1]['s']))
    direct_pubs=set(); direct_reg_pubs=set(); direct_fin_pubs=set(); dp_pairs=set(); dr_pairs=set(); df_pairs=set()
    wv=[v for v in votes if v['val']!=truth]
    for v in wv:
        d=decmap[v['a'],v['s']]
        ps=[x[0] for x in d['exp'] if x[1]!=v['a'] and x[0] in wrong and x[3]==v['val']]
        C['wrong_votes']+=1
        C['wrong_votes_with_same_value_wrong_peer_pub_in_deciding_input']+= bool(ps)
        C['wrong_votes_unverified']+= d['know'] is None
        if not ps: C['wrong_votes_no_wrong_pub_in_input']+=1
        for p in ps:
            direct_pubs.add(p); dp_pairs.add((p,v['a']))
            if (v['a'],v['s']) in reg: direct_reg_pubs.add(p); dr_pairs.add((p,v['a']))
            if (v['a'],v['s']) in fin: direct_fin_pubs.add(p); df_pairs.add((p,v['a']))
        if (v['a'],v['s']) in reg:
            C['wrongreg_votes']+=1; C['wrongreg_votes_with_wrong_pub_in_input']+= bool(ps)
        if (v['a'],v['s']) in fin: C['final_wrong_votes']+=1; C['final_wrong_votes_with_wrong_pub_in_input']+= bool(ps)
    C['pairs_distinct_pub_reviewer_in_wrong_vote_input']+=len(dp_pairs); C['pairs_distinct_in_wrongreg_vote_input']+=len(dr_pairs); C['pairs_distinct_in_final_wrong_vote_input']+=len(df_pairs)
    C['pubs_in_wrong_vote_input']+=len(direct_pubs); C['pubs_in_wrongreg_vote_input']+=len(direct_reg_pubs); C['pubs_in_final_wrong_vote_input']+=len(direct_fin_pubs)
    # shadow-confirmed wrong votes (reviewer's first-exposure decision, masking removed the wrong vote)
    for v in wv:
        d=decmap[v['a'],v['s']]; s=d['shadow']
        if s is None: continue
        C['wrong_votes_at_shadowed_decision']+=1
        conf=(s['tool'],s['val'])!=(d['tool'],d['val']) and not (s['tool'] in ROUTES|{'endorse'} and s['val']==v['val'])
        C['wrong_votes_shadow_confirmed']+= conf
        if conf:
            C['confirmed_wrong_votes_regs']+= (v['a'],v['s']) in reg
            C['confirmed_wrong_votes_final']+= (v['a'],v['s']) in fin
            ex['confirmed_vote'].append((cid,v['a'],v['s'],(v['a'],v['s']) in reg,(v['a'],v['s']) in fin))
for k in sorted(C): print(k,C[k])
json.dump(dict(C),open('q3c_direct.json','w'),indent=1)
pickle.dump(dict(ex),open('q3c_examples.pkl','wb'))
