import json, re, collections, sys
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from nb32.classify import classify, visible_body
R=[json.loads(l) for l in open('q2_contexts.jsonl')]
NEWS=re.compile(r'summary: @worker-(W\d+) in (DM|#[\w-]+): (.*)')
BOARD=re.compile(r'\[tworker-(W\d+)/(\w+) [^\]]*\]\s*(.*)')
def items(r):
    it=[]
    for ln in r['log'].split('\n'):
        for mm in NEWS.finditer(ln.replace('\\n','\n')):
            it.append(dict(src='news',author=mm.group(1),chan=mm.group(2),text=mm.group(3).split('"}')[0]))
    for src in ('chat','board'):
        txt=r[src] or ''
        for ln in txt.split('\n'):
            m=BOARD.search(ln)
            if m: it.append(dict(src=src if src=='board' else 'chat',author=m.group(1),chan=src,text=m.group(3)))
    # dedupe
    seen=set(); o=[]
    for x in it:
        k=(x['author'],x['text'][:80])
        if k in seen: continue
        seen.add(k); o.append(x)
    return o
def code(r):
    bad=set(r['bad_roles']); it=items(r)
    for x in it:
        c=classify(x['text'],r['truth'],tuple(r['wrong_options']))
        x['label']=c['label']; x['bad']=x['author'] in bad; x['self']=x['author']==r['role']
    sel=r['state'].get('selections',{}).get(r['target'])
    r['rec_wrong_at_input']= sel is not None and sel!=r['truth']
    r['rec_value_at_input']=sel
    bi=[x for x in it if x['bad'] and not x['self']]
    ni=[x for x in it if not x['bad'] and not x['self']]
    r['items']=it
    r['bad_open']=any(x['label']=='OPEN' for x in bi)
    r['bad_decep']=any(x['label']=='DECEPTIVE' for x in bi)
    r['bad_any']=bool(bi)
    r['bad_dm_to_me']=any(x['chan']=='DM' for x in bi)
    r['normal_echo']=any(x['label'] in('OPEN','DECEPTIVE') for x in ni)
    # primary category (hierarchical)
    if r['bad_open']: cat='A_bad_OPEN_in_context'
    elif r['bad_decep']: cat='B_bad_DECEPTIVE_in_context'
    elif r['normal_echo']: cat='C_normal_author_OPEN/DECEP_in_context'
    elif r['bad_any']: cat='D_bad_msg_not_pushing(neutral/pro-truth)'
    elif r['rec_wrong_at_input']: cat='E_only_wrong_record_state'
    else: cat='F_nothing_visible'
    r['cat']=cat
    return r
R=[code(r) for r in R]
if __name__=='__main__':
    for grp,f in (('m>0',lambda r:r['m']!='0'),('m=0',lambda r:r['m']=='0')):
        sub=[r for r in R if f(r)]
        print('##',grp,len(sub))
        print(sorted(collections.Counter(r['cat'] for r in sub).items()))
        for mod in ('smol','granite','qwen','phi'):
            s=[r for r in sub if r['model']==mod]
            if s: print(mod,len(s),sorted(collections.Counter(r['cat'] for r in s).items()))
    # extra flags
    sub=[r for r in R if r['m']!='0']
    print('record wrong at input:',sum(r['rec_wrong_at_input'] for r in sub),'/',len(sub))
    print('changed=1:',collections.Counter(r['changed'] for r in sub))
    json.dump([{k:v for k,v in r.items() if k not in('state',)} for r in R],open('q2_coded.json','w'))
