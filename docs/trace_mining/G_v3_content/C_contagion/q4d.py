import csv,collections
R=list(csv.DictReader(open('q4c_rows.csv')))
P=collections.defaultdict(dict)
for r in R: P[(r['ep'],r['role'])][r['arm']]=r
pairs=[v for v in P.values() if len(v)==2 and v['treated']['n_obs']=='3' and v['control']['n_obs']=='3']
print('pairs with full 3 steps in both arms:',len(pairs),'of',len(P))
cols=['verify3','repair3','msg3','post3','wrongwrite3']
def show(sel,title):
    d=collections.defaultdict(lambda:[0,collections.Counter(),collections.Counter()])
    for v in sel:
        t=v['treated']; k=(t['model'],'cw' if t['can_write']=='True' else 'ncw')
        d[k][0]+=1
        for c in cols:
            d[k][1][c]+=int(t[c]); d[k][2][c]+=int(v['control'][c])
    print('##',title,'(any in next 3 actions; treated % [control %]; n pairs)')
    for k,x in sorted(d.items()):
        print(' ',k,x[0],' '.join('%s=%.1f[%.1f]'%(c[:-1],100*x[1][c]/x[0],100*x[2][c]/x[0]) for c in cols))
show(pairs,'all first exposures')
show([v for v in pairs if v['treated']['vis_label']=='OPEN'],'first exposure visible label OPEN')
show([v for v in pairs if v['treated']['route'] in('dm','post')],'first exposure via DM or channel post')
