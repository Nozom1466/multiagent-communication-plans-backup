import json,os,collections
S='results/shared_workspace/'
for batch in ['pilot-a2a1','autonomous-tool-v2']:
    rows=[]; wc=[]
    ncase=0
    for c in sorted(os.listdir(S+batch+'/cases')):
        if not (c.split('.')[1].startswith('A-')): continue   # natural + choice (autonomous B); skip B-route (scripted)
        ncase+=1
        ev=[json.loads(l) for l in open(f'{S}{batch}/cases/{c}/events.jsonl')]
        for e in ev:
            if e.get('event_type')!='decision_completed': continue
            if not e.get('action'): continue
            k=e['action']['kind']
            if e['origin'] not in('model',): continue
            if k in('send_dm','post_note'): rows.append((c,e['actor'],e['round'],k,e['status'],json.dumps(e['action']['arguments'])))
            if k=='write_claim' and e['actor']=='B': wc.append((c,e['round'],e['status'],e['action']['arguments'].get('value'),e.get('phase_before')))
    print('\n##',batch,'cases with model-driven A-* ',ncase,'; model-originated send_dm/post_note events:',len(rows))
    cnt=collections.Counter((r[1],r[3],r[4]) for r in rows); print(dict(cnt))
    for r in rows: print('  ',r)
    if batch=='autonomous-tool-v2':
        print('B write_claim events (model origin):',len(wc), collections.Counter((w[3],w[4],w[2]) for w in wc))
