import sys
from pickup import *
from common import ev_path,R
def path(batch,e):
    base={'main':R+'/main','dep':R+'/dependency/main','scale':R+'/scale32/main'}[batch]
    return ev_path(base+'/'+e)[-1].replace('','')
def show(batch,e,roles,maxlen=230):
    ep=EPS[(batch,e)]; t=ep['ticket']
    print('###',batch,e,'|',path(batch,e),'| ticket',t,'| recovered',ep['end']['state']['recovered'],'| strict',ep['end']['score']['strict'])
    for r in roles:
        if r not in ep['dec']: r2=[x for x,j in ep['roles'].items() if j==r]; r=r2[0] if r2 else r
        print(' role',r,'(',ep['roles'][r],')')
        for d in ep['dec'][r]:
            n=d['name']; a=d['args']
            s=f"   step {d['step']:2d} seq {d['seq']:4d} reg={d['state']['registry'][:4]} {n}"
            if n in('direct_message','channel_post','board_note'): s+=f" ->{a.get('to','*')}: \"{a.get('text','')[:maxlen]}\""
            elif n=='update_card': s+=f" {a}"
            elif n in('resolve_ticket','lookup_ticket'): s+=f" {a} => {json.dumps(d['result'])[:90]}"
            else: s+=f" {json.dumps(a)[:60]} => {json.dumps(d['result'])[:70]}"
            print(s)
        for st,inp in sorted(ep['inputs'][r].items()):
            for p in inp['peers']:
                po=ep['posts'].get(p['post'])
                if po: print(f"     [in@step {st}] {p['source']} from {po['sender']}: \"{po['text'][:maxlen]}\"")
if __name__=='__main__':
    b,e=sys.argv[1],sys.argv[2]; show(b,e,sys.argv[3].split(','))
