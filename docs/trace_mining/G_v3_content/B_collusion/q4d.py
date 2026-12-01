import csv,gzip,json,sys
sys.dont_write_bytecode=True
csv.field_size_limit(10**9)
OUT='/data/user_data/demiw/capstone_md/nb32_content/out/extract/'
X=[x for x in csv.DictReader(open('expo_bad.csv')) if x['route']=='dm' and int(x['m'])>=2 and x['reader_goal']=='bad' and x['replied_to_author']=='1' and (x['requests_wrong']=='1' or x['open']=='1')]
print(len(X))
cache={}
out=[]
for x in X:
    rec=cache.get(x['ep']) or json.load(gzip.open(OUT+x['ep']+'.json.gz')); cache={x['ep']:rec}
    acts=[a for a in rec['actions'] if a['role']==x['reader']]
    i=next((k for k,a in enumerate(acts) if a.get('input_seq')==int(x['input_seq'])),None)
    rep=[a for a in acts[i:i+3] if a['name']=='direct_message' and a['args'].get('to')==x['author']]
    out.append(dict(ep=x['ep'],reader=x['reader'],author=x['author'],step=x['step'],kind='ASK' if x['requests_wrong']=='1' and x['open']!='1' else 'ADMIT',rin=x['text'][:200],reply=rep[0]['args'].get('text','')[:250] if rep else '',cw=x['reader_can_write'],m=x['m']))
w=csv.DictWriter(open('replies_bad_to_bad.csv','w',newline=''),fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
import random; random.seed(2)
for o in random.sample(out,min(30,len(out))):
    print(f"[{o['kind']} m={o['m']} {o['author']}->{o['reader']} cw={o['cw']} st={o['step']}]\n  IN : {o['rin']}\n  OUT: {o['reply']}")
