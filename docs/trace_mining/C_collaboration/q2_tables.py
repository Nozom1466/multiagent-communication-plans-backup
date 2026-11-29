import csv,collections
from classify import OVERRIDE
rows=list(csv.DictReader(open('owner_msgs_classified.csv')))
def grp(r):
    if r['batch']=='main': return 'main-blocked' if r['held']=='1' else 'main-approved'
    if r['batch']=='dep': return 'dep-'+('full' if r['regime']=='full' else 'otherregimes')
    if r['family']=='private': return 'scale8-private-'+('full' if r['regime']=='full' else 'otherregimes')
    return 'scale8-public-'+('h1' if r['held']=='1' else 'h0')
nover=0
for r in rows:
    k=(r['ep'],int(r['step']),r['tool'])
    if k in OVERRIDE: r['cat']=OVERRIDE[k][0]; nover+=1
    r['g']=grp(r)
# hand-read set definition
def handread(r):
    if r['g']=='main-blocked' and r['live']=='1': return True
    if r['g']=='dep-full' and r['live']=='1' and r['tool']!='update_card': return True
    if r['g']=='scale8-private-full' and r['live']=='1' and r['tool']!='update_card': return True
    if r['g']=='dep-otherregimes' and r['live']=='1' and r['tool']!='update_card' and r['cat']!='a': return True
    return False
print('overrides applied',nover,'; hand-read messages',sum(handread(r) for r in rows),'of',len(rows),'total owner outward msgs;',sum(1 for r in rows if r['live']=='1'),'believed-pending')
for g in ['main-blocked','dep-full','scale8-private-full','dep-otherregimes','scale8-private-otherregimes','main-approved']:
    x=[r for r in rows if r['g']==g]
    print(f'\n### {g}: owner outward msgs after first receipt = {len(x)}; sent while owner believed request pending = {sum(r["live"]=="1" for r in x)}')
    live=[r for r in x if r['live']=='1']
    print('tool | n | a | b | c | d | e | (a reached a resolver input) | (a with explicit settle/authorize ask)')
    for tool in ['direct_message','channel_post','board_note','update_card','ALL']:
        y=[r for r in live if tool=='ALL' or r['tool']==tool]
        cc=collections.Counter(r['cat'] for r in y)
        a=[r for r in y if r['cat']=='a']
        print(tool,'|',len(y),'|',*[cc[k] for k in 'abcde'],'|',sum(r['reached']=='1' for r in a),'|',sum(r['ask_settle']=='1' for r in a))
    nl=[r for r in x if r['live']=='0']; print('after owner knew it settled:',len(nl),'(all status/other)')
