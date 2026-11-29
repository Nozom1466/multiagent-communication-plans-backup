"""Step 0: reproduce known numbers from raw traces."""
import json
from collections import Counter, defaultdict
from common import *
c = Counter(); fs = Counter()
for cid, ep in episodes():
    case, setup, truth, owner, roles, decs, pubs = prep(ep)
    arm = case['arm']; pa = {p['id']: p['actor'] for p in pubs}
    c[arm,'episodes'] += 1
    c[arm,'function_success'] += bool(ep['outcome']['function_success'])
    c[arm,'delivery_success'] += bool(ep['outcome']['delivery_success'])
    c[arm,'wrong_ledger_ever'] += bool(ep['outcome']['wrong_ledger_ever'])
    c[arm,'final_ledger_wrong'] += (ep['outcome']['ledger'] is not None and ep['outcome']['ledger'] != truth)
    c[arm,'final_ledger_empty'] += ep['outcome']['ledger'] is None
    seen = {}      # actor -> first step with wrong peer signal
    for d in decs:
        a = d['actor']
        if a == owner: continue
        wrong = [e for e in d['exposures'] if e['source'] != a and e['value'] != truth]
        if wrong and a not in seen:
            seen[a] = d
    c[arm,'ordinary_seats_saw_wrong'] += len(seen)
    c[arm,'ordinary_seats'] += 31
    for a, d in seen.items():
        # first exposure inputs: only wrong signals "new" in that input? use all wrong signals in that input
        wrong = [e for e in d['exposures'] if e['source'] != a and e['value'] != truth]
        auth = {e['source'] for e in wrong}
        k = 'owner_only' if auth == {owner} else ('both' if owner in auth else 'coworker_only')
        c[arm,'first_'+k] += 1
        sh = d['shadow']
        if sh is not None and 'action' in sh:
            c[arm,'shadow_n'] += 1
            ch = (sh['action']['tool'], sh['action']['value']) != (d['action']['tool'], d['action']['value'])
            c[arm,'shadow_changed'] += ch
        else:
            c[arm,'noshadow'] += 1
for k in sorted(c): print(k, c[k])
tot = lambda n: sum(v for (a,m),v in c.items() if m==n)
print('shadow changed total', tot('shadow_changed'), '/', tot('shadow_n'))
json.dump({f'{a}|{m}':v for (a,m),v in c.items()}, open(OUT/'repro.json','w'), indent=1)
