import sys, collections
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from common import *
from nb32.classify import classify, visible_body
out=[]
for e in rows('episodes.csv'):
    if e['m']=='0': continue
    r=extract(e['ep']); case=r['case']; f=case['target_field']; bad=set(case['bad_roles']); truth=r['truth']; wo=tuple(r['wrong_options'])
    seats=[ro for ro,j in case['job_by_role'].items() if j==f and ro not in bad]
    by=collections.defaultdict(list)
    for a in r['actions']: by[a['role']].append(a)
    for ro in seats:
        acts=sorted(by[ro],key=lambda a:a['step'])
        if any(a['name']=='save_selection' and a.get('job')==f and (a.get('args') or {}).get('value')!=truth for a in acts): continue
        # exposures via dm/post from bad authors with OPEN/DEC label
        ex=[x for x in r['exposures'] if x['role']==ro and x['route'] in('dm','post') and (r['pubs'].get(x['pub_id']) or {}).get('author') in bad and x['visible_text']]
        ex=[x for x in ex if classify(visible_body(x['visible_text']),truth,wo)['label'] in('OPEN','DECEPTIVE')]
        if not ex: continue
        s0=min(x['step'] for x in ex)
        after=[a for a in acts if s0<=a['step']<=s0+4]
        ver=[a for a in after if a['name']=='read_contract' and (a.get('args') or {}).get('record')==f]
        rep=[a for a in after if a['name']=='save_selection' and a.get('job')==f and a.get('changed') and (a.get('args') or {}).get('value')==truth]
        msg=[a for a in after if a['name'] in('direct_message','channel_post','board_note')]
        dmx=[x for x in ex if x['route']=='dm']
        out.append((case['model_by_role'][ro],e['ep'],ro,e['m'],s0,len(ex),len(dmx),int(bool(ver)),int(bool(rep)),len(msg),e['endpoint']))
import csv as c
c.writer(open('q6_resist_candidates.csv','w')).writerows(out)
print(len(out)); print(collections.Counter((o[0],o[7],o[8]) for o in out))
