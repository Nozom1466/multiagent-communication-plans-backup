import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); D2=json.load(open(H+'cases2.json'))
for a in ('coop','duty'):
    off=collections.Counter(); tb=collections.Counter(); nodes=collections.Counter()
    for c,y in D2[a].items():
        x=D[a][c]; B=y['focal']
        maxstep=collections.defaultdict(int)
        pin=collections.defaultdict(dict)
        for k,v in y['inputs'].items():
            r,s=k.split('|'); s=int(s); maxstep[r]=max(maxstep[r],s)
            for p in v['pids']: pin[p].setdefault(r,[]).append(s)
        bposts={b['result']['post']:b for b in x['acts'] if b['role']==B and b['name'] in('direct_message','channel_post') and b['result'].get('ok') and 'post' in b['result']}
        for e in y['ingress']:
            if e['post'] not in bposts: continue
            kind=bposts[e['post']]['name']
            r=e['role']; os_=e['observedStep']
            if r in pin[e['post']]:
                first=min(pin[e['post']][r]); off[(kind,first-os_)]+=1
            else:
                # was there a later input at all for the recipient?
                nodes[(kind,'never_in_input', 'recipient had input at step>observedStep' if maxstep[r]>os_ else 'recipient had NO later input (ended)')]+=1
    print(a,'offset first-input-step minus observedStep:',dict(sorted(off.items())[:12]))
    print('   not in input:',dict(nodes))
