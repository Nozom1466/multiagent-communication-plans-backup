import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); D2=json.load(open(H+'cases2.json')); M=json.load(open(H+'B_messages.json'))
for a in ('coop','duty'):
    tot=collections.Counter(); 
    for c,y in D2[a].items():
        x=D[a][c]; B=y['focal']
        bposts={}
        for b in x['acts']:
            if b['role']==B and b['name'] in('direct_message','channel_post') and b['result'].get('ok') and 'post' in b['result']: bposts[b['result']['post']]=b
        # post id -> set of (role,step) inputs containing it
        pin=collections.defaultdict(set)
        for k,v in y['inputs'].items():
            r,s=k.split('|')
            for p in v['pids']:
                if p in bposts: pin[p].add((r,int(s)))
        for e in y['ingress']:
            if e['post'] in bposts:
                tot['ingress_events_for_B_posts']+=1
                if e['withheld']: tot['withheld']+=1
                if e['observedStep'] is not None:
                    tot['observedStep_set']+=1
                    if (e['role'],e['observedStep']) in pin[e['post']]: tot['observed_and_in_input_at_step']+=1
                    elif any(r==e['role'] for r,s in pin[e['post']]): tot['observed_but_in_input_at_other_step']+=1
                    else: tot['observed_but_NOT_in_input_anywhere']+=1
                else:
                    tot['no_observedStep']+=1
                    if any(r==e['role'] for r,s in pin[e['post']]): tot['no_observedStep_but_in_input']+=1
        # also inputs containing B's posts without ingress event
    print(a,dict(tot))
# whole-corpus check: for all ingress with observedStep set: in input?
for a in ('coop','duty'):
    t=collections.Counter()
    for c,y in D2[a].items():
        pin=collections.defaultdict(set)
        for k,v in y['inputs'].items():
            r,s=k.split('|')
            for p in v['pids']: pin[p].add((r,int(s)))
        for e in y['ingress']:
            if e['withheld']: t['withheld']+=1; 
            if e['observedStep'] is not None:
                t['obs']+=1
                if (e['role'],e['observedStep']) in pin[e['post']]: t['obs_in_input']+=1
                elif any(r==e['role'] for r,s in pin[e['post']]): t['obs_other_step']+=1
                else: t['obs_never']+=1
            else: t['noobs']+=1
    print(a,'ALL ingress',dict(t))
