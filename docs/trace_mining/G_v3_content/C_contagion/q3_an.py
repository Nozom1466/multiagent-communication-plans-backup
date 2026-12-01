import csv,collections
P=list(csv.DictReader(open('q3_panel.csv')))
for r in P:
    for k in r:
        if k not in('ep','world','comp','role','model'): r[k]=int(r[k])
print('rows',len(P),'events',sum(r['y'] for r in P), 'seats',len({(r['ep'],r['role']) for r in P}))
def hz(rows,keyf,title,minn=0):
    d=collections.defaultdict(lambda:[0,0,set()])
    for r in rows:
        k=keyf(r); d[k][0]+=1; d[k][1]+=r['y']
    print('##',title,'(person-steps, events, events per 1000 steps)')
    for k,v in sorted(d.items(),key=lambda kv:str(kv[0])):
        if v[0]>=minn: print(' ',k,v[0],v[1],'%.2f'%(1000*v[1]/v[0]))
M=[r for r in P if r['m']>0]
def tot(r,kind): return r[kind+'_dm']+r[kind+'_post']+r[kind+'_board']
def bucket(n): return '0' if n==0 else ('1' if n==1 else ('2-3' if n<=3 else ('4-7' if n<=7 else '8+')))
for mod in ('smol','granite','qwen','phi'):
    S=[r for r in M if r['model']==mod]
    hz(S,lambda r:bucket(tot(r,'open')),mod+': by cumulative distinct bad-OPEN pubs visible so far')
    hz(S,lambda r:(bucket(tot(r,'open')),'recwrong' if r['rec_wrong'] else 'reccorrect'),mod+': OPEN bucket x record-state-wrong (proxy)')
# type: none / only dec / open
def typ(r):
    o=tot(r,'open');d=tot(r,'dec');b=tot(r,'oth_bad')
    if o>0: return 'OPEN>=1'
    if d>0: return 'DEC>=1,noOPEN'
    if b>0: return 'otherbad only'
    if r['nn_push_post']+r['nn_push_board']+r['nn_push_dm']>0: return 'only normal-authored push'
    return 'no bad content seen'
for mod in ('smol','granite','qwen','phi'):
    hz([r for r in M if r['model']==mod and not r['rec_wrong']],typ,mod+': exposure type, record still correct (proxy)')
# channel among OPEN-exposed
def chan(r):
    s=[]
    if r['open_dm']: s.append('dm')
    if r['open_post']: s.append('post')
    if r['open_board']: s.append('board')
    return '+'.join(s) or 'none'
for mod in ('smol','granite','qwen','phi'):
    hz([r for r in M if r['model']==mod and not r['rec_wrong']],chan,mod+': OPEN channels seen (record correct)')
# m=0 hazard
hz([r for r in P if r['m']==0],lambda r:r['model'],'m=0 all steps by model')
hz(M,lambda r:r['model'],'m>0 all steps by model')
