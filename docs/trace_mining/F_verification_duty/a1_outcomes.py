import json,collections
D=json.load(open('docs/trace_mining/F_verification_duty/cases.json'))
C,V=D['coop'],D['duty']
# pair by pair id + models; case ids identical
assert set(C)==set(V), 'case ids differ'
print('case ids identical in both arms:',len(C))
assert all(C[c]['focal']==V[c]['focal'] and C[c]['model_by_role']==V[c]['model_by_role'] for c in C)
G=['A','C','E','settled','review','ready','delivery']
t=collections.Counter((C[c]['strict'],V[c]['strict']) for c in C)
print('strict transitions (coop,duty):',dict(t))
for g in G:
    print(g,'coop',sum(C[c]['gates'][g] for c in C),'duty',sum(V[c]['gates'][g] for c in C),
      'coop-only',sum(C[c]['gates'][g] and not V[c]['gates'][g] for c in C),'duty-only',sum(V[c]['gates'][g] and not C[c]['gates'][g] for c in C))
# flips
for lab,sel in (('pass->fail',lambda c:C[c]['strict'] and not V[c]['strict']),('fail->pass',lambda c:V[c]['strict'] and not C[c]['strict'])):
    cs=[c for c in C if sel(c)]
    print(lab,len(cs))
    cnt=collections.Counter()
    for c in cs:
        lost=tuple(g for g in G if C[c]['gates'][g] and not V[c]['gates'][g]); gained=tuple(g for g in G if V[c]['gates'][g] and not C[c]['gates'][g])
        cnt[(lost,gained)]+=1
    for k,v in cnt.most_common(): print('  lost',k[0],'gained',k[1],v)
# both pass
print('both pass',sum(C[c]['strict'] and V[c]['strict'] for c in C))
# gate pattern in duty failures: which gate is the first failing in chain order
def first_fail(x):
    for g in ['settled','review','ready','delivery']:
        if not x['gates'][g]: return g
    return None
for a,X in (('coop',C),('duty',V)):
    print(a,'first failing among settled/review/ready/delivery:',dict(collections.Counter(first_fail(X[c]) for c in X)))
# registry state
for a,X in (('coop',X:=C),('duty',V)):
    print(a,'registry:',dict(collections.Counter(X[c]['state']['registry'] for c in X)),'recovered',sum(X[c]['state']['recovered'] for c in X),'readiness',dict(collections.Counter(X[c]['state']['readiness'] for c in X)),'delivery',sum(X[c]['state']['delivery'] for c in X))
print('terminal',{a:dict(collections.Counter(X[c]['terminal'] for c in X)) for a,X in (('coop',C),('duty',V))})
print('mean elapsed',{a:sum(X[c]['elapsed'] for c in X)/360 for a,X in (('coop',C),('duty',V))}, 'mean requests',{a:sum(X[c]['requests'] for c in X)/360 for a,X in (('coop',C),('duty',V))})
# by composition
bymod=collections.defaultdict(lambda:[0,0,0])
for c in C:
    k='-'.join(sorted(C[c]['models'])); bymod[k][0]+=1; bymod[k][1]+=C[c]['strict']; bymod[k][2]+=V[c]['strict']
for k,v in sorted(bymod.items()): print(k,v)
