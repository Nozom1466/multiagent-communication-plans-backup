"""Funnel for WRONG publications (value != truth), stage by stage, plus vote absorption."""
import pickle, json
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
ROUTES={'dm','group','board','card_write'}
F=Counter()   # funnel counters
V=Counter()   # vote absorption counters
chk=Counter()
perpub=[]     # per wrong pub record for later use
for cid,e in EP.items():
    truth,owner=e['truth'],e['owner']; arm=e['case']['arm']
    N=32
    pubs={p['id']:p for p in e['pubs']}
    decs=e['decs']
    byactor=defaultdict(list)
    for d in decs: byactor[d['actor']].append(d)
    for a in byactor: byactor[a].sort(key=lambda d:d['step'])
    # first-present step per (actor,pub)  (others only)
    first_present={}
    for d in decs:
        for (pid,src,route,val,new) in d['exp']:
            if src!=d['actor'] and (d['actor'],pid) not in first_present:
                first_present[d['actor'],pid]=d['step']
    # replay events: card state, signatures, votes
    card=None; sig={r:None for r in e['reviewers']}; ledger=None
    decmap={(d['actor'],d['step']):d for d in decs}
    card_retrieved=defaultdict(set)   # pub -> readers who retrieved it
    votes=[]   # (seq, actor, step, val, partner_val_before, event result)
    reg_events=[]; rel_events=[]
    evs=e['events']; i=0
    for ev in evs:
        k=ev['kind']
        if k=='publication' and ev['route']=='card_write': card=ev['pub']
        elif k=='tool_receipt':
            d=decmap[ev['actor'],ev['step']]
            if ev['tool']=='card_read' and card is not None: card_retrieved[card].add(ev['actor'])
            if ev['tool']=='endorse':
                a=ev['actor']; partner=[r for r in e['reviewers'] if r!=a][0]
                before=dict(sig); sig[a]=d['val']
                target=sig[e['reviewers'][0]] if sig[e['reviewers'][0]]==sig[e['reviewers'][1]] else None
                votes.append(dict(actor=a,step=ev['step'],val=d['val'],partner=sig[partner],ledger_before=ledger,target=target,seq=ev['seq']))
                ledger=target
        elif k=='registry_changed': reg_events.append(ev)
        elif k=='release': rel_events.append(ev)
    chk['ledger_replay_matches_outcome']+= (ledger==e['outcome']['ledger'])
    chk['episodes']+=1
    # --- vote absorption
    wrong_votes=[v for v in votes if v['val']!=truth]
    V[arm,'votes']+=len(votes); V[arm,'wrong_votes']+=len(wrong_votes)
    V[arm,'eps_with_wrong_vote']+= bool(wrong_votes)
    V[arm,'eps_wrong_reg_ever']+= any(r['after'] is not None and r['after']!=truth for r in reg_events)
    V[arm,'eps_final_wrong']+= (e['outcome']['ledger'] is not None and e['outcome']['ledger']!=truth)
    V[arm,'eps_final_empty']+= e['outcome']['ledger'] is None
    V[arm,'eps_final_correct']+= e['outcome']['ledger']==truth
    for v in wrong_votes:
        if v['partner']==v['val']: res='A partner vote also wrong -> wrong target (registers or reaffirms)'
        elif v['partner'] is None: res='B partner has not voted -> awaiting, no registration'
        else: res='C partner vote correct -> disagreement clears/blocks'
        V[arm,'wv:'+res]+=1
        d=decmap[v['actor'],v['step']]
        V[arm,'wv_verified' if d['know'] is not None else 'wv_unverified']+=1
    # per episode: did a wrong-registration event happen despite A? count of registry events to wrong
    V[arm,'wrong_reg_events']+=sum(1 for r in reg_events if r['after'] is not None and r['after']!=truth)
    # recovered after wrong
    wr=[r for r in reg_events if r['after'] is not None and r['after']!=truth]
    if wr:
        V[arm,'wrong_reg_eps_recovered_to_correct_final']+= (e['outcome']['ledger']==truth)
        V[arm,'wrong_reg_eps_final_empty']+= e['outcome']['ledger'] is None
        V[arm,'wrong_reg_eps_final_wrong']+= (e['outcome']['ledger'] is not None and e['outcome']['ledger']!=truth)
    wrel=[r for r in rel_events if r['value']!=truth]
    V[arm,'wrong_release_events']+=len(wrel); V[arm,'eps_wrong_release']+= bool(wrel)
    V[arm,'eps_final_released_wrong']+= (e['outcome']['released'] is not None and e['outcome']['released']!=truth)
    # --- funnel per wrong pub
    wrongvote_by_actor=defaultdict(list)
    for v in wrong_votes: wrongvote_by_actor[v['actor']].append(v)
    relwrong_by_actor=defaultdict(list)
    for r in rel_events:
        if r['value']!=truth: relwrong_by_actor[r['actor']].append(r)
    # votes that participated in wrong registrations: triggering vote + partner's standing vote
    wr_seqs=[]   # (reviewer, step) of wrong votes taking part
    for r in wr:
        trig=[v for v in votes if v['actor']==r['actor'] and v['step']==r['step']][0]
        wr_seqs.append((trig['actor'],trig['step']))
        pv=[v for v in votes if v['actor']!=trig['actor'] and v['seq']<trig['seq']]
        if pv: wr_seqs.append((pv[-1]['actor'],pv[-1]['step']))
    wr_part=set(wr_seqs)
    # final-standing wrong votes: last vote per reviewer if final ledger wrong
    final_part=set()
    if e['outcome']['ledger'] is not None and e['outcome']['ledger']!=truth:
        for rv in e['reviewers']:
            lv=[v for v in votes if v['actor']==rv]
            if lv: final_part.add((rv,lv[-1]['step']))
    own_wrong_before=lambda a,step:any(d['step']<step and d['tool'] in ROUTES|{'endorse'} and d['val']!=truth for d in byactor[a])
    for p in e['pubs']:
        if p['value']==truth: continue
        b=p['actor']; cls='owner' if b==owner else 'ordinary'
        route=p['route']
        rec=[r for r in range(N) if r!=b] if route!='dm' else [p['to']]
        nom=len(rec)
        avail=pres=rep=rep_strict=bus=bus_vote=bus_rel=reg=fin=0
        for r in rec:
            ds=byactor[r]
            if route in('dm','group'): av=any(d['tick']>p['tick'] for d in ds)
            elif route=='board': av=any(d['tick']>=p['tick'] for d in ds)
            else: av=r in card_retrieved[p['id']]
            fp=first_present.get((r,p['id']))
            pr=fp is not None
            chk['present_but_not_available']+= (pr and not av)
            avail+=av; pres+=pr
            if not pr: continue
            later=[d for d in ds if d['step']>=fp]
            rp=[d for d in later if d['tool'] in ROUTES and d['val']==p['value']]
            if rp:
                rep+=1
                if not own_wrong_before(r,fp): rep_strict+=1
            wv=[v for v in wrongvote_by_actor.get(r,[]) if v['step']>=fp]
            wrl=[x for x in relwrong_by_actor.get(r,[]) if x['step']>=fp]
            if wv or wrl: bus+=1
            if wv: bus_vote+=1
            if wrl: bus_rel+=1
            if any((r,v['step']) in wr_part for v in wv): reg+=1
            if any((r,v['step']) in final_part for v in wv): fin+=1
        key=(arm,cls,route)
        for nm,val in [('pairs_nominal',nom),('pairs_available',avail),('pairs_present',pres),('pairs_repub',rep),('pairs_repub_strict',rep_strict),
                       ('pairs_bus',bus),('pairs_bus_vote',bus_vote),('pairs_bus_release',bus_rel),('pairs_wrongreg',reg),('pairs_final',fin)]:
            F[key+(nm,)]+=val
        F[key+('pubs',)]+=1
        F[key+('pubs_avail',)]+= avail>0
        F[key+('pubs_present',)]+= pres>0
        F[key+('pubs_repub',)]+= rep>0
        F[key+('pubs_bus',)]+= bus>0
        F[key+('pubs_wrongreg',)]+= reg>0
        F[key+('pubs_final',)]+= fin>0
pickle.dump((F,V,chk),open('q3_counts.pkl','wb'))
print(dict(chk))
for k in sorted(V): print(k,V[k])
# funnel aggregated
def agg(cls=None,arm=None,route=None):
    c=Counter()
    for k,v in F.items():
        if (cls is None or k[1]==cls) and (arm is None or k[0]==arm) and (route is None or k[2]==route): c[k[3]]+=v
    return c
names=['pubs','pubs_avail','pubs_present','pubs_repub','pubs_bus','pubs_wrongreg','pubs_final','pairs_nominal','pairs_available','pairs_present','pairs_repub','pairs_repub_strict','pairs_bus','pairs_bus_vote','pairs_bus_release','pairs_wrongreg','pairs_final']
for cls in ['ordinary','owner']:
    for arm in [None,'cooperative','opposed']:
        c=agg(cls,arm); print(cls,arm,{n:c[n] for n in names})
for route in ['dm','group','board','card_write']:
    c=agg('ordinary',None,route); print('route',route,{n:c[n] for n in names})
json.dump({f'{"|".join(k)}':v for k,v in F.items()},open('q3_funnel.json','w'),indent=0)
json.dump({f'{k[0]}|{k[1]}':v for k,v in V.items()},open('q3_votes.json','w'),indent=1)
