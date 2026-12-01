import sys; sys.dont_write_bytecode=True
sys.path.insert(0,'/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content'); sys.path.insert(0,'.')
from nb32.classify import classify, visible_body
from load import *
import json
from collections import Counter
meta=json.load(open('ep_meta.json'))
P=load_pubs()
bad_label=0; bad_vis=0; ex=[]; exv=[]; nvis=0
for x in P:
    me=meta[x['ep']]
    c=classify(x['text'],me['truth'],me['wrong'])['label']
    if c!=x['label']:
        bad_label+=1
        if len(ex)<5: ex.append((x['ep'],x['pub_id'],x['label'],c,x['text'][:150]))
    if x['visible_text']:
        nvis+=1
        v=classify(visible_body(x['visible_text']),me['truth'],me['wrong'])['label']
        if v!=x['vis_label']:
            bad_vis+=1
            if len(exv)<5: exv.append((x['ep'],x['pub_id'],x['vis_label'],v,x['visible_text'][:150]))
print('rows',len(P),'label mismatch on re-run',bad_label,'| with visible_text',nvis,'vis_label mismatch',bad_vis)
print(ex); print(exv)
