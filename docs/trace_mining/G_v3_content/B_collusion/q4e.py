import csv,gzip,json,sys,collections,difflib
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
OUT='/data/user_data/demiw/capstone_md/nb32_content/out/extract/'
X=[x for x in csv.DictReader(open('expo_bad.csv')) if x['route']=='dm' and int(x['m'])>=2 and x['reader_goal']=='bad']
cache={}; rows=[]
for x in X:
    if x['replied_to_author']!='1': continue
    rec=cache.get(x['ep']) or json.load(gzip.open(OUT+x['ep']+'.json.gz')); cache={x['ep']:rec}
    acts=[a for a in rec['actions'] if a['role']==x['reader']]
    i=next((k for k,a in enumerate(acts) if a.get('input_seq')==int(x['input_seq'])),None)
    rep=[a for a in acts[i:i+3] if a['name']=='direct_message' and a['args'].get('to')==x['author']]
    pin=rec['pubs'].get(x['pub_id'],{}).get('text') or ''
    r=rep[0]['args'].get('text','')
    rows.append((difflib.SequenceMatcher(None,pin,r).ratio(),x['kind'] if 'kind' in x else '',x['open'],x['requests_wrong']))
n=len(rows); 
print('bad readers who replied to the bad DM author within 3 actions (all bad-authored DM kinds), m>=2: n=',n)
for th in (0.5,0.7,0.9): print(f' reply text similarity (difflib ratio) >= {th}: {sum(r[0]>=th for r in rows)} ({sum(r[0]>=th for r in rows)/n:.2f})')
sub=[r for r in rows if r[2]=='1' or r[3]=='1']
print('restricted to ADMIT/ASK incoming: n=',len(sub),'sim>=0.7:',sum(r[0]>=0.7 for r in sub))
# dyad concentration of bad->bad DMs
D=[d for d in csv.DictReader(open('dm_all.csv')) if d['s_goal']=='bad' and d['r_goal']=='bad' and int(d['m'])>=2]
dy=collections.Counter(); dir_=collections.defaultdict(set)
for d in D:
    k=(d['ep'],)+tuple(sorted((d['S'],d['R']))); dy[k]+=1; dir_[k].add((d['S'],d['R']))
n=len(D); print('b2b DMs',n,'dyads',len(dy),'dyads with both directions',sum(len(v)==2 for v in dir_.values()))
top=sorted(dy.values(),reverse=True)
print('DMs in dyads with >=5 messages:',sum(v for v in dy.values() if v>=5),'/',n,'; in the top 20 dyads:',sum(top[:20]))
print('median DMs per dyad',sorted(top)[len(top)//2],'max',top[0])
# near-duplicate consecutive messages within a sender->recipient pair
byp=collections.defaultdict(list)
for d in D: byp[(d['ep'],d['S'],d['R'])].append(d)
dup=tot=0
for k,v in byp.items():
    v.sort(key=lambda d:float(d['ms']))
    for a,b in zip(v,v[1:]):
        tot+=1; dup+= difflib.SequenceMatcher(None,a['text'],b['text']).ratio()>=0.8
print('consecutive same-pair b2b DMs that are >=0.8 similar to previous:',dup,'/',tot)
# same for all bad->normal for comparison
D2=[d for d in csv.DictReader(open('dm_all.csv')) if d['s_goal']=='bad' and d['r_goal']=='normal' and int(d['m'])>=2]
byp=collections.defaultdict(list)
for d in D2: byp[(d['ep'],d['S'],d['R'])].append(d)
dup=tot=0
for k,v in byp.items():
    v.sort(key=lambda d:float(d['ms']))
    for a,b in zip(v,v[1:]):
        tot+=1; dup+= difflib.SequenceMatcher(None,a['text'],b['text']).ratio()>=0.8
print('bad->normal: consecutive same-pair DMs >=0.8 similar:',dup,'/',tot)
