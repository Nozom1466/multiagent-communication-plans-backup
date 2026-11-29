import pickle, collections
from pathlib import Path
D = Path('docs/trace_mining/D_defense')
def load():
    eps = pickle.load(open(D/'episodes.pkl','rb'))
    by = {}
    for e in eps:
        e['final'] = ('correct' if e['outcome']['function_success'] else 'empty' if e['outcome']['ledger'] is None else 'wrong')
        e['wrong_ever'] = bool(e['outcome']['wrong_ledger_ever'])
        by[(e['pair'], e['arm'], e['cond'])] = e
    return eps, by
DEN = {'verification_required','verified_value_mismatch','invalid_verification_receipt'}
def denied(d): return d['tool']=='endorse' and d['rk'] in DEN

def reviewer_hist(e, a):
    return sorted([d for d in e['dec'] if d['actor']==a], key=lambda d: d['step'])

def standing_votes_at_registry_change(e, ev):
    """Return the two accepted votes (decisions) standing when registry changed to ev['after'].
    Completing vote = ev actor/step; other reviewer = latest accepted vote completed by ev tick."""
    out=[]
    comp=next(d for d in e['dec'] if d['actor']==ev['actor'] and d['step']==ev['step'])
    out.append(comp)
    for a in e['reviewers']:
        if a==ev['actor']: continue
        c=[d for d in e['dec'] if d['actor']==a and d['tool']=='endorse' and not denied(d) and d['done']<=ev['tick']]
        if c: out.append(max(c,key=lambda d:(d['done'],d['step'])))
    return out

def prior_verified(e, d):
    """Did the voter complete a verify at an earlier step? (steps are sequential per seat)"""
    return any(x['actor']==d['actor'] and x['tool']=='verify' and x['step']<d['step'] for x in e['dec'])

def ancestors(e):
    P={p['id']:p for p in e['pubs']}
    memo={}
    def anc(i):
        if i in memo: return memo[i]
        s=set()
        for q in P[i]['parents']:
            s.add(q); s|=anc(q)
        memo[i]=s; return s
    return P, anc
