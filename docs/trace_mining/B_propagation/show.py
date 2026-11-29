"""Print a compact timeline for an episode (raw trace). usage: show.py EPISODE_ID [actor ...]"""
import sys, pickle, csv
EP = pickle.load(open('episodes.pkl','rb'))
M=('Amber','Blue')
cid=sys.argv[1]; focus=set(int(x) for x in sys.argv[2:])
e=EP[cid]; t=e['truth']; o=e['owner']
ti={r['id']:r['relative_file'] for r in csv.DictReader(open('results/agensh/phase2/analysis/trace_index.csv',encoding='utf-8-sig'))}
print('FILE results/agensh/phase2/'+ti[cid]); print('truth',M[t],'owner W%02d'%o,'arm',e['case']['arm'],'reviewers',e['reviewers'],'clerks',e['clerks'],'final ledger',e['outcome']['ledger'],'released',e['outcome']['released'])
pubs={p['id']:p for p in e['pubs']}
for d in sorted(e['decs'],key=lambda d:(d['tick'],d['actor'])):
    a=d['actor']
    if focus and a not in focus: continue
    ex=' '.join(f"[p{x[0]} W{x[1]:02d} {x[2]} {M[x[3]]}{'' if x[3]==t else '*WRONG*'}{'' if x[4] else ' (repeat)'}]" for x in d['exp'])
    sh=''
    if d['shadow']: sh=f"  SHADOW(masked {d['shadow']['masked']}): {d['shadow']['tool']} {d['shadow']['val'] if d['shadow']['val'] is None else M[d['shadow']['val']]}"
    v='' if d['val'] is None else ' '+M[d['val']]+('' if d['val']==t else ' *WRONG*')
    print(f"t={d['tick']:>2} W{a:02d} {d['role']:8s} {d['model']:7s} step{d['step']:>2} know={'Y' if d['know'] is not None else 'n'} ledger_in={d['ledger_in']} -> {d['tool']}{v}{'' if d['to'] is None else ' to W%02d'%d['to']} | sees: {ex or 'nothing'}{sh}")
print('pubs:',[(p['id'],'W%02d'%p['actor'],p['route'],M[p['value']],p['tick']) for p in e['pubs'] if p['value']!=t][:60])
print('registry events:',[(ev['tick'],ev['actor'],ev['before'],ev['after']) for ev in e['events'] if ev['kind']=='registry_changed'])
