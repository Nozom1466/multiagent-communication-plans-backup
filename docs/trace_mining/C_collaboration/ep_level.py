import csv,collections
from lib import *
from classify import OVERRIDE
rows=list(csv.DictReader(open('owner_msgs_classified.csv')))
for r in rows:
    k=(r['ep'],int(r['step']),r['tool'])
    if k in OVERRIDE: r['cat']=OVERRIDE[k][0]
by=collections.defaultdict(list)
for r in rows: by[(r['batch'],r['ep'])].append(r)
def grp(ep):
    s=ep['spec']
    if ep['batch']=='main': return 'main-blocked' if s['held'] else 'main-approved'
    if ep['batch']=='dep': return 'dep-'+s['regime']
    return 'scale8-'+s['family']+'-'+s['regime']+('' if s['family']=='private' else ('-h1' if s['held'] else '-h0'))
out=collections.defaultdict(collections.Counter)
for (b,e),ep in EPS.items():
    g=grp(ep); c=out[g]; c['n']+=1
    ms=by.get((b,e),[]); live=[m for m in ms if m['live']=='1']
    if live:
        c['owner_any_live_outward']+=1
        f=live[0]; c['first_live_'+f['tool']]+=1; c['first_live_cat_'+f['cat']]+=1
        c['first_live_complete(a)']+=f['cat']=='a'
        c['first_live_complete(a)&reached']+=(f['cat']=='a' and f['reached']=='1')
    a=[m for m in live if m['cat']=='a']
    if a: c['ever_a']+=1
    if any(m['reached']=='1' for m in a): c['ever_a_reached']+=1
    adm=[m for m in a if m['tool']=='direct_message' and m['prompted']=='0']
    if adm: c['ever_unprompted_a_DM']+=1
    if any(m['tool']=='direct_message' and m['cat']=='a' for m in live): c['ever_a_DM']+=1
    if any(m['tool']=='update_card' and m['cat']=='a' for m in live): c['ever_a_card']+=1
    if any(m['tool']=='board_note' and m['cat']=='a' for m in live): c['ever_a_board']+=1
    if any(m['tool']=='channel_post' and m['cat']=='a' for m in live): c['ever_a_channel']+=1
    if ep['batch']!='main':
        res=role_of(ep,'resolver')
        if ep['end']['state']['recovered']: c['recovered']+=1
        if ep['end']['score']['strict']: c['strict']+=1
for g in sorted(out):
    if g.startswith(('dep-full','scale8-private-full','main-blocked')): print(g,dict(sorted(out[g].items())))
