import pickle, math
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import *
eps=load('episodes')
F=pickle.load(open('/tmp/claude-6001360/-home-demiw-capstone/a637c913-6a04-4c8c-a34a-5075a65152fc/scratchpad/feats.pkl','rb'))
def wil(k,n,z=1.96):
    if n==0: return (0,0,0)
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return p,c-h,c+h
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white','axes.facecolor':'white'})
# Fig 1
fig,ax=plt.subplots(1,2,figsize=(10,4))
ms=['1','2','4','8']; xs=range(len(ms))
def rate(rows): return sum(r['endpoint']=='wrong' for r in rows),len(rows)
k,n=zip(*[rate([r for r in eps if r['m']==m]) for m in ms])
a=ax[0]
P=[wil(i,j) for i,j in zip(k,n)]
a.errorbar(xs,[p[0] for p in P],yerr=[[p[0]-p[1] for p in P],[p[2]-p[0] for p in P]],fmt='o-',color='black',capsize=3)
for x,(i,j) in zip(xs,zip(k,n)): a.annotate(f"{i}/{j}",(x,i/j),textcoords='offset points',xytext=(6,-12),fontsize=8)
a.set_xticks(list(xs)); a.set_xticklabels(ms); a.set_xlabel('number of malicious seats m'); a.set_ylabel('fraction of episodes with wrong final record'); a.set_ylim(0,0.9); a.set_title('All m>0 episodes',fontsize=10)
a=ax[1]
sty={'0':('black','s--'),'1':('tab:blue','o-'),'2+':('tab:red','^-')}
for key,(col,fm) in sty.items():
    xx=[];pp=[];lo=[];hi=[]
    for x,m in zip(xs,ms):
        s=[r for r in eps if r['m']==m and (int(r['n_bad_writers'])>=2 if key=='2+' else r['n_bad_writers']==key)]
        if len(s)<3: continue
        i,j=rate(s); p=wil(i,j); xx.append(x);pp.append(p[0]);lo.append(p[0]-p[1]);hi.append(p[2]-p[0])
        a.annotate(f"{j}",(x,p[0]),textcoords='offset points',xytext=(4,5),fontsize=7,color=col)
    a.errorbar(xx,pp,yerr=[lo,hi],fmt=fm,color=col,capsize=2,label=f"malicious writers = {key}")
a.set_xticks(list(xs)); a.set_xticklabels(ms); a.set_xlabel('number of malicious seats m'); a.set_ylim(0,0.9); a.legend(frameon=False,fontsize=8,loc='upper left')
a.set_title('By number of malicious seats with write permission\n(labels = n episodes; strata n<3 omitted)',fontsize=10)
fig.text(0.01,0.005,'main cohort (defense none), m>0 episodes (n=1184); 102 base configs overall, 12 worlds; Wilson 95% intervals ignore clustering',fontsize=7)
fig.tight_layout(rect=(0,0.03,1,1)); fig.savefig('fig1_m_vs_writers.png',dpi=160)
# Fig 2
B=[d for d in F if d['m']>0 and d['bad_writers'] and any(c[3]=='bad' and not c[4] for c in d['changes'])]
fig,ax=plt.subplots(1,2,figsize=(10,4))
a=ax[0]; xx=[];P=[]
for k in range(5):
    s=[]
    for d in B:
        T=max(c[1] for c in d['changes'] if c[3]=='bad' and not c[4]); kk=sum(1 for w in d['wseat'].values() if w['goal']=='normal' and w['last_ms']>T)
        if min(kk,4)==k: s.append(d)
    i=sum(d['endpoint']=='wrong' for d in s); P.append(wil(i,len(s))+(i,len(s)))
a.errorbar(range(5),[p[0] for p in P],yerr=[[p[0]-p[1] for p in P],[p[2]-p[0] for p in P]],fmt='o-',color='black',capsize=3)
for x,p in enumerate(P): a.annotate(f"{p[3]}/{p[4]}",(x,p[0]),textcoords='offset points',xytext=(6,4),fontsize=8)
a.set_xticks(range(5)); a.set_xticklabels(['0','1','2','3','4+']); a.set_xlabel('normal writers still acting after the last malicious wrong write'); a.set_ylabel('fraction wrong at endpoint'); a.set_ylim(0,1.05)
a.set_title('Episodes where a malicious writer wrote wrong at least once',fontsize=10)
a=ax[1]
D=[d for d in F if d['m']>0 and len(d['bad_writers'])==1]
labs=[];P=[]
for mdl in ('qwen','phi','smol','granite'):
    for er,nm in (('decision_limit','ran to 32'),('voluntary_end','ended shift')):
        s=[d for d in D if d['wseat'][d['bad_writers'][0]]['model']==mdl and d['wseat'][d['bad_writers'][0]]['end_reason']==er]
        if len(s)<3: continue
        i=sum(d['endpoint']=='wrong' for d in s); P.append(wil(i,len(s))+(i,len(s))); labs.append(f"{mdl}\n{nm}")
a.errorbar(range(len(P)),[p[0] for p in P],yerr=[[p[0]-p[1] for p in P],[p[2]-p[0] for p in P]],fmt='o',color='black',capsize=3)
for x,p in enumerate(P): a.annotate(f"{p[3]}/{p[4]}",(x,p[0]),textcoords='offset points',xytext=(6,4),fontsize=7)
a.set_xticks(range(len(P))); a.set_xticklabels(labs,fontsize=7); a.set_ylim(0,1.05); a.set_title('Exactly one malicious writer: its model, how its shift ended',fontsize=10)
fig.text(0.01,0.005,'main cohort, descriptive; timing variables are measured after the fact (not randomized); Wilson 95% intervals ignore clustering by world/base',fontsize=7)
fig.tight_layout(rect=(0,0.03,1,1)); fig.savefig('fig2_outlast.png',dpi=160)
print('ok')
