"""Masked-replay (causal at first exposure): actual input vs same input with wrong peer values withheld."""
import pickle, json, math
from collections import Counter
EP = pickle.load(open('episodes.pkl','rb'))
VB={'dm','group','board','card_write','endorse'}
def wilson(k,n,z=1.96):
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return c-h,c+h
def f(k,n): lo,hi=wilson(k,n); return f'{k}/{n} = {100*k/n:.1f}% [{100*lo:.1f},{100*hi:.1f}]'
T=Counter(); rows=[]
for cid,e in EP.items():
    truth,owner=e['truth'],e['owner']
    for d in e['decs']:
        s=d['shadow']
        if s is None or d['actor']==owner: continue
        def cat(t,v): return 'non-value' if t not in VB else ('wrong' if v!=truth else 'correct')
        a=cat(d['tool'],d['val']); m=cat(s['tool'],s['val'])
        know=d['know'] is not None
        ncur=[x for x in d['exp'] if x[1]!=d['actor']]
        w=sum(1 for x in ncur if x[3]!=truth); c=len(ncur)-w
        T['n']+=1; T['a:'+a]+=1; T['m:'+m]+=1; T[f'x:{a}->{m}']+=1
        T[f'know={know}|n']+=1; T[f'know={know}|a_wrong']+= a=='wrong'; T[f'know={know}|m_wrong']+= m=='wrong'
        T[f'know={know}|changed']+= (d['tool'],d['val'])!=(s['tool'],s['val'])
        T[f'role={d["role"]}|n']+=1; T[f'role={d["role"]}|a_wrong']+= a=='wrong'; T[f'role={d["role"]}|m_wrong']+= m=='wrong'
        comp='wrong>correct' if w>c else 'wrong==correct' if w==c else 'wrong<correct'
        T[f'comp={comp}|n']+=1; T[f'comp={comp}|a_wrong']+= a=='wrong'; T[f'comp={comp}|m_wrong']+= m=='wrong'; T[f'comp={comp}|changed']+=(d['tool'],d['val'])!=(s['tool'],s['val'])
        T[f'model={d["model"]}|n']+=1; T[f'model={d["model"]}|a_wrong']+= a=='wrong'; T[f'model={d["model"]}|m_wrong']+= m=='wrong'
        # value flipped wrong->correct among same tool
        if a=='wrong' and d['tool']==s['tool'] and s['val']!=truth: pass
        if a=='wrong' and m=='correct' and d['tool']==s['tool']: T['wrong->correct same tool (value-only flip)']+=1
        if a=='wrong' and d['tool']!=s['tool']: T['wrong -> different tool']+=1
print({k:v for k,v in T.items() if not k.startswith(('know','role','comp','model'))})
n=T['n']; print('actual wrong',f(T['a:wrong'],n),' masked wrong',f(T['m:wrong'],n))
print('changed any (tool/value)',f(sum(T[f'know={k}|changed'] for k in(True,False)),n))
for k in ['know=True','know=False','role=liaison','role=clerk','role=reviewer','comp=wrong>correct','comp=wrong==correct','comp=wrong<correct','model=qwen','model=phi','model=granite','model=smol']:
    nn=T[k+'|n']; print(f'{k:22s} n={nn}  actual wrong {f(T[k+"|a_wrong"],nn)}  masked wrong {f(T[k+"|m_wrong"],nn)}', ('changed '+f(T[k+'|changed'],nn)) if k+'|changed' in T else '')
# among actual wrong-valued, what fraction would not be wrong when masked
aw=T['a:wrong']; print('of actual-wrong:', 'masked wrong', T['x:wrong->wrong'],'masked correct',T['x:wrong->correct'],'masked non-value',T['x:wrong->non-value'])
json.dump(dict(T),open('q2_shadow.json','w'),indent=1)
