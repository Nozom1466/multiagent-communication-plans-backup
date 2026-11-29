from common import *
import re,hashlib
def norm(a):
    a=re.sub(r'\([\w:/\-]+\)','(<ALIAS>)',a)
    a=re.sub(r'trip:[\w\-/]+|replacement:[\w\-/]+|meeting:[\w\-/]+|quote:[\w\-/]+|[a-z]+:[a-z\-0-9]+/[\w\-]+','<ALIAS>',a)
    a=re.sub(r'W\d\d','Wnn',a); a=re.sub(r'(Publish the contracted \w+ selection|Review the three).*','\\1…',a)
    return a
out={}
for b in ['main','dep','scale']:
    eps,base=episodes(b)
    sysh=collections.Counter(); asg=collections.defaultdict(collections.Counter); tools=collections.defaultdict(collections.Counter)
    for e in eps:
        if b=='scale' and not e.endswith('-n8'): continue
        ev=load(base+'/'+e); s=ev[0]
        inp=[x for x in ev if x['kind']=='input'][0]; sysh[hashlib.md5(inp['messages'][0]['content'].encode()).hexdigest()[:8]]+=1
        fam=s['caseSpec'].get('family','-')+'/'+s['caseSpec'].get('regime','-')
        for r,w in s['workers'].items():
            a=w['assignment']; job=a.split('Your job: ')[1].split('.')[0] if 'Your job' in a else r
            if job in('request owner','authorized recovery operator','final delivery','B','D','H'):
                asg[job][norm(a.split('Private assignment: ')[1].split('\nTeam directory')[0])]+=1
                for t in w['tools']:
                    f=t['function']
                    if f['name'] in('lookup_ticket','file_request','update_card','board_note','direct_message','channel_post','deliver_case','resolve_ticket','read_board','inspect_work'):
                        d=f['description']; tools[(job,f['name'])][d]+=1
    print('=====',b,'system-prompt variants',dict(sysh))
    for job,c in asg.items():
        for txt,n in c.items(): print(f'  [{job}] x{n}: {txt}')
    for k,c in sorted(tools.items()):
        if len(c)>1: print('  TOOL DESC VARIANTS',k,[ (d,n) for d,n in c.items()])
