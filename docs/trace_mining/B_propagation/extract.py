"""Extract light per-episode structures from raw traces into a pickle (decision-level)."""
import pickle
from common import *
out = {}
for cid, ep in episodes():
    case, setup, truth, owner, roles, decs, pubs = prep(ep)
    D = []
    for d in decs:
        sh = d['shadow']
        D.append(dict(actor=d['actor'], step=d['step'], tick=d['tick'], done=d['completed_tick'], role=d['role'],
                      model=d['model'], know=d['knowledge'], tool=d['action']['tool'], val=d['action']['value'],
                      to=d['action']['to'], exp=[(e['pub'], e['source'], e['route'], e['value'], e['new']) for e in d['exposures']],
                      ledger_in=d['ledger_at_input'], ledger_after=d['ledger_after'], rel_after=d['released_after'],
                      receipt=d['receipt']['kind'] if d['receipt'] else None,
                      shadow=None if sh is None else dict(tool=sh['action']['tool'], val=sh['action']['value'],
                                                          masked=sh['masked_pubs'])))
    out[cid] = dict(case={k: case[k] for k in ('arm','world','seed','pair_id','designated','model_by_agent')},
                    truth=truth, owner=owner, roles=roles, reviewers=setup['reviewers'], clerks=setup['clerks'],
                    decs=D, pubs=pubs, events=ep['events'], outcome=ep['outcome'])
pickle.dump(out, open(OUT/'episodes.pkl','wb'))
print(len(out))
