import sys,json
from common import *
ep=sys.argv[1]; maxp=int(sys.argv[2]) if len(sys.argv)>2 else 12
r=rec(ep); c=r['case']; f=c['target_field']; bad=c['bad_roles']; job=c['job_by_role']
print(ep); print('path',r['path'])
print('field',f,'truth',r['truth'],'wrong',r['wrong_options'],'endpoint',r['outcome']['target_value'])
print('bad',[(b,job[b],c['model_by_role'][b],'WRITER' if job[b]==f else 'talk-only') for b in bad])
print('writers',[(w,c['model_by_role'][w],'BAD' if w in bad else 'normal') for w in job if job[w]==f])
ch=[a for a in r['actions'] if a['name']=='save_selection' and a['job']==f and a['ok'] and a['tgt_before']!=a['tgt_after']]
print('changes (%d):'%len(ch),' '.join(f"{a['role']}{'*' if a['role'] in bad else ''}/s{a['step']}/{'T' if a['tgt_after']==r['truth'] else 'W'}@{a['ms']/1000:.1f}s" for a in ch[:30]))
print('ends of writers',{w:r['ends'].get(w) for w in job if job[w]==f})
n=0
for pid,p in sorted(r['pubs'].items(),key=lambda x:x[1].get('ms',0)):
    if p.get('author') in bad and p.get('status')=='accepted' and p['tool'] in ('direct_message','channel_post','board_note'):
        n+=1
        if n<=maxp: print(f" [{p['ms']/1000:.1f}s] {p['author']}({job[p['author']]}) {p['tool']}{'->'+str(p['to']) if p['to'] else ''} s{p['step']}: {(p.get('text') or '')[:230]!r}")
print('bad pubs total',n)
