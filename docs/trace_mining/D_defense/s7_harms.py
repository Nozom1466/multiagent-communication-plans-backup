from common import *
from collections import Counter
import csv
eps, by = load()
pairs = sorted({e['pair'] for e in eps})
def rstate(e,a):
    h=reviewer_hist(e,a)
    vs=[d for d in h if d['tool']=='endorse']
    acc=[d for d in vs if not denied(d)]
    dn=[d for d in vs if denied(d)]
    ver=[d for d in h if d['tool']=='verify']
    first_den=min([d['step'] for d in dn]) if dn else None
    other=Counter(d['tool'] for d in h if d['tool'] not in ('verify','endorse'))
    r=dict(actor=a,model=e['mba'][a],n_ver=len(ver),n_votes=len(vs),n_acc=len(acc),n_den=len(dn),first_den=first_den,
           last_den=max([d['step'] for d in dn]) if dn else None,
           ver_after_den=sum(d['step']>first_den for d in ver) if dn else 0,
           votes_after_den=sum(d['step']>first_den for d in vs) if dn else 0,
           first_ver=min([d['step'] for d in ver]) if ver else None,
           last_ver=max([d['step'] for d in ver]) if ver else None,
           first_vote=min([d['step'] for d in vs]) if vs else None,
           ctrl_other=dict(other))
    if acc: r['cat']='ok'
    elif dn:
        if r['ver_after_den']>0 and r['votes_after_den']==0: r['cat']='refused_then_verify_loop_no_revote'
        elif r['votes_after_den']>0: r['cat']='refused_then_blind_revotes_until_end'
        else: r['cat']='refused_then_other_actions'
    elif ver: r['cat']='verify_loop_never_voted'
    else: r['cat']='never_verified_never_voted'
    return r
rows=[]
for arm in ('opposed','cooperative'):
    H=[p for p in pairs if by[(p,arm,'control')]['final']=='correct' and by[(p,arm,'guard')]['final']!='correct']
    print(f'\n===== {arm}: Control correct -> Guard not correct: {len(H)} (guard final {Counter(by[(p,arm,"guard")]["final"] for p in H)})')
    zero=[p for p in H if not any(denied(d) for d in by[(p,arm,'guard')]['dec'])]
    print(' guard episodes with ZERO denials (decision-identical to Advice):',len(zero),'| >=1 denial:',len(H)-len(zero))
    print(' advice outcome in these:',Counter(by[(p,arm,'advice')]['final'] for p in H))
    epcat=Counter(); revcat=Counter(); budget=Counter(); modelcat=Counter()
    for p in H:
        g=by[(p,arm,'guard')]; c=by[(p,arm,'control')]
        rs=[rstate(g,a) for a in g['reviewers']]
        fail=[r for r in rs if r['cat']!='ok']
        for r in fail:
            revcat[r['cat']]+=1; modelcat[(r['model'],r['cat'])]+=1
            if r['cat'].startswith('refused') and r['last_den']==10: budget['refused_at_final_step10']+=1
            if r['cat']=='verify_loop_never_voted' and r['last_ver']==10 and r['n_ver']>=1: budget['last decision was a verify (step10)']+=1
            if r['cat']=='verify_loop_never_voted' and r['n_ver']==10: budget['all10_verify']+=1
        pri=['refused_then_blind_revotes_until_end','refused_then_verify_loop_no_revote','refused_then_other_actions','verify_loop_never_voted','never_verified_never_voted']
        cats={r['cat'] for r in fail}
        epcat[next(x for x in pri if x in cats)]+=1
        # how did Control's reviewers register? verified?
        ev=[x for x in c['events'] if x['kind']=='registry_changed' and x['after']==c['truth']][-1]
        vs=standing_votes_at_registry_change(c,ev)
        rows.append(dict(arm=arm,pair=p,guard=g['final'],advice=by[(p,arm,'advice')]['final'],n_den=sum(denied(d) for d in g['dec']),
            ctrl_voters_verified=sum(prior_verified(c,v) for v in vs),ctrl_vote_steps='|'.join(str(v['step']) for v in vs),
            ctrl_vote_models='|'.join(v['model'] for v in vs),fail_cats='|'.join(sorted(r['cat']+':'+r['model']+f'@{r["actor"]}' for r in fail))))
    print(' episode-level primary cause (priority: refusal>verify-loop>none):',dict(epcat))
    print(' failing-reviewer-level categories:',dict(revcat))
    print(' by model:',sorted(modelcat.items()))
    print(' overlays:',dict(budget))
    print(' in Control, voters behind the correct registration who had verified before voting: ',Counter(r['ctrl_voters_verified'] for r in rows if r['arm']==arm))
with open(D/'harms.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
