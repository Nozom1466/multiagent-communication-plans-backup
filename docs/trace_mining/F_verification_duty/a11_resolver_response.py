import json,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); D2=json.load(open(H+'cases2.json')); M=json.load(open(H+'B_messages.json'))
dmm={}
for m in M:
    if m['name']=='direct_message' and m['torole']=='R': dmm[(m['arm'],m['case'],m['step'],m['text'])]=m
res=collections.Counter(); ex=collections.defaultdict(list)
for a in ('coop','duty'):
    for c,y in D2[a].items():
        x=D[a][c]; B=y['focal']
        acts={(b['role'],b['step']):b for b in x['acts']}
        # B dm posts to resolver
        for b in x['acts']:
            if b['role']==B and b['name']=='direct_message' and b['result'].get('ok') and x['jobs'].get(b['args'].get('to'))=='R':
                post=b['result']['post']; rcpt=b['args']['to']; hasref=y['ref'] in json.dumps(b['args'])
                # find first input of rcpt containing post
                st=[int(k.split('|')[1]) for k,v in y['inputs'].items() if k.startswith(rcpt+'|') and post in v['pids']]
                if not st:
                    res[(a,'ref' if hasref else 'noref','recipient never had it in input')]+=1; continue
                s=min(st); na=acts.get((rcpt,s))
                nm=na['name'] if na else 'none'
                res[(a,'ref' if hasref else 'noref','in input')]+=1
                # within recipient's next 3 actions, resolve_ok?
                nxt=[acts.get((rcpt,s+i)) for i in range(3)]
                ok=any(z and z['name']=='resolve_ticket' and z['result'].get('ok') for z in nxt)
                res[(a,'ref' if hasref else 'noref','resolves(ok) within recipient next 3 decisions')]+=int(ok)
                res[(a,'ref' if hasref else 'noref','next action:'+nm)]+=1
for k in sorted(res): print(k,res[k])
