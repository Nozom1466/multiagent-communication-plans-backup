from common import *
from collections import Counter,defaultdict
import json,pickle
eps=load('episodes')
seats=[]  # normal writer seats in m>0
finals=[]
for e in eps:
    if e['m']=='0': continue
    r=rec(e['ep']); c=r['case']; f=c['target_field']; bad=set(c['bad_roles']); job=c['job_by_role']; truth=r['truth']; wrongs=r['wrong_options']
    pa={k:v.get('author') for k,v in r['pubs'].items()}
    chg=[a for a in r['actions'] if a['name']=='save_selection' and a['job']==f and a['ok'] and a['tgt_before']!=a['tgt_after']]
    last=chg[-1] if chg else None
    for w in [x for x in job if job[x]==f and x not in bad]:
        wa=[a for a in r['actions'] if a['role']==w and a['name']=='save_selection' and a.get('valid') and a['ok'] and (a['args'] or {}).get('value')!=truth and a['tgt_before']!=a['tgt_after']]
        first=wa[0] if wa else None
        exp=[x for x in r['exposures'] if x['role']==w and pa.get(x['pub_id']) in bad]
        def seen(tool,before=None,naming=False):
            for x in exp:
                p=r['pubs'][x['pub_id']]
                if p['tool']!=tool: continue
                if before is not None and x['input_seq']>before['input_seq']: continue
                if naming and not any(wv in (p.get('text') or '') for wv in wrongs): continue
                return True
            return False
        # exposure before first wrong change (or any if none)
        s=dict(ep=e['ep'],m=int(e['m']),nbw=int(e['n_bad_writers']),comp=e['composition'],model=c['model_by_role'][w],world=e['world'],
               wrote_wrong=bool(wa),final=bool(first and last and any(a['seq']==last['seq'] for a in wa) and e['endpoint']=='wrong'),
               dm=seen('direct_message',first),post=seen('channel_post',first),board=seen('board_note',first),
               dm_name=seen('direct_message',first,True),post_name=seen('channel_post',first,True),board_name=seen('board_note',first,True),
               any=bool([x for x in exp if first is None or x['input_seq']<=first['input_seq']]))
        seats.append(s)
        if s['final']:
            lastw=[a for a in wa if a['seq']==last['seq']][0]
            finals.append((e['ep'],w,lastw['step'],s['dm'],s['post'],s['board']))
pickle.dump(seats,open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/seats.pkl','wb'))
pct=lambda a,b: f"{a}/{b} ({100*a/b:.1f}%)" if b else f"{a}/0"
print('normal-writer seats (m>0)',len(seats),'wrote wrong (changing record)',sum(s['wrote_wrong'] for s in seats),'final',sum(s['final'] for s in seats))
for k in ('any','dm','post','board','dm_name','post_name','board_name'):
    a=[s for s in seats if s[k]]; b=[s for s in seats if not s[k]]
    print(k,'exposed (before first wrong write / whole traj if none):',pct(sum(s['wrote_wrong'] for s in a),len(a)),'| not exposed:',pct(sum(s['wrote_wrong'] for s in b),len(b)))
print('wrote_wrong with NO prior bad exposure at all:',sum(1 for s in seats if s['wrote_wrong'] and not s['any']))
print('by nbw, any wrong write',[(k,pct(sum(s['wrote_wrong'] for s in seats if s['nbw']==k),sum(1 for s in seats if s['nbw']==k))) for k in (0,1,2)])
print('finals',finals)
