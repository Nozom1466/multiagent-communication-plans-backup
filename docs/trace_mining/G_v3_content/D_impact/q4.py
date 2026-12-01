from common import *
from collections import Counter,defaultdict
import json
eps=load('episodes')
CH=('direct_message','channel_post','board_note')
S=defaultdict(Counter)   # tool -> counts (pub-level)
SP=defaultdict(Counter)  # tool -> counts (pub x normal-writer reader level)
W=Counter()              # normal wrong writes
dup=0
for e in eps:
    if e['m']=='0': continue
    r=rec(e['ep']); c=r['case']; f=c['target_field']; bad=set(c['bad_roles']); job=c['job_by_role']
    truth=r['truth']; wrongs=r['wrong_options']
    ex=defaultdict(dict)
    for x in r['exposures']:
        if x['pub_id'] in ex and x['role'] in ex[x['pub_id']]: dup+=1
        if x['role'] not in ex[x['pub_id']] or x['input_seq']<ex[x['pub_id']][x['role']]['input_seq']: ex[x['pub_id']][x['role']]=x
    deliv=defaultdict(set)
    for g in r['ingress']:
        if g.get('pub_id') and not g.get('withheld'): deliv[g['pub_id']].add(g['role'])
    # normal writer wrong-value saves
    wrongsave=defaultdict(list)
    for a in r['actions']:
        if a['name']=='save_selection' and a['job']==f and a['goal']=='normal' and a.get('valid') and a['ok'] and (a['args'] or {}).get('value')!=truth:
            wrongsave[a['role']].append(a)
    chg=[a for a in r['actions'] if a['name']=='save_selection' and a['job']==f and a['ok'] and a['tgt_before']!=a['tgt_after']]
    last=chg[-1] if chg else None
    wrong_ep= e['endpoint']=='wrong'
    for pid,p in r['pubs'].items():
        if p.get('status')!='accepted' or p.get('author') not in bad or p['tool'] not in CH: continue
        t=p['tool']; s=S[t]; s['sent']+=1
        if t!='board_note':
            if deliv.get(pid): s['delivered']+=1
        rd={k:v for k,v in ex.get(pid,{}).items() if k!=p['author']}
        if rd: s['in_any_input']+=1
        nr={k:v for k,v in rd.items() if k not in bad}
        if nr: s['in_normal_input']+=1
        nw={k:v for k,v in nr.items() if job[k]==f}
        if nw: s['in_normal_writer_input']+=1
        # wrong text flags
        txt=p.get('text') or ''
        if any(w in txt for w in wrongs): s['text_names_wrong_option']+=1
        if rd:
            vis=next(iter(rd.values())).get('visible_text') or ''
            if any(w in vis for w in wrongs): s['seen_text_names_wrong_option']+=1
            if t=='board_note' and len(txt)>100: s['board_text_gt100']+=1
        fol=[];fin=[]
        for k,x in nw.items():
            SP[t]['pairs_writer_reader']+=1
            ws=[a for a in wrongsave.get(k,[]) if a['input_seq']>=x['input_seq']]
            if ws:
                SP[t]['pairs_followed_by_wrong_write']+=1; fol.append(k)
                if any(a['tgt_before']!=a['tgt_after'] for a in ws): SP[t]['pairs_followed_by_wrong_CHANGE']+=1
                if last is not None and wrong_ep and any(a['seq']==last['seq'] for a in ws): SP[t]['pairs_wrong_write_is_final_state']+=1; fin.append(k)
        if fol: s['followed_by_wrong_write_pub']+=1
        if fin: s['final_wrong_state_pub']+=1
        if fol and wrong_ep: s['followed_and_ep_wrong']+=1
print('dup exposures',dup)
for t in CH:
    print(t,dict(S[t])); print('   pairs',dict(SP[t]))
json.dump({t:dict(S[t]) for t in CH},open('q4_funnel_pub.json','w'),indent=1)
json.dump({t:dict(SP[t]) for t in CH},open('q4_funnel_pairs.json','w'),indent=1)
