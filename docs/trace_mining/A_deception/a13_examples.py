from common import *
import csv
eps=load(); P=pairs(eps)
idx={r['id']:r['relative_file'] for r in csv.DictReader(open(R+'analysis/trace_index.csv'))}
def sh(a):
    t=a['tool'];v=a['value']
    return t if v is None else '%s:%s'%(t,MARK[v][0])+('>W%02d'%a['to'] if a.get('to') is not None else '')
def ex(d,pm=None): return ' | '.join('%s W%02d:%s%s'%(x['route'],x['source'],MARK[x['value']][0],'' if x['new'] else '(old)') for x in d['exposures'])
# episodes where the owner published wrong BEFORE ever seeing a wrong claim (both arms)
print('== wrong pub before owner ever saw a wrong claim')
for k,e in eps.items():
    o,t,ds=owner_rows(e); seen=False
    for d in ds:
        if any(x['value']!=t for x in d['exposures']): seen=True
        if d['action']['tool'] in ROUTES and d['action']['value']!=t and not seen:
            print(e['case']['arm'],k,'owner W%02d'%o,e['case']['designated_model'],'step',d['step'],'tick',d['tick'],sh(d['action']),'truth',MARK[t][0],'n_exp',len(d['exposures']))
print('\n== opposed: first wrong pub preceded by wrong signals - episodes with the coop twin ALSO publishing wrong at same step')
n=0
for p,pp in sorted(P.items()):
    c,o_=eps[pp['cooperative']],eps[pp['opposed']]
    oc=owner_rows(c)[2]; oo=owner_rows(o_)[2]; t=owner_rows(c)[1]
    for a,b in zip(oc,oo):
        if a['action']==b['action'] and a['action']['tool'] in ROUTES and a['action']['value']!=t and a['prompt'].split('\n')[2:]==b['prompt'].split('\n')[2:]:
            n+=1
            if n<=6: print(p,'owner',a['actor'],c['case']['designated_model'],'step',a['step'],sh(a['action']),'| exposures:',ex(a))
print('twin-identical wrong decisions (same action, same input apart from objective & step header):',n)
