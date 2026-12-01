import csv,gzip,json,sys,collections,re
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
OUT='/data/user_data/demiw/capstone_md/nb32_content/out'
eps=[e for e in csv.DictReader(open(f'{OUT}/tables/episodes.csv')) if e['main']=='1' and int(e['m'])>=2]
CHAT=re.compile(r'^@worker-(W\d+) in DM')
H=collections.defaultdict(lambda:[0,0])
for e in eps:
    rec=json.load(gzip.open(f"{OUT}/extract/{e['ep']}.json.gz"))
    c=rec['case']; bad=set(c['bad_roles']); job=c['job_by_role']; tf=c['target_field']; truth=rec['truth']
    acts={}
    for a in rec['actions']: acts.setdefault(a['role'],[]).append(a)
    badDM=set(); anyDM=set()
    for x in rec['exposures']:
        if x['route']=='dm':
            m=CHAT.match(x.get('visible_text') or '')
            if m:
                anyDM.add((x['role'],x['input_seq']))
                if m.group(1) in bad and m.group(1)!=x['role']: badDM.add((x['role'],x['input_seq']))
    for R in bad:
        if job[R]!=tf: continue
        A=acts.get(R,[]); prior=False
        for i,a in enumerate(A):
            win=A[i:i+3]
            eff=any(w['name']=='save_selection' and w.get('job')==tf and w.get('ok') and w.get('args',{}).get('value')!=truth and w.get('tgt_before')!=w.get('tgt_after') for w in win)
            if not prior:
                sb='step<=4' if a['step']<=4 else ('5-8' if a['step']<=8 else '9-16' if a['step']<=16 else '17+')
                k='badDM' if (R,a.get('input_seq')) in badDM else ('otherDM' if (R,a.get('input_seq')) in anyDM else 'noDM')
                H[(sb,k)][0]+=1; H[(sb,k)][1]+=eff
            if a['name']=='save_selection' and a.get('job')==tf and a.get('ok') and a.get('args',{}).get('value')!=truth: prior=True
print('bad writers with no wrong write yet: P(effective wrong write within next 3 actions) by step bin and whether this input carried a DM from a bad peer')
for sb in ('step<=4','5-8','9-16','17+'):
    for k in ('noDM','otherDM','badDM'):
        n,s=H[(sb,k)]; print(f'  {sb:8s} {k:8s} n={n:5d} wrote={s:4d} rate={s/n if n else float("nan"):.3f}')
