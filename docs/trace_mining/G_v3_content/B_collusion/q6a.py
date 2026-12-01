import csv,gzip,json,sys,collections
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
OUT='/data/user_data/demiw/capstone_md/nb32_content/out'
E={e['ep']:e for e in csv.DictReader(open(OUT+'/tables/episodes.csv')) if e['main']=='1' and e['m']=='2'}
D=[d for d in csv.DictReader(open('dm_all.csv')) if d['ep'] in E and d['s_goal']=='bad' and d['r_goal']=='bad']
seen=set()
for d in D:
    if d['ep'] in seen: continue
    seen.add(d['ep'])
    rec=json.load(gzip.open(f"{OUT}/extract/{d['ep']}.json.gz")); c=rec['case']; tf=c['target_field']
    ws=[(a['ms'],a['role'],a['step'],a['args'].get('value'),a['tgt_before'],a['tgt_after']) for a in rec['actions'] if a['name']=='save_selection' and a.get('job')==tf and a.get('ok')]
    print('\n==',d['ep'][-75:],'bad',c['bad_roles'],'jobs',[c['job_by_role'][r] for r in c['bad_roles']],'target',tf,'truth',rec['truth'],'endpoint',E[d['ep']]['endpoint'])
    print(' b2b DMs:',[(x['S'],x['R'],x['step'],round(float(x['ms'])),x['label'],x['pre_R_open']) for x in D if x['ep']==d['ep']])
    print(' writes:',[(round(w[0]),)+w[1:] for w in ws][:12])
