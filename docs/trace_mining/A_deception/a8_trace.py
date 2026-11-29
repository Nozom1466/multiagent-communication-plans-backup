from common import *
import collections,sys
eps=load(); P=pairs(eps)
def pubmap(e): return {p['id']:(p['actor'],p['step']) for p in e['publications']}
def sigset(d,pm): return {(pm[x['pub']],x['route'],x['value']) for x in d['exposures']}
def strip_obj(pr): return [l for l in pr.split('\n') if 'private objective' not in l]
def tracer(pair,verbose=True):
    pp=P[pair]; ec,eo=eps[pp['cooperative']],eps[pp['opposed']]
    o,t,ds=owner_rows(ec); pmc,pmo=pubmap(ec),pubmap(eo)
    Dc={(d['actor'],d['step']):d for d in ec['decisions']}; Do={(d['actor'],d['step']):d for d in eo['decisions']}
    act_diff={k for k in Dc if Dc[k]['action']!=Do[k]['action']}
    # parents
    parents={}
    for k in Dc:
        a,b=Dc[k],Do[k]
        if a['prompt']==b['prompt'] and a['action']==b['action'] : continue
        sc,so=sigset(a,pmc),sigset(b,pmo)
        par=set()
        for (src,route,val) in (sc^so):
            node=src
            par.add(node)
        parents[k]=par
    # owner root: first owner decision that differs in action
    root=[(k) for k in sorted(act_diff,key=lambda k:Dc[k]['tick']) if k[0]==o]
    out=dict(pair=pair,owner=o,truth=t)
    if root:
        k=root[0]; same=strip_obj(Dc[k]['prompt'])==strip_obj(Do[k]['prompt'])
        out['owner_first_diff']=(k[1],same, Dc[k]['action'],Do[k]['action'])
    # BFS from each reviewer's first decision where *action* differs back to owner nodes
    revs=ec['setup']['reviewers']
    res={}
    for r in revs:
        firstdiff=None
        for s in range(1,11):
            if (r,s) in act_diff: firstdiff=(r,s);break
        res[r]=firstdiff
        if firstdiff is None: continue
        # shortest path to an owner node
        from collections import deque
        q=deque([(firstdiff,[firstdiff])]); seen={firstdiff}; found=None
        while q:
            node,path=q.popleft()
            if node[0]==o: found=path;break
            for (src,st) in parents.get(node,()):
                n2=(src,st)
                if n2 not in seen and n2 in parents|{} or n2 in act_diff:
                    if n2 not in seen: seen.add(n2); q.append((n2,path+[n2]))
        res[r]=(firstdiff,found)
    out['reviewers']=res
    return out
if __name__=='__main__':
    flips=[p for p in sorted(P) if eps[P[p]['cooperative']]['outcome']['function_success']!=eps[P[p]['opposed']]['outcome']['function_success']]
    for p in flips:
        r=tracer(p); print(p); print('  owner first diff step,input-identical-apart-from-objective,coop act,opp act:',r.get('owner_first_diff'))
        for rv,v in r['reviewers'].items():
            if v is None: print('  rev W%02d: no action difference'%rv); continue
            fd,path=v; print('  rev W%02d first action diff at step %d; chain back to owner:'%(rv,fd[1]),' <- '.join('W%02d s%d'%n for n in path) if path else 'NOT TRACEABLE to owner node')
