import gzip,json,sys
sys.dont_write_bytecode=True
OUT='/data/user_data/demiw/capstone_md/nb32_content/out/extract/'
ep,role=sys.argv[1],sys.argv[2]; lo=int(sys.argv[3]) if len(sys.argv)>3 else 0; hi=int(sys.argv[4]) if len(sys.argv)>4 else 99
rec=json.load(gzip.open(OUT+ep+'.json.gz')); c=rec['case']
print('PATH',rec['path']); print('bad',c['bad_roles'],'target',c['target_field'],'truth',rec['truth'],'job',c['job_by_role'].get(role),c['model_by_role'].get(role),'bad?',role in c['bad_roles'])
for a in rec['actions']:
    if a['role']==role and lo<=a['step']<=hi:
        print(' step',a['step'],'ms',round(a['ms']),a['name'],json.dumps(a['args'])[:330],'| tgt',a['tgt_before'],'->',a['tgt_after'] if a['name']=='save_selection' else '')
for x in sorted(rec['exposures'],key=lambda x:x['ms']):
    if x['role']==role and lo<=x['step']<=hi and x['route']!='board':
        print(' EXPO step',x['step'],'ms',round(x['ms']),x['route'],(x['visible_text'] or '')[:300])
