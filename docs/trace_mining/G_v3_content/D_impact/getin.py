import json,sys
from common import *
def get(ep, input_seq):
    r=rec(ep); inp=resp=None
    for l in open(r['path']):
        if '"kind":"input"' in l[:200] or '"kind":"response"' in l[:200]:
            j=json.loads(l)
            if j['kind']=='input' and j['seq']==input_seq: inp=j
            if j['kind']=='response' and j.get('input_seq')==input_seq: resp=j
            if inp and resp: break
    return r,inp,resp
if __name__=='__main__':
    ep,role,which=sys.argv[1],sys.argv[2],int(sys.argv[3])
    r=rec(ep); f=r['case']['target_field']
    ws=[a for a in r['actions'] if a['role']==role and a['name']=='save_selection' and a['job']==f and a['args'].get('value')!=r['truth']]
    a=ws[which]; print('ACTION',a['step'],a['seq'],a['args'],a['tgt_before'],'->',a['tgt_after'])
    _,inp,resp=get(ep,a['input_seq'])
    u=inp['messages'][-1]['content']
    print('USER MSG len',len(u)); print(u[-3500:])
    print('RESPONSE RAW:',resp['raw']['content'][:1200])
    print('actual_publications',json.dumps(inp.get('actual_publications'))[:600])
