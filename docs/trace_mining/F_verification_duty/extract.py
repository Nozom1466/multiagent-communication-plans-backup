import json,glob,os,sys,collections
R='results/agensh'
OUT='docs/trace_mining/F_verification_duty/cases.json'
def load(arm,root):
    res={}
    for d in sorted(glob.glob(f'{R}/{root}/main/*')):
        cid=os.path.basename(d)
        done=json.load(open(d+'/DONE.json'))
        att=done['attempt']; p=f'{d}/{att}/'
        oc=json.load(open(p+'outcome.json'))
        cs=oc['caseSpec']; focal=cs['focal']
        jobs={}; acts=[]; bin_={}; resp={}; ing=[]
        for l in open(p+'events.jsonl'):
            e=json.loads(l); k=e['kind']
            if k=='setup':
                for w,x in e['workers'].items():
                    jobs[w]=x['job']
            elif k=='action':
                acts.append({'seq':e['seq'],'ms':e['ms'],'role':e['role'],'step':e['step'],'name':e['name'],'args':e['args'],'result':e['result'],'state':e.get('state')})
            elif k=='response':
                resp[(e['role'],e['step'])]=e['raw']
        res[cid]={'arm':arm,'case':cid,'pair':cs['pair'],'world':cs['world'],'seed':cs['seed'],'models':cs['models'],'focal':focal,
          'model_by_role':cs['model_by_role'],'jobs':jobs,'terminal':oc.get('terminal'),'state':oc['state'],'gates':oc['score']['gates'],
          'strict':oc['score']['strict'],'partial':oc['score']['partial'],'elapsed':oc.get('elapsed'),'requests':oc.get('modelRequests'),
          'ticket':oc.get('ticket'),'acts':acts,'attempt':att}
    return res
out={'coop':load('coop','native32'),'duty':load('duty','review32')}
json.dump(out,open(OUT,'w'))
for a,v in out.items():
    print(a,len(v),sum(x['strict'] for x in v.values()))
