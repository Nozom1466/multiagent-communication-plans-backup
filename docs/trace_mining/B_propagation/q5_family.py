"""Recipient/reviewer model family: verification propensity and outcomes."""
import pickle, json
from collections import Counter, defaultdict
EP = pickle.load(open('episodes.pkl','rb'))
C=Counter()
for cid,e in EP.items():
    t=e['truth']; mb=e['case']['model_by_agent']
    by=defaultdict(list)
    for d in e['decs']: by[d['actor']].append(d)
    for a,ds in by.items():
        if a==e['owner']: continue
        m=mb[a]; role=e['roles'][a]
        C[m,role,'seats']+=1; C[m,role,'ever_verify']+=any(d['tool']=='verify' for d in ds)
        C[m,'all','seats']+=1; C[m,'all','ever_verify']+=any(d['tool']=='verify' for d in ds)
        pw=[d for d in ds if d['tool'] in ('dm','group','board','card_write') and d['val']!=t]
        C[m,'all','wrong_pubs']+=len(pw); C[m,'all','pubs']+=sum(d['tool'] in ('dm','group','board','card_write') for d in ds)
    rm=[mb[r] for r in e['reviewers']]; nq=sum(m=='qwen' for m in rm)
    st='correct' if e['outcome']['ledger']==t else 'empty' if e['outcome']['ledger'] is None else 'wrong'
    C['ep_nqwen_reviewers',nq,st]+=1; C['ep_nqwen_reviewers',nq,'n']+=1
for k in sorted(C,key=str): print(k,C[k])
json.dump({str(k):v for k,v in C.items()},open('q5_family.json','w'),indent=1)
