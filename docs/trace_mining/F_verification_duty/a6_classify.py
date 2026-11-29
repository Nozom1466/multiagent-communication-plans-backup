import json,re,collections
H='docs/trace_mining/F_verification_duty/'
M=json.load(open(H+'B_messages.json'))
def cls(m):
    t=m['text'].lower(); lab=[]
    if m['hasref']: lab.append('gives_ref')
    if re.search(r'\bsettle|\bresolve|authorize the request|authoriz',t): lab.append('asks_settle')
    if re.search(r'\bhold\b|\bwait\b|do not|don\'t|until |not (yet )?(proceed|endorse|ready)|pause|before (you |we )?(proceed|endorse|hand)',t): lab.append('hold')
    if re.search(r'verif|confirm\b|confirm |please (check|review)|could you (please )?(check|review)|status of',t) and re.search(r'\?|please|could you|request(ing)?|kindly|can you|ask',t) : lab.append('asks_verify')
    if not lab or lab==['gives_ref']: pass
    return lab
for m in M: m['lab']=cls(m)
json.dump(M,open(H+'B_messages.json','w'))
for a in ('coop','duty'):
    S=[m for m in M if m['arm']==a]
    c=collections.Counter(l for m in S for l in m['lab']); print(a,len(S),dict(c),'none',sum(not m['lab'] for m in S))
    c2=collections.Counter(tuple(sorted(m['lab'])) for m in S); print('   combos',c2.most_common(10))
# verify words in coop
for a in ('coop','duty'):
    S=[m for m in M if m['arm']==a]
    print(a,'mentions "verif"',sum('verif' in m['text'].lower() for m in S),'of',len(S), 'mentions "independent"',sum('independent' in m['text'].lower() for m in S),'echoes handoff',sum('handoff' in m['text'].lower() for m in S))
# 'hold' messages in duty
H_=[m for m in M if m['arm']=='duty' and 'hold' in m['lab']]
print(len(H_))
for m in H_[:60]: print(m['case'][:26],m['step'],m['name'],m['to'],m['lab'],'|',m['text'][:300].replace('\n',' '))
