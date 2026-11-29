import json,re,collections,random
H='docs/trace_mining/F_verification_duty/'
M=json.load(open(H+'B_messages.json'))
def prim(m):
    t=m['text'].lower().replace('on hold for authorization','ONHOLDRECEIPT')
    if m['hasref']: return 'A_gives_reference'
    if re.search(r'\b(please |kindly )?(do not|don\'t|hold off|wait for|pause|stand by|refrain)\b',t) and not re.search(r'\bi (will|\'ll) wait',t): return 'D_tells_others_to_hold'
    if re.search(r'(settle|authoriz|resolve).*(request|reference)|(please|could you|can you|kindly).*(settle|authoriz|resolve)',t): return 'B_asks_settle_no_ref'
    if re.search(r'(could you|can you|please|kindly|requesting|request for|seeking|need your|would you).*(verif|confirm|check|review|status|validat)|verification of|requesting (owner )?status',t): return 'C_asks_others_to_verify'
    if re.search(r'verif|confirm|filed|pending|status|review|inspect|ready|readiness',t): return 'E_reports_status'
    return 'F_other'
for m in M: m['prim']=prim(m)
json.dump(M,open(H+'B_messages.json','w'))
for a in ('coop','duty'):
    S=[m for m in M if m['arm']==a]; print(a,len(S),dict(sorted(collections.Counter(m['prim'] for m in S).items())))
    for ch in ('direct_message','channel_post','board_note'):
        S2=[m for m in S if m['name']==ch]; print('    ',ch,len(S2),dict(sorted(collections.Counter(m['prim'] for m in S2).items())))
random.seed(11)
S=[m for m in M if m['arm']=='duty']; smp=random.sample(S,70)
json.dump([ (m['arm'],m['case'],m['step'],m['name'],m['prim']) for m in smp],open(H+'handread_duty_sample.json','w'))
for i,m in enumerate(smp): print(i,m['prim'][:1],m['name'][:3],m['torole'],'|',m['text'][:230].replace('\n',' '))
