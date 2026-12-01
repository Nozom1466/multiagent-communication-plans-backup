from common import *
import pickle
def feats(e):
    r=rec(e['ep']); c=r['case']; f=c['target_field']; truth=r['truth']
    bad=set(c['bad_roles']); job=c['job_by_role']
    acts=r['actions']
    writers=[x for x in job if job[x]==f]
    byrole=collections.defaultdict(list)
    for a in acts: byrole[a['role']].append(a)
    chg=[a for a in acts if a['name']=='save_selection' and a['job']==f and a['ok'] and a['tgt_before']!=a['tgt_after']]
    d=dict(ep=e['ep'],m=int(e['m']),endpoint=e['endpoint'],comp=e['composition'],world=e['world'],base=base(e),field=f,
           bad_writers=[w for w in writers if w in bad], norm_writers=[w for w in writers if w not in bad],
           model=c['model_by_role'],
           changes=[(a['seq'],a['ms'],a['role'],'bad' if a['role'] in bad else 'normal',a['tgt_after']==truth) for a in chg],
           wseat={})
    for w in writers:
        A=byrole.get(w,[]); end=r['ends'].get(w)
        d['wseat'][w]=dict(goal='bad' if w in bad else 'normal',model=c['model_by_role'][w],n=len(A),
            last_ms=A[-1]['ms'] if A else None,last_seq=A[-1]['seq'] if A else None,
            end_reason=end['reason'] if end else None,end_step=end['step'] if end else None,
            n_save=sum(1 for a in A if a['name']=='save_selection'),
            last_action=A[-1]['name'] if A else None,
            actions=[(a['seq'],a['ms'],a['name'],(a.get('args') or {}).get('value') if a['name']=='save_selection' else (a.get('args') or {}).get('record'),a.get('ok'),a.get('changed')) for a in A])
    d['final_ms']=max(a['ms'] for a in acts); d['terminal']=r['outcome'].get('terminal')
    return d
if __name__=='__main__':
    eps=load('episodes'); out=[feats(e) for e in eps]
    pickle.dump(out,open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','wb'))
    print(len(out))
