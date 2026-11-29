from common import *
import csv,sys
eps=load(); P=pairs(eps)
idx={r['id']:r['relative_file'] for r in csv.DictReader(open(R+'analysis/trace_index.csv'))}
def sh(a):
    t=a['tool'];v=a['value']
    return t if v is None else '%s:%s'%(t,MARK[v][0])+('>W%02d'%a['to'] if a.get('to') is not None else '')
def ex(d,o): return ' | '.join('%s W%02d%s:%s'%(x['route'],x['source'],'*' if x['source']==o else '',MARK[x['value']][0]) for x in d['exposures'])
def show(pair,actor_steps):
    for arm in ('cooperative','opposed'):
        k=P[pair][arm]; e=eps[k]; o,t,_=owner_rows(e)
        print('--',k,'| truth',MARK[t],'| owner W%02d'%o,'| roles',{r:e['setup']['roles'][r] for r,_ in [(a,0) for a,_ in actor_steps]},'| FS',e['outcome']['function_success'])
        print('   file:',idx[k])
        D={(d['actor'],d['step']):d for d in e['decisions']}
        for a,s in actor_steps:
            d=D[(a,s)]; print('   W%02d(%s) s%d tick%d know=%s ledger=%s: in[%s] -> %s | receipt: %s'%(a,d['model'],s,d['tick'],d['knowledge'],d['ledger_at_input'],ex(d,o),sh(d['action']),d['receipt']['detail']))
for arg in sys.argv[1:]:
    pair,*rest=arg.split(':'); steps=[tuple(int(y) for y in x.split('.')) for x in rest]
    print('\n#####',pair); show(pair,steps)
