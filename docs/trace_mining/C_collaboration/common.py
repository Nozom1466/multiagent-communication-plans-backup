import json, glob, os, re, collections
R='results/agensh'
def ev_path(d):
    fs=sorted(glob.glob(d+'/attempt-*/events.jsonl'))
    return fs
def load(d):
    fs=ev_path(d)
    assert len(fs)>=1,d
    f=fs[-1]
    return [json.loads(l) for l in open(f)]
def episodes(batch):
    base={'main':R+'/main','dep':R+'/dependency/main','scale':R+'/scale32/main'}[batch]
    return sorted(x for x in os.listdir(base) if os.path.isdir(base+'/'+x)), base
