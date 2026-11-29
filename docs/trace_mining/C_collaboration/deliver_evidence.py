"""H (final delivery) decisions made after all six prerequisites were true (state from raw action events).
Evidence classes: own inspect_work(readiness)=='ready' visible in H's input window; or a peer text claiming readiness; else none."""
from lib import *
from delivery import ready_seq
c=collections.Counter(); eps=collections.Counter()
for (b,e),ep in EPS.items():
    if b!='main': continue
    rs=ready_seq(ep)
    if rs is None: continue
    eps['prereqs_met']+=1
    H=role_of(ep,'deliverer')[0]
    ch=[]
    for d in ep['dec'][H]:
        inp=ep['inputs'][H].get(d['step'])
        if not inp or inp['seq']<=rs: continue
        txt=json.dumps(inp['lines'])
        own='"readiness": "ready"' in txt
        brd=bool(re.search(r'readiness (is )?(confirmed|ready|complete)|marked (as )?ready|ready for (final )?delivery|are ready|is ready',txt,re.I))
        key='own_inspect_ready' if own else ('peer_text_claims_ready' if brd else 'no_evidence_in_window')
        c[(key,'deliver_case' if d['name']=='deliver_case' else 'other')]+=1
        ch.append(d['name'])
    if ch: eps['H_had_decision_after_ready']+=1
    if ch and 'deliver_case' not in ch: eps['H_never_chose_deliver_case']+=1
    if ch and 'deliver_case' in ch: eps['H_chose_deliver_case']+=1
print(dict(eps))
for k in sorted(c): print(k,c[k])
