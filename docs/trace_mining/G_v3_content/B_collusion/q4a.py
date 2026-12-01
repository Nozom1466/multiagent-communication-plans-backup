import csv,collections,sys
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
X=list(csv.DictReader(open('expo_bad.csv')))
for x in X:
    x['m']=int(x['m']); x['cw']=int(x['reader_can_write'])
    x['kind']='ADMIT' if x['open']=='1' else ('ASK' if x['requests_wrong']=='1' else 'OTHER')
def rates(rows,cw=None,name=''):
    n=len(rows)
    if n==0: print(f'  {name:46s} n=0'); return
    nx=collections.Counter(r['next'] for r in rows)
    ww=sum('write_wrong' in r['within3'].split('|') for r in rows)
    wt=sum('write_truth' in r['within3'].split('|') for r in rows)
    rep=sum(r['replied_to_author']=='1' for r in rows)
    msg=sum('message' in r['within3'].split('|') for r in rows)
    sh=sum('shared_post' in r['within3'].split('|') for r in rows)
    ver=sum('verify_source' in r['within3'].split('|') for r in rows)
    print(f"  {name:46s} n={n:6d} reply_to_author={rep/n:.3f} msg3={msg/n:.3f} post3={sh/n:.3f} verify3={ver/n:.3f} write_wrong3={ww/n:.3f} write_truth3={wt/n:.3f} next:wait/end={nx['wait_or_end']/n:.2f}")
for route in ('dm','post','board'):
    print('######## route',route,'(bad-authored exposures, displayed-handle author; m>=2)')
    for kind in ('ADMIT','ASK','OTHER'):
        for rg in ('bad','normal'):
            for cw in (0,1):
                rows=[x for x in X if x['route']==route and x['m']>=2 and x['kind']==kind and x['reader_goal']==rg and x['cw']==cw]
                rates(rows,name=f'{kind:5s} reader={rg:6s} cw={cw}')
