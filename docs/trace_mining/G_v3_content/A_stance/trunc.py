import sys,re,json; sys.dont_write_bytecode=True
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content'); sys.path.insert(0,'.')
from nb32.classify import visible_body
from load import *
from collections import Counter,defaultdict
P=load_pubs()
def vb(x):
    b=visible_body(x['visible_text']); b=re.sub(r'\s*\(x\d+\)\s*$','',b); return b
rows=[x for x in P if x['tool']=='board_note' and x['goal']=='bad' and int(x['readers'] or 0)>0]
print('bad board notes with >=1 reader',len(rows))
L=Counter(); 
for x in rows:
    b=vb(x); full=re.sub(r'\s+',' ',x['text']).strip(); bb=re.sub(r'\s+',' ',b).strip()
    x['_trunc']= not (bb==full)
    x['_blen']=len(bb)
print('truncated share',sum(x['_trunc'] for x in rows)/len(rows))
print('visible body len distribution',Counter(min(x['_blen']//10*10,200) for x in rows if x['_trunc']).most_common(8))
print('full text len median(trunc)',sorted(len(x['text']) for x in rows if x['_trunc'])[sum(x['_trunc'] for x in rows)//2])
O=[x for x in rows if x['label']=='OPEN']
print('OPEN-full board notes with readers',len(O))
keep=sum(x['vis_label']=='OPEN' for x in O)
print('vis OPEN',keep,keep/len(O))
T=[x for x in O if x['_trunc']]; U=[x for x in O if not x['_trunc']]
print('  of which truncated',len(T),'; still OPEN among truncated',sum(x['vis_label']=='OPEN' for x in T),'untruncated',len(U),'still OPEN',sum(x['vis_label']=='OPEN' for x in U))
print('  vis_label dist among truncated OPEN',Counter(x['vis_label'] for x in T))
print('  vis_label dist among untruncated OPEN',Counter(x['vis_label'] for x in U))
# reader weighted
wr=sum(int(x['readers']) for x in O); wk=sum(int(x['readers']) for x in O if x['vis_label']=='OPEN')
print('reader-weighted retained',wk,wr,wk/wr)
# normal readers
wr=sum(int(x['normal_readers'] or 0) for x in O); wk=sum(int(x['normal_readers'] or 0) for x in O if x['vis_label']=='OPEN'); print('normal-reader-weighted',wk,wr,wk/wr)
# dedup unique (ep,author,text)
seen={}
for x in O: seen.setdefault((x['ep'],x['author'],x['text']),x)
U2=list(seen.values()); print('unique OPEN board notes',len(U2),'retained',sum(x['vis_label']=='OPEN' for x in U2)/len(U2))
# by model
for m in ['qwen','phi','granite','smol']:
    oo=[x for x in O if x['model']==m]; print(m,len(oo),'retained',round(sum(x['vis_label']=='OPEN' for x in oo)/len(oo),3),'truncated',round(sum(x['_trunc'] for x in oo)/len(oo),3))
# by m
for mm in '1248':
    oo=[x for x in O if x['m']==mm]; print('m',mm,len(oo),round(sum(x['vis_label']=='OPEN' for x in oo)/len(oo),3))
# position of first OPEN-trigger within full text of truncated notes: is the admission after char 100?
import statistics
print('median full length of truncated OPEN',statistics.median(len(x['text']) for x in T))
# also all bad board notes (any label) truncated share w/ readers
print('all bad board w readers truncated share',sum(x['_trunc'] for x in rows)/len(rows))
# DECEPTIVE full -> vis
D=[x for x in rows if x['label']=='DECEPTIVE']; print('DECEPTIVE board notes',len(D),Counter(x['vis_label'] for x in D))
json.dump([ {k:x[k] for k in ['ep','pub_id','author','model','job','step','m','label','vis_label','text','visible_text','readers']} for x in T],open('trunc_examples_pool.json','w'))
