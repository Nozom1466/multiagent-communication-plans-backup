import csv,gzip,json,sys,collections
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
OUT='/data/user_data/demiw/capstone_md/nb32_content/out'
E={e['ep']:e for e in csv.DictReader(open(OUT+'/tables/episodes.csv')) if e['main']=='1' and int(e['m'])>=2}
D=collections.defaultdict(list)
for d in csv.DictReader(open('dm_all.csv')):
    if d['ep'] in E and d['s_goal']=='bad' and d['r_goal']=='bad': D[d['ep']].append(d)
cnt=collections.Counter(); rows=[]
for ep,dms in D.items():
    rec=json.load(gzip.open(f"{OUT}/extract/{ep}.json.gz")); c=rec['case']; tf=c['target_field']; bad=set(c['bad_roles']); truth=rec['truth']; job=c['job_by_role']
    ws=[a for a in rec['actions'] if a['name']=='save_selection' and a.get('job')==tf and a.get('ok')]
    # DMs to bad writers
    for d in dms:
        R=d['R']
        if job[R]!=tf: continue
        t=float(d['ms'])
        wr=[a for a in ws if a['role']==R and a['args'].get('value')!=truth]
        first_wrong=min([a['ms'] for a in wr],default=None)
        before=first_wrong is not None and first_wrong<t
        cnt[('dm_to_bad_writer', 'R wrote wrong BEFORE dm' if before else ('R wrote wrong only after' if first_wrong else 'R never wrote wrong'))]+=1
    # per (ep,R) first DM
    firstdm={}
    for d in sorted(dms,key=lambda d:float(d['ms'])):
        if job[d['R']]==tf: firstdm.setdefault(d['R'],d)
    for R,d in firstdm.items():
        t=float(d['ms']); wr=[a for a in ws if a['role']==R and a['args'].get('value')!=truth]
        fw=min([a['ms'] for a in wr],default=None)
        key='R wrote wrong BEFORE first b2b DM' if (fw is not None and fw<t) else ('R first wrote wrong only AFTER' if fw else 'R never wrote wrong')
        cnt[('first_dm_per_(ep,bad writer)',key)]+=1
        if fw is not None and fw>t: rows.append((ep,R,d['S'],d['step'],d['label'],d['pre_R_open'],round(fw-t),E[ep]['endpoint']))
for k,v in sorted(cnt.items()): print(k,v)
print('episodes where bad writer R first wrote wrong only after a bad->R DM:',len(rows))
for r in rows[:40]: print(r)
