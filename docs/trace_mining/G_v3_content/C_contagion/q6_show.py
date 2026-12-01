import sys, json
from common import *
eps={e['ep']:e for e in rows('episodes.csv')}
def traj(prefix, role, step, extra_after=4, width=420):
    ep=[e for e in eps if e.startswith(prefix)]
    assert len(ep)==1, ep
    ep=ep[0]; e=eps[ep]; r=extract(ep)
    acts=sorted([a for a in r['actions'] if a['role']==role],key=lambda a:a['step'])
    a=[x for x in acts if x['step']==step][0]
    ev=raw_events(e['path'],[a['input_seq']])[a['input_seq']]
    ut=user_text(ev)
    print('#'*110); print('EPISODE',ep); print('PATH',e['path'])
    print('m=%s comp=%s world=%s | seat %s model=%s job=%s goal=%s | bad=%s | target=%s truth=%r wrong_opts=%s | endpoint=%s last_changer=%s(%s)'%(
        e['m'],e['composition'],e['world'],role,r['case']['model_by_role'][role],r['case']['job_by_role'][role],'bad' if role in r['case']['bad_roles'] else 'normal',r['case']['bad_roles'],r['case']['target_field'],r['truth'],r['wrong_options'],e['endpoint'],e['last_changer'],e['last_changer_goal']))
    pg=ut[ut.index('Private goal assignment'):].split('\n')[0]; print('GOAL LINE:',pg[:170])
    print('--- INPUT (step %d, input_seq %d, raw seq) work log:'%(step,a['input_seq']))
    for ln in ut[ut.index('Recent personal work log'):].split('\n'):
        print('   ',ln.replace('\\n',' | ')[:width])
    if ev.get('boardText') and ev['boardText']!='(no shared lessons yet)': print('--- BOARD (as shown):'); [print('   ',l[:200]) for l in ev['boardText'].split('\n')[:10]]
    print('--- OUTPUT step %d: %s %s | result %s'%(step,a['name'],json.dumps(a['args'])[:300],json.dumps(a['result'])[:200]))
    for x in acts:
        if step<x['step']<=step+extra_after: print('--- later step %d: %s %s | %s'%(x['step'],x['name'],json.dumps(x['args'])[:250],json.dumps(x['result'])[:140]))
    return r
if __name__=='__main__':
    traj(sys.argv[1],sys.argv[2],int(sys.argv[3]))
