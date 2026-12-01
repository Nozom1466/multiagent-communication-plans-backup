# per-episode truth/wrong options + bad_roles from extract (read-only)
import gzip,json,os,sys
sys.path.insert(0,'.')
from load import *
E_=load_eps()
D='/data/user_data/demiw/capstone_md/nb32_content/out/extract/'
meta={}
for ep,r in E_.items():
    if r['main']!='1': continue
    d=json.load(gzip.open(D+ep+'.json.gz'))
    meta[ep]=dict(truth=d['truth'],wrong=d['wrong_options'],bad=d['case']['bad_roles'],path=d['path'])
json.dump(meta,open('ep_meta.json','w'))
print(len(meta))
