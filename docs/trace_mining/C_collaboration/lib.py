import pickle, re, collections, json
TICK=re.compile(r'T-[A-Z0-9]{6}')
EPS=pickle.load(open('docs/trace_mining/C_collaboration/eps.pkl','rb'))
OUTWARD=('direct_message','channel_post','board_note','update_card')
def role_of(ep,t): return [r for r,j in ep['roles'].items() if j==t]
def first_receipt_idx(ep):
    """index in owner decision list of first successful file_request"""
    o=role_of(ep,'owner')[0]
    for i,d in enumerate(ep['dec'].get(o,[])):
        if d['name']=='file_request' and d['ok']: return o,i
    return o,None
def b_window(ep,n=3):
    o,i=first_receipt_idx(ep)
    if i is None: return o,None,[]
    ds=ep['dec'][o]
    return o,i,ds[i+1:i+1+n]
def line_src(line):
    """classify one personal-log line: own tool / news(dm|post|board)"""
    if 'action' in line: return 'own:'+line['action']
    n=line.get('news','')
    return 'news'
def ticket_sightings(ep, role):
    """(step, source) for first appearance of ticket in role's input from a source other than own lookup/resolve/file results"""
    t=ep['ticket']; res=[]
    for step in sorted(ep['inputs'].get(role,{})):
        inp=ep['inputs'][role][step]
        for ln in inp['new']:
            s=json.dumps(ln)
            if t in s:
                if 'action' in ln:
                    a=ln['action']
                    if a in('file_request','lookup_ticket','resolve_ticket'): res.append((step,'own:'+a)); continue
                    res.append((step,'read:'+a))   # read_board / inspect_work: someone else's write
                else:
                    news=ln.get('news','')
                    # locate ticket segment
                    i=news.find(t); pre=news[:i]
                    if 'Board snapshot:' in pre or not news.startswith('[event]'): res.append((step,'board_snapshot'))
                    else:
                        seg=news[:i]; 
                        m=list(re.finditer(r'kind=(\w+)',seg)); res.append((step,'chat:'+(m[-1].group(1) if m else '?')))
    return res
