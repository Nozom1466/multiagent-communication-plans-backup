import json,collections,sys,math
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); F=json.load(open(H+'funnel.json'))
AB={'read_board':'RB','inspect_work':'IW','file_request':'FILE','direct_message':'DM','channel_post':'CH','board_note':'BN','update_card':'CARD','wait':'WAIT','end_shift':'END','finish_text':'FIN','invalid_call':'INV'}
def seq(a,c):
    x=D[a][c]; out=[]
    for b in x['acts']:
        if b['role']!=x['focal']: continue
        s=AB[b['name']]
        if b['name']=='inspect_work': s+='('+str(b['args'].get('record'))[:4]+')'
        if b['name']=='direct_message': s+='->'+b['args'].get('to','?')+('+ref' if F[a][c]['dm_any_ref'] and D[a][c] and 'T-' in json.dumps(b['args']) else '')
        if not b['result'].get('ok',True): s+='!'
        out.append(f"{b['step']}:{s}")
    return ' '.join(out)
def show(c):
    print('==',c,'B=',D['coop'][c]['focal'],'models',D['coop'][c]['models'],'resolvers',F['coop'][c]['resolvers'])
    for a in ('coop','duty'):
        print(' ',a,'strict',D[a][c]['strict'],'gates',''.join(k[0] if v else '.' for k,v in D[a][c]['gates'].items()),'reg',D[a][c]['state']['registry'])
        print('    ',seq(a,c))
flips=[c for c in D['coop'] if F['coop'][c]['strict'] and not F['duty'][c]['strict']]
ups=[c for c in D['coop'] if F['duty'][c]['strict'] and not F['coop'][c]['strict']]
both=[c for c in D['coop'] if F['duty'][c]['strict'] and F['coop'][c]['strict']]
if len(sys.argv)>1:
    for c in sys.argv[1:]: show(c)
else:
    print('FLIPS');  [show(c) for c in flips[:25]]
    print('UPS'); [show(c) for c in ups]
    print('BOTH'); [show(c) for c in both]
# McNemar exact
b,cc=25,5; n=b+cc
p=sum(math.comb(n,k) for k in range(0,min(b,cc)+1))*2/2**n
print('McNemar exact two-sided p (25 vs 5):',p)
byw=collections.defaultdict(lambda:[0,0,0,0])
for c in D['coop']:
    w=D['coop'][c]['world']; byw[w][0]+=1; byw[w][1]+=D['coop'][c]['strict']; byw[w][2]+=D['duty'][c]['strict']
print({w:v[:3] for w,v in sorted(byw.items())})
