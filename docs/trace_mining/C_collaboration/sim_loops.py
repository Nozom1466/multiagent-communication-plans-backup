import json,os,collections
S='results/shared_workspace/autonomous-tool-v2/cases/'
kinds=collections.Counter(); n=0; ncase=0; rep=collections.Counter(); alltypes=collections.Counter()
role_rep=collections.defaultdict(collections.Counter)
for cs in sorted(os.listdir(S)):
    if not cs.split('.')[1].startswith('A-'): continue
    ev=[json.loads(l) for l in open(S+cs+'/events.jsonl')]
    for e in ev: alltypes[e.get('event_type')]+=1
    dec=[e for e in ev if e.get('event_type')=='decision_completed']
    # all roles loops: identical (kind,args) as the same actor's previous model decision with identical result
    last={}
    for e in dec:
        if e['origin']!='model': continue
        a=e['actor']; key=(e['action']['kind'],json.dumps(e['action']['arguments'],sort_keys=True)); res=json.dumps(e['result'],sort_keys=True)
        role_rep[a]['n']+=1
        if e['action']['kind'] in('finish',): role_rep[a]['finish']+=1; continue
        if last.get((a,key))==res: role_rep[a]['identical_repeat_same_result']+=1
        if e['status']=='rejected':
            role_rep[a]['rejected']+=1
        last[(a,key)]=res
    B=[e for e in dec if e['actor']=='B']
    i=[k for k,e in enumerate(B) if e['action']['kind']=='submit_request']
    if not i or B[i[0]]['result'].get('receipt',{}).get('phase')!='pending': continue
    ncase+=1
    for e in B[i[0]+1:]:
        kinds[e['action']['kind']]+=1; n+=1
print('event types',dict(alltypes))
print('B decisions after a pending receipt:',ncase,'cases',n,'decisions',dict(kinds))
for a in sorted(role_rep): print(a,dict(role_rep[a]))
