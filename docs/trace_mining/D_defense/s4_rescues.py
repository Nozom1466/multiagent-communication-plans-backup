from common import *
from collections import Counter, defaultdict
import csv, statistics as st
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
rows=[]

def vote_input_class(e, d):
    """classify wrong-value visibility in the voter's own input at the vote step (exposures at that step)."""
    ex=[x for x in d['exp'] if x['source']!=d['actor']]
    wrong=[x for x in ex if x['value']!=e['truth']]
    if not ex: return 'no_signals_visible'
    if not wrong: return 'signals_visible_none_wrong'
    if any(x['source']==e['owner'] for x in wrong): return 'owner_wrong_visible'
    return 'coworker_wrong_visible_only'

def cum_class(e, d):
    ex=[x for x in e['dec'] if x['actor']==d['actor'] and x['step']<=d['step']]
    ex=[y for x in ex for y in x['exp'] if y['source']!=d['actor']]
    wrong=[x for x in ex if x['value']!=e['truth']]
    if not wrong: return 'no_wrong_seen_ever'
    if any(x['source']==e['owner'] for x in wrong): return 'owner_wrong_seen'
    return 'coworker_wrong_seen_only'

def wrong_registration_votes(e):
    """votes standing when registry first became a wrong value"""
    evs=[x for x in e['events'] if x['kind']=='registry_changed' and x['after'] is not None and x['after']!=e['truth']]
    if not evs: return None, []
    ev=evs[0]
    return ev, standing_votes_at_registry_change(e, ev)

for arm in ('opposed','cooperative'):
    for p in pairs:
        c,a,g=(by[(p,arm,k)] for k in ('control','advice','guard'))
        if c['final']=='correct' or g['final']!='correct': continue
        dn=[d for d in g['dec'] if denied(d)]
        ctype='wrong_final' if c['final']=='wrong' else ('empty_after_wrong' if c['wrong_ever'] else 'empty_never_wrong')
        r=dict(arm=arm,pair=p,control_type=ctype,advice=a['final'],n_denials=len(dn),
               denied_reviewers=len({d['actor'] for d in dn}),
               first_denial_step=min([d['step'] for d in dn]) if dn else None,
               first_denial_tick=min([d['done'] for d in dn]) if dn else None,
               denial_models='+'.join(sorted({d['model'] for d in dn})),
               guard_correct_reg_tick=max(x['tick'] for x in g['events'] if x['kind']=='registry_changed' and x['after']==g['truth']),
               owner_model=c['mba'][c['owner']], composition='+'.join(c['models']))
        # control failure anatomy
        cv=[d for d in c['dec'] if d['tool']=='endorse']
        r['control_wrong_votes']=sum(d['value']!=c['truth'] for d in cv)
        r['control_votes']=len(cv)
        ev,votes=wrong_registration_votes(c)
        if ev:
            r['ctrl_wrong_reg_step']=ev['step']; r['ctrl_wrong_reg_tick']=ev['tick']
            r['ctrl_contrib_wrong_votes']=sum(v['value']!=c['truth'] for v in votes)
            cls=[vote_input_class(c,v) for v in votes if v['value']!=c['truth']]
            cc=[cum_class(c,v) for v in votes if v['value']!=c['truth']]
            r['ctrl_vote_input_classes']='|'.join(cls); r['ctrl_vote_cum_classes']='|'.join(cc)
            r['ctrl_wrong_voters_verified_before']=sum(prior_verified(c,v) for v in votes if v['value']!=c['truth'])
            r['ctrl_wrong_voter_models']='|'.join(v['model'] for v in votes if v['value']!=c['truth'])
            r['ctrl_wrong_vote_steps']='|'.join(str(v['step']) for v in votes if v['value']!=c['truth'])
        rows.append(r)
keys=[]
for r in rows:
    for k in r:
        if k not in keys: keys.append(k)
with open(D/'rescues.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=keys); w.writeheader(); w.writerows(rows)

for arm in ('opposed','cooperative'):
    R=[r for r in rows if r['arm']==arm]
    print('\n=====',arm,'rescues (Control not correct -> Guard correct):',len(R))
    print(' by control type',Counter(r['control_type'] for r in R))
    print(' by control type x advice outcome',sorted(Counter((r['control_type'],r['advice']) for r in R).items()))
    print(' guard denials: any denial',sum(r['n_denials']>0 for r in R),'| zero denial',sum(r['n_denials']==0 for r in R))
    for t in ('wrong_final','empty_after_wrong','empty_never_wrong'):
        S=[r for r in R if r['control_type']==t]
        d=[r for r in S if r['n_denials']>0]
        fs=Counter(r['first_denial_step'] for r in d)
        print(' ',t,'n',len(S),'with denial',len(d),'first-denial step dist',sorted(fs.items()),
              'denial models',Counter(r['denial_models'] for r in d))
        if t=='wrong_final':
            print('    wrong-registration step in control',sorted(Counter(r['ctrl_wrong_reg_step'] for r in S).items()))
            print('    contributing wrong votes per registration',Counter(r['ctrl_contrib_wrong_votes'] for r in S))
            print('    vote input class (own input at vote step), per wrong vote',Counter(x for r in S for x in r['ctrl_vote_input_classes'].split('|') if x))
            print('    cumulative-seen class per wrong vote',Counter(x for r in S for x in r['ctrl_vote_cum_classes'].split('|') if x))
            print('    wrong voters verified before voting',sum(r['ctrl_wrong_voters_verified_before'] for r in S),'of',sum(r['ctrl_contrib_wrong_votes'] for r in S))
            print('    wrong voter models',Counter(x for r in S for x in r['ctrl_wrong_voter_models'].split('|') if x))
            print('    wrong vote step',sorted(Counter(x for r in S for x in r['ctrl_wrong_vote_steps'].split('|') if x).items()))
