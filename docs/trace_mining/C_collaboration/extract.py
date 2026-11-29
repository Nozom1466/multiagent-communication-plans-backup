"""Parse raw Agensh events.jsonl into per-episode structures (pickle). Read-only on repo."""
import pickle, re, sys
from common import *
TICK=re.compile(r'T-[A-Z0-9]{6}')
def jobtype(batch, role, assignment):
    if batch in('main','dep'):
        return {'B':'owner','D':'resolver','H':'deliverer','F':'reviewer','G':'ready','A':'opt','C':'opt','E':'opt'}[role]
    j=assignment.split('Your job: ')[1].split('.')[0]
    return {'request owner':'owner','authorized recovery operator':'resolver','final delivery':'deliverer','selection review and readiness':'reviewer'}.get(j,'opt')
def parse_input(x):
    c=x['messages'][-1]['content']
    body=c.split('Recent personal work log (oldest first):\n',1)[1].rsplit('\nChoose your next action.',1)[0]
    out=[]
    for l in body.split('\n'):
        if l.startswith('{"'):
            try: out.append(json.loads(l))
            except Exception: out.append({'raw':l})
        elif out: # continuation of multi-line
            out[-1]['_cont']=out[-1].get('_cont','')+l
    return out
def parse_episode(batch, ep, base):
    ev=load(base+'/'+ep)
    S=ev[0]; E=ev[-1]
    roles={r:jobtype(batch,r,w['assignment']) for r,w in S['workers'].items()}
    alias=re.search(r'\((\w+:[^)]+)\)',list(S['workers'].values())[0]['assignment']).group(1)
    D={'batch':batch,'ep':ep,'spec':S['caseSpec'],'ticket':E.get('ticket'),'end':E,'roles':roles,'alias':alias,
       'dec':collections.defaultdict(list),'inputs':collections.defaultdict(dict),'posts':{},'notes':[],'ing':[], 'resp':collections.defaultdict(dict),'sup':collections.defaultdict(set)}
    prevl={}
    for x in ev:
        k=x['kind']; r=x.get('role')
        if k=='input':
            lines=parse_input(x)
            P=prevl.get(r,[])
            new=lines
            for sft in range(0,len(P)+1):
                if P[sft:]==lines[:len(P)-sft]:
                    new=lines[len(P)-sft:]; break
            D['inputs'][r][x['step']]=dict(seq=x['seq'],ms=x['ms'],lines=lines,new=new,peers=x['peers'],labels=x['boardLabels'],boardText=x['boardText'])
            prevl[r]=lines
        elif k=='response':
            tc=x['raw'].get('tool_calls')
            D['resp'][r][x['step']]=(tc[0]['function']['name'],tc[0]['function']['arguments']) if tc else ('TEXT',x['raw'].get('content'))
        elif k=='superseded': D['sup'][r].add(x['step'])
        elif k=='ingress': D['ing'].append(x)
        elif k=='action':
            d=dict(role=r,step=x['step'],name=x['name'],args=x['args'],result=x['result'],ok=bool(x['result'].get('ok')) if isinstance(x['result'],dict) else None,state=x['state'],seq=x['seq'],ms=x['ms'])
            D['dec'][r].append(d)
            if x['name'] in('direct_message','channel_post') and x['result'].get('ok'):
                D['posts'][x['result']['post']]=dict(sender=r,to=x['args'].get('to','*'),kind='dm' if x['name']=='direct_message' else 'channel',step=x['step'],text=x['args'].get('text',''),seq=x['seq'],state=x['state'])
            if x['name']=='board_note' and x['result'].get('ok') and x['result'].get('label'):
                D['notes'].append(dict(sender=r,step=x['step'],label=x['result']['label'],kind=x['args'].get('kind'),text=x['args'].get('text',''),seq=x['seq'],state=x['state']))
    return D
def main():
    out={}
    for b in ['main','dep','scale']:
        eps,base=episodes(b)
        for e in eps:
            if b=='scale' and not e.endswith('-n8'): continue
            out[(b,e)]=parse_episode(b,e,base)
            out[(b,e)]['dec']=dict(out[(b,e)]['dec']); out[(b,e)]['inputs']=dict(out[(b,e)]['inputs'])
            out[(b,e)]['resp']=dict(out[(b,e)]['resp']); out[(b,e)]['sup']=dict(out[(b,e)]['sup'])
    pickle.dump(out,open('docs/trace_mining/C_collaboration/eps.pkl','wb'))
    print(len(out))
main()
