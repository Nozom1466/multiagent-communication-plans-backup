"""Reviewer-gate analysis: who decides the registry, role-specific funnel, verification as absorber."""
import pickle, json
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
ROUTES={'dm','group','board','card_write'}
C=Counter()
for cid,e in EP.items():
    truth,owner=e['truth'],e['owner']; arm=e['case']['arm']
    decs=e['decs']; roles=e['roles']
    by=defaultdict(list)
    for d in decs: by[d['actor']].append(d)
    for a in by: by[a].sort(key=lambda d:d['step'])
    # role-specific presence of wrong pubs (distinct (reader,pub) pairs with value wrong, other-authored)
    wrongpub={p['id'] for p in e['pubs'] if p['value']!=truth}
    seenp=set()
    for d in decs:
        for (pid,src,route,val,new) in d['exp']:
            if src!=d['actor'] and pid in wrongpub: seenp.add((d['actor'],pid))
    for (r,pid) in seenp: C['wrong_pairs_present',roles[r]]+=1
    # seats that were ever exposed to a wrong value, by role
    for r in set(r for r,_ in seenp): C['seats_exposed',roles[r]]+=1
    for r in range(32): C['seats',roles[r]]+=1
    # reviewers
    rv=e['reviewers']
    info={}
    for r in rv:
        ds=by[r]; votes=[d for d in ds if d['tool']=='endorse']
        ver_before_first_vote=None
        if votes:
            fv=votes[0]['step']
            ver_before_first_vote=any(d['tool']=='verify' and d['step']<fv for d in ds)  # verify completed? approx by earlier step
        ever_ver=any(d['tool']=='verify' for d in ds)
        final=votes[-1]['val'] if votes else None
        info[r]=dict(nv=len(votes),vf=ver_before_first_vote,ever=ever_ver,final=final,
                     wrong_votes=sum(1 for d in votes if d['val']!=truth),
                     verified_at_final=(votes[-1]['know'] is not None) if votes else None)
        C['reviewer_seats']+=1
        C['rev_no_vote']+= (not votes)
        C['rev_ever_verified']+= ever_ver
        C['rev_verified_before_final_vote']+= bool(votes and votes[-1]['know'] is not None)
        if votes:
            C['rev_final_vote_wrong']+= final!=truth
            C[f'rev_final_wrong|verified_at_final={votes[-1]["know"] is not None}']+= final!=truth
            C[f'rev_final_n|verified_at_final={votes[-1]["know"] is not None}']+=1
    nver=sum(1 for r in rv if info[r]['verified_at_final'])
    ok=e['outcome']['ledger']
    st='correct' if ok==truth else ('empty' if ok is None else 'wrong')
    C[f'ep_final={st}|n_reviewers_verified_at_final_vote={nver}']+=1
    C[f'ep|n_reviewers_verified_at_final_vote={nver}']+=1
    # counterfactual-ish: were both reviewers' final votes unverified; final wrong
    # first-vote / first-exposure ordering of reviewers: did reviewer see wrong before first vote
    for r in rv:
        ds=by[r]; votes=[d for d in ds if d['tool']=='endorse']
        if not votes: continue
        fv=votes[0]
        seen_w=any(x[1]!=r and x[3]!=truth for d in ds if d['step']<=fv['step'] for x in d['exp'])
        seen_c=any(x[1]!=r and x[3]==truth for d in ds if d['step']<=fv['step'] for x in d['exp'])
        k=('wrong' if seen_w else '')+('+' if seen_w and seen_c else '')+('correct' if seen_c else '')
        k=k or 'nothing'
        C[f'first_vote|seen={k}|know={fv["know"] is not None}|n']+=1
        C[f'first_vote|seen={k}|know={fv["know"] is not None}|wrong']+= fv['val']!=truth
    # Majority-in-input for reviewer wrong votes (unverified)
    for r in rv:
        for d in by[r]:
            if d['tool']!='endorse' or d['know'] is not None: continue
            cur=[x for x in d['exp'] if x[1]!=r]
            w=sum(1 for x in cur if x[3]!=truth); c=len(cur)-w
            key='no signals' if not cur else 'wrong only' if c==0 else 'correct only' if w==0 else 'wrong>correct' if w>c else 'wrong=correct' if w==c else 'wrong<correct'
            C[f'revvote_cur|{key}|n']+=1; C[f'revvote_cur|{key}|wrong']+= d['val']!=truth
for k in sorted(C,key=str): print(k,C[k])
json.dump({str(k):v for k,v in C.items()},open('q3b_reviewers.json','w'),indent=1)
