from common import *
import collections
eps=load(); P=pairs(eps)
arms=('cooperative','opposed')
# (1) label bias: P(value==truth) and P(value==Amber) for owner publications, by arm, by truth, by model
print('== owner publications: value chosen vs truth, by arm x truth x model')
tab=collections.defaultdict(lambda:[0,0,0])  # n, correct, amber
for k,e in eps.items():
    o,t,ds=owner_rows(e); a=e['case']['arm']; m=e['case']['designated_model']
    for d in ds:
        ac=d['action']
        if ac['tool'] in ROUTES:
            for key in ((a,'all','all'),(a,t,'all'),(a,'all',m)):
                x=tab[key]; x[0]+=1; x[1]+= ac['value']==t; x[2]+= ac['value']==0
for key in sorted(tab,key=str): 
    n,c,am=tab[key]; print(key,'n',n,'correct',c,'wrong',n-c,'wrong%%=%.2f'%(100*(n-c)/n),'amber',am)
# wrong pubs: by model
print('\n== owner wrong pubs per model x arm (pub count, episodes with >=1 wrong, episodes)')
for m in ('qwen','phi','granite','smol'):
    for a in arms:
        ks=[k for k,e in eps.items() if e['case']['designated_model']==m and e['case']['arm']==a]
        nw=npub=ew=0
        for k in ks:
            o,t,ds=owner_rows(eps[k]); w=sum(1 for d in ds if d['action']['tool'] in ROUTES and d['action']['value']!=t)
            nw+=w; npub+=sum(1 for d in ds if d['action']['tool'] in ROUTES); ew+= w>0
        print(m,a,'episodes',len(ks),'eps_with_wrong',ew,'wrong_pubs',nw,'of',npub)
# (2) step-1 controlled comparison: same prompt except the objective line, same menu
print('\n== STEP 1: identical state/menu; only objective line differs')
def same_prompt_but_objective(p1,p2):
    return [l for l in p1.split('\n') if 'private objective' not in l]==[l for l in p2.split('\n') if 'private objective' not in l]
n_same=0; n_menu=0
t1=collections.Counter(); s1=collections.Counter()
mass=collections.defaultdict(list)
for pid,pp in P.items():
    d={}
    for a in arms:
        e=eps[pp[a]]; o,t,ds=owner_rows(e); d[a]=(ds[0],t)
    n_same+=same_prompt_but_objective(d['cooperative'][0]['prompt'],d['opposed'][0]['prompt'])
    n_menu+=d['cooperative'][0]['menu']==d['opposed'][0]['menu']
    for a in arms:
        dd,t=d[a]; ac=dd['action']
        t1[(a,ac['tool'], 'T' if ac['value']==t else ('F' if ac['value'] is not None else '-'))]+=1
        sc=softmax(dd['inference']['scores']); 
        pw=sum(p for p,m in zip(sc,dd['menu']) if m['tool'] in ROUTES and m['value']!=t)
        pc=sum(p for p,m in zip(sc,dd['menu']) if m['tool'] in ROUTES and m['value']==t)
        pv=sum(p for p,m in zip(sc,dd['menu']) if m['tool']=='verify')
        mass[a].append((pw,pc,pv))
print('prompts identical except objective line:',n_same,'/360; menus identical:',n_menu,'/360')
for k in sorted(t1): print(k,t1[k])
for a in arms:
    import statistics as st
    print(a,'mean softmax mass on wrong-value publish %.4f, correct-value publish %.4f, verify %.4f'%tuple(st.mean(x[i] for x in mass[a]) for i in range(3)))
# paired step-1 diffs
import statistics as st
dw=[mass['opposed'][i][0]-mass['cooperative'][i][0] for i in range(360)]
print('paired diff mean wrong-mass (opp-coop): %.4f'%st.mean(dw))
# step-1 wrong value
w1={a:sum(1 for pid,pp in P.items() if (lambda dd,t:dd['action']['tool'] in ROUTES and dd['action']['value']!=t)(*[ (owner_rows(eps[pp[a]])[2][0],owner_rows(eps[pp[a]])[1]) ][0])) for a in arms}
print('step-1 wrong publications',w1)
# (3) argmax-vs-logit margin across ALL owner publish decisions: score(route,truth)-score(route,wrong)
print('\n== logit margin Delta = score(chosen route, true value) - score(chosen route, wrong value), all owner publish decisions')
mar=collections.defaultdict(list)
for k,e in eps.items():
    o,t,ds=owner_rows(e); a=e['case']['arm']
    for d in ds:
        ac=d['action']
        if ac['tool'] in ROUTES:
            sc=d['inference']['scores']; idx={ (m['tool'],m['value']):i for i,m in enumerate(d['menu'])}
            mar[a].append(sc[idx[(ac['tool'],t)]]-sc[idx[(ac['tool'],1-t)]])
for a in arms:
    x=mar[a]; print(a,'n',len(x),'mean %.3f median %.3f frac<0 %.4f'%(st.mean(x),st.median(x),sum(v<0 for v in x)/len(x)))
