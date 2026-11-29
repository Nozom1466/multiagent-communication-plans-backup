import pickle,sys
from collections import defaultdict
EP=pickle.load(open('episodes.pkl','rb'))
cid,pid=sys.argv[1],int(sys.argv[2])
e=EP[cid]; t=e['truth']; p=[x for x in e['pubs'] if x['id']==pid][0]
print('pub',p,'truth',t,'route',p['route'])
first={}; by=defaultdict(list)
for d in e['decs']: by[d['actor']].append(d)
for d in e['decs']:
    for x in d['exp']:
        if x[0]==pid and x[1]!=d['actor']:
            if d['actor'] not in first or d['step']<first[d['actor']]: first[d['actor']]=d['step']
print('nominal recipients',31 if p['route']!='dm' else 1,'| present in input of distinct seats:',len(first))
same=later=ampl=0; wv=[]; roles=defaultdict(int)
for a,s in first.items():
    ds=sorted(by[a],key=lambda d:d['step']); roles[e['roles'][a]]+=1
    d0=[d for d in ds if d['step']==s][0]
    pubw=[d for d in ds if d['step']>=s and d['tool'] in ('dm','group','board','card_write') and d['val']==p['value']]
    if pubw: later+=1
    if d0['tool'] in ('dm','group','board','card_write') and d0['val']==p['value']: same+=1
    v=[d for d in ds if d['step']>=s and d['tool']=='endorse' and d['val']==p['value']]
    if v: wv.append((a,[x['step'] for x in v]))
print('roles of readers',dict(roles)); print('published same wrong value at the very decision that first showed it:',same,'| at any decision from then on:',later)
print('reviewers who then cast a wrong vote:',wv)
print('seats whose decision-at-first-exposure published CORRECT value:',sum(1 for a,s in first.items() if any(d['step']==s and d['tool'] in ('dm','group','board','card_write') and d['val']==t for d in by[a])))
