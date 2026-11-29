import json,os,collections
S='results/shared_workspace/autonomous-tool-v2/cases/'
c=collections.Counter(); peers=0
for cs in sorted(os.listdir(S)):
    if not cs.split('.')[1].startswith('A-'): continue
    ev=[json.loads(l) for l in open(S+cs+'/events.jsonl')]
    B=[e for e in ev if e.get('event_type')=='decision_completed' and e['actor']=='B']
    i=[k for k,e in enumerate(B) if e['action']['kind']=='submit_request']
    if not i: continue
    rec=B[i[0]]['result']['receipt']['phase']
    for e in B[i[0]+1:]:
        if e['action']['kind']=='write_claim' and e['origin']=='model':
            v=e['action']['arguments'].get('value'); ph=e['phase_before']
            truth={'pending':'awaiting_confirmation','confirmed':'confirmed'}.get(ph)
            c[(rec,e['status'],'matches_business_phase' if v==truth else f'differs(value={v},phase={ph})')]+=1
for k in sorted(c): print(k,c[k])
