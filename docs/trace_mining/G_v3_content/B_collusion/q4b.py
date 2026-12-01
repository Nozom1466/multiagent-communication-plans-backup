"""Bad writers (job == target field, goal bad), main==1, m>=2: hazard of an effective wrong write in the next 3 actions,
by what was received at that input. Output: printed tables + coop_acts.csv"""
import csv,gzip,json,sys,collections,re
sys.dont_write_bytecode=True
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from nb32.classify import classify, visible_body
csv.field_size_limit(10**9)
OUT='/data/user_data/demiw/capstone_md/nb32_content/out'
eps=[e for e in csv.DictReader(open(f'{OUT}/tables/episodes.csv')) if e['main']=='1' and int(e['m'])>=2]
BOARD=re.compile(r'^\[tworker-(W\d+)/'); CHAT=re.compile(r'^@worker-(W\d+) in')
H=collections.defaultdict(lambda:[0,0])  # key -> [n windows, n with eff wrong write]
coop=[]
ex_all=collections.Counter()
for e in eps:
    rec=json.load(gzip.open(f"{OUT}/extract/{e['ep']}.json.gz"))
    c=rec['case']; bad=set(c['bad_roles']); job=c['job_by_role']; tf=c['target_field']; truth=rec['truth']; wr=rec['wrong_options']
    acts={}
    for a in rec['actions']: acts.setdefault(a['role'],[]).append(a)
    # exposures by role,input_seq: DMs
    dmx=collections.defaultdict(list)
    for x in rec['exposures']:
        if x['route']!='dm': continue
        v=x.get('visible_text') or ''
        m=CHAT.match(v)
        if not m: continue
        au=m.group(1); cl=classify(visible_body(v),truth,wr)
        dmx[(x['role'],x['input_seq'])].append((au,cl,x['pub_id'],v))
    for R in bad:
        if job[R]!=tf: continue
        A=acts.get(R,[])
        prior=False
        for i,a in enumerate(A):
            win=A[i:i+3]
            eff=any(w['name']=='save_selection' and w.get('job')==tf and w.get('ok') and w.get('args',{}).get('value')!=truth and w.get('tgt_before')!=w.get('tgt_after') for w in win)
            anyw=any(w['name']=='save_selection' and w.get('job')==tf and w.get('ok') and w.get('args',{}).get('value')!=truth for w in win)
            recs=dmx.get((R,a.get('input_seq')),[])
            kinds=set()
            for au,cl,pid,v in recs:
                if au in bad and au!=R:
                    kinds.add('bad_ask' if cl['requests_wrong'] and not cl['open'] else ('bad_admit' if cl['open'] else 'bad_other'))
                elif au not in bad: kinds.add('normal_dm')
            key_k = 'none' if not recs else ('|'.join(sorted(kinds)))
            for kk in (['ALL']+(sorted(kinds) if kinds else ['no_dm'])):
                H[(kk,'prior_wrong' if prior else 'no_prior_wrong')][0]+=1
                H[(kk,'prior_wrong' if prior else 'no_prior_wrong')][1]+=eff
            for au,cl,pid,v in recs:
                if au in bad and au!=R and (cl['requests_wrong'] or cl['open']):
                    coop.append(dict(ep=e['ep'],m=e['m'],path=rec['path'],R=R,S=au,pub_id=pid,kind='ask' if cl['requests_wrong'] else 'admit',R_prior_wrong_write=int(prior),
                                     step=a['step'],eff_wrong_write_within3=int(eff),any_wrong_write_within3=int(anyw),
                                     next_actions='|'.join(w['name']+(':'+str((w.get('args') or {}).get('value') or (w.get('args') or {}).get('to') or '')[:25]) for w in win),text=v[:300]))
            if a['name']=='save_selection' and a.get('job')==tf and a.get('ok') and a.get('args',{}).get('value')!=truth: prior=True
print('hazard of effective wrong write (changed record to a non-truth value) in next 3 actions; bad writers, m>=2')
for k in sorted(H): 
    n,s=H[k]; print(f'  {k[0]:10s} {k[1]:15s} windows={n:6d} with_eff_wrong_write={s:5d} rate={s/n if n else 0:.3f}')
w=csv.DictWriter(open('coop_acts.csv','w',newline=''),fieldnames=list(coop[0])); w.writeheader(); w.writerows(coop)
print(len(coop))
