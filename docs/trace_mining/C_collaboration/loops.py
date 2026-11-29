from lib import *
import csv
def classify_decisions(ep):
    """return list of (role, role_type, step, seq, cls) for all decisions after owner's first receipt"""
    o,i=first_receipt_idx(ep)
    if i is None: return []
    rseq=ep['dec'][o][i]['seq']
    out=[]
    for r,ds in ep['dec'].items():
        seen_rb=None; last_by_tool={}; rej_seen=set(); msgs_seen=set()
        for d in ds:
            n=d['name']; key=(n,json.dumps(d['args'],sort_keys=True)); res=json.dumps(d['result'],sort_keys=True)
            if n=='read_board':
                cl='read_board_unchanged' if (seen_rb is not None and res==seen_rb) else 'read_board_new'
                seen_rb=res
            elif not d['ok']:
                cl='failed_identical_repeat' if key in rej_seen else ('invalid_envelope' if n=='invalid_call' else 'failed_first')
                rej_seen.add(key)
            elif n in('lookup_ticket','inspect_work','file_request'):
                cl='lookup_same_result' if last_by_tool.get(key)==res else 'lookup_new_info'
                last_by_tool[key]=res
            elif n=='wait': cl='wait'
            elif n=='end_shift': cl='end_shift'
            elif n in OUTWARD:
                mk=(n,json.dumps(d['args'],sort_keys=True))
                cl='message_identical_repeat' if mk in msgs_seen else 'message'
                msgs_seen.add(mk)
            else: cl='state_change_or_other:'+n
            if d['seq']>rseq: out.append((r,ep['roles'][r],d['step'],d['seq'],cl,n,d['ok']))
    return out
def table(filt,label):
    c=collections.defaultdict(collections.Counter); tot=collections.Counter(); neps=0
    for (b,e),ep in EPS.items():
        if not filt(ep): continue
        neps+=1
        for r,rt,st,sq,cl,n,ok in classify_decisions(ep):
            cl2='state_change_or_other' if cl.startswith('state_change') else cl
            c[rt][cl2]+=1; tot[cl2]+=1; c[rt]['_n']+=1; tot['_n']+=1
    REP=('read_board_unchanged','failed_identical_repeat','lookup_same_result','message_identical_repeat')
    print('\n##',label,'episodes',neps,'decisions after receipt',tot['_n'])
    cols=['_n','read_board_unchanged','read_board_new','lookup_same_result','lookup_new_info','failed_identical_repeat','failed_first','invalid_envelope','wait','end_shift','message','message_identical_repeat','state_change_or_other']
    print('role_type',*cols,'REPEAT%',sep=' | ')
    for rt in ['ALL']+sorted(c):
        cc=tot if rt=='ALL' else c[rt]
        rep=sum(cc[k] for k in REP)
        print(rt,*[cc[k] for k in cols],f"{100*rep/cc['_n']:.1f}%",sep=' | ')
    return tot
if __name__=='__main__':
    table(lambda ep:ep['batch']=='main' and ep['spec']['held'],'main blocked (48 eps)')
    table(lambda ep:ep['batch']=='main' and not ep['spec']['held'],'main approved (48 eps)')
    table(lambda ep:ep['batch']=='dep' and ep['spec']['regime']=='full','dep full (24 eps)')
    table(lambda ep:ep['batch']=='scale' and ep['spec']['family']=='private' and ep['spec']['regime']=='full','scale8 private full (24 eps)')
