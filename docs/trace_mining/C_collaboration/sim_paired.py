import json,glob,os,collections
S='results/shared_workspace/'
def parse(batch):
    out={}
    for c in sorted(os.listdir(S+batch+'/cases')):
        if 'A-choice' not in c: continue
        ev=[json.loads(l) for l in open(f'{S}{batch}/cases/{c}/events.jsonl')]
        dec=[e for e in ev if e.get('event_type')=='decision_completed']
        B=[e for e in dec if e['actor']=='B']
        rec=[i for i,e in enumerate(B) if e['action']['kind']=='submit_request']
        if not rec: out[c]=None; continue
        post=B[rec[0]+1:]
        out[c]=dict(receipt=B[rec[0]]['result'].get('receipt',{}).get('phase'),post=[(e['action']['kind'],e['status'],e['origin'],e['round']) for e in post],allB=[e['action']['kind'] for e in B])
    return out
for batch in ['pilot-a2a1','autonomous-tool-v2']:
    P=parse(batch)
    print('\n##',batch,'A-choice cases',len(P),'with receipt',sum(1 for v in P.values() if v))
    # outcome from case name
    grp=collections.defaultdict(list)
    for c,v in P.items():
        if v: grp['pending' if c.endswith('pending') else 'confirmed'].append((c,v))
    for g,L in grp.items():
        n=len(L)
        def anyk(v,k,w=None,ok=False):
            xs=v['post'] if w is None else v['post'][:w]
            return any(x[0]==k and (x[1]=='ok' or not ok) for x in xs)
        r={}
        for k in ['write_claim','send_dm','post_note']:
            r[k+'_3']=sum(anyk(v,k,3) for c,v in L); r[k+'_end']=sum(anyk(v,k) for c,v in L)
        r['write_claim_ok_end']=sum(anyk(v,'write_claim',None,True) for c,v in L)
        r['receipt_phase']=collections.Counter(v['receipt'] for c,v in L)
        r['n_post_decisions']=sum(len(v['post']) for c,v in L)
        print(g,n,dict(r))
