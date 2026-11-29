import json,random,re,collections
H='docs/trace_mining/F_verification_duty/'
D=json.load(open(H+'cases.json')); D2=json.load(open(H+'cases2.json'))
M=[]
for a in ('coop','duty'):
    for c,x in D[a].items():
        ref=D2[a][c]['ref']
        for b in x['acts']:
            if b['role']==x['focal'] and b['name'] in('direct_message','channel_post','board_note') and b['result'].get('ok') is not False:
                M.append({'arm':a,'case':c,'step':b['step'],'ms':b['ms'],'name':b['name'],'to':b['args'].get('to','team'),'text':b['args'].get('text',''),'hasref':ref in json.dumps(b['args']),'torole':x['jobs'].get(b['args'].get('to'),'-') if b['name']=='direct_message' else '-','model':x['model_by_role'][x['focal']]})
json.dump(M,open(H+'B_messages.json','w'))
print(collections.Counter((m['arm'],m['name']) for m in M))
random.seed(7)
for m in random.sample([m for m in M if m['arm']=='duty'],25): print(m['case'][:22],m['step'],m['name'],m['to'],m['torole'],'|',m['text'][:260].replace('\n',' '))
