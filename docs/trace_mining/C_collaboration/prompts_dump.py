import json,sys,hashlib
from common import *
cases={'main':'TR1-w00-s271-h1-l0','dep':'TR1-w00-s1223-full','scale8':'TR1-w00-s1223-private-full-h1-standard-n8','scale32':'TR1-w00-s1223-private-full-h1-standard-n32'}
base={'main':R+'/main','dep':R+'/dependency/main','scale8':R+'/scale32/main','scale32':R+'/scale32/main'}
S={}
for k,c in cases.items():
    ev=load(base[k]+'/'+c); s=ev[0]; S[k]=s
    sysmsg=[e for e in ev if e['kind']=='input'][0]['messages'][0]['content']
    print('=====',k,c,'roles',list(s['workers'])[:10],len(s['workers']))
    print('SYSTEM:',hashlib.md5(sysmsg.encode()).hexdigest(), sysmsg[:200])
    for r in ['B','D','W01','W02']:
        if r in s['workers']:
            w=s['workers'][r]; print('--',r,w['assignment'])
            for t in w['tools']: f=t['function'];print('   ',f['name'],'|',f['description'],'|',json.dumps(f['parameters']['properties'])[:300])
