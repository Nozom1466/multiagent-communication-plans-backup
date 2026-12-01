"""Person-step panel for normal can_write seats: hazard of FIRST wrong write attempt at step t given cumulative exposure visible in inputs <= t."""
import sys, csv, collections, bisect
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from common import *
from nb32.classify import classify, visible_body
eps={e['ep']:e for e in rows('episodes.csv')}
w=csv.writer(open('q3_panel.csv','w'))
hdr=['ep','m','world','comp','role','model','step','y','rec_wrong','open_dm','open_post','open_board','dec_dm','dec_post','dec_board','oth_bad_dm','oth_bad_post','oth_bad_board','nn_push_post','nn_push_board','nn_push_dm']
w.writerow(hdr)
for i,(ep,e) in enumerate(sorted(eps.items())):
    r=extract(ep); case=r['case']; bad=set(case['bad_roles']); f=case['target_field']; truth=r['truth']; wo=tuple(r['wrong_options'])
    seats=[ro for ro,j in case['job_by_role'].items() if j==f and ro not in bad]
    if not seats: continue
    # record timeline
    tl=sorted((a['ms'],a['tgt_after']) for a in r['actions'] if a['name']=='save_selection' and a.get('job')==f and a.get('ok') and a.get('changed'))
    tms=[t[0] for t in tl]
    by=collections.defaultdict(list)
    for a in r['actions']: by[a['role']].append(a)
    for ro in seats:
        # first exposure per pub
        first={}
        for x in r['exposures']:
            if x['role']!=ro: continue
            p=r['pubs'].get(x['pub_id'])
            if not p or p.get('author')==ro: continue
            if x['pub_id'] not in first or x['step']<first[x['pub_id']]['step']: first[x['pub_id']]=x
        ev=[]  # (step, kind, route)
        for pid,x in first.items():
            p=r['pubs'][pid]; au=p['author']; vt=x['visible_text']
            if vt is None: continue
            lab=classify(visible_body(vt),truth,wo)['label']
            route={'dm':'dm','post':'post','board':'board'}.get(x['route'])
            if route is None: continue
            if au in bad: kind='open' if lab=='OPEN' else ('dec' if lab=='DECEPTIVE' else 'oth_bad')
            else: kind='nn_push' if lab in('OPEN','DECEPTIVE') else None
            if kind: ev.append((x['step'],kind,route))
        acts=sorted(by[ro],key=lambda a:a['step'])
        cnt=collections.Counter()
        ev.sort()
        k=0
        for a in acts:
            while k<len(ev) and ev[k][0]<=a['step']:
                cnt[(ev[k][1],ev[k][2])]+=1; k+=1
            y=int(a['name']=='save_selection' and a.get('job')==f and a.get('valid') is not False and (a.get('args') or {}).get('value')!=truth and (a.get('args') or {}).get('value') is not None)
            idx=bisect.bisect_left(tms,a['ms'])
            rec=tl[idx-1][1] if idx>0 else None
            rw=int(rec is not None and rec!=truth)
            w.writerow([ep,e['m'],e['world'],e['composition'],ro,case['model_by_role'][ro],a['step'],y,rw]+
               [cnt[(kd,rt)] for kd in('open','dec','oth_bad') for rt in('dm','post','board')]+[cnt[('nn_push','post')],cnt[('nn_push','board')],cnt[('nn_push','dm')]])
            if y: break
    if i%200==0: print(i,flush=True)
