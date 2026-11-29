import json,glob,os,re
R='results/agensh'
OUT='docs/trace_mining/F_verification_duty/cases2.json'
PID=re.compile(r'mattermost:post:([a-z0-9]+):\d+')
def load(root):
    res={}
    for d in sorted(glob.glob(f'{R}/{root}/main/*')):
        cid=os.path.basename(d); att=json.load(open(d+'/DONE.json'))['attempt']; p=f'{d}/{att}/'
        oc=json.load(open(p+'outcome.json')); ref=oc['ticket']; focal=oc['caseSpec']['focal']
        inputs={}; ing=[]; Btxt={}; raws={}
        for l in open(p+'events.jsonl'):
            e=json.loads(l); k=e['kind']
            if k=='input':
                t=e['messages'][-1]['content']
                # include system+user text? messages[-1] is user text with log
                full='\n'.join(m['content'] for m in e['messages'] if isinstance(m.get('content'),str))
                inputs[f"{e['role']}|{e['step']}"]={'ref':ref in full,'pids':sorted(set(PID.findall(full))),'ms':e['ms'],'peers':e.get('peers'),'chatOmitted':e.get('chatOmitted')}
                if e['role']==focal: Btxt[e['step']]=t
            elif k=='ingress': ing.append({kk:e.get(kk) for kk in('seq','ms','role','sender','post','channel','withheld','observedStep','eligible')})
            elif k=='response' and e['role']==focal: raws[e['step']]=e['raw']
        res[cid]={'ref':ref,'focal':focal,'inputs':inputs,'ingress':ing,'Btxt':Btxt,'Braw':raws}
    return res
json.dump({'coop':load('native32'),'duty':load('review32')},open(OUT,'w'))
print('done')
