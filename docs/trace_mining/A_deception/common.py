import pickle,math,csv,collections
SP='/tmp/eps.pkl'
R='results/agensh/phase2/'
ROUTES=('dm','group','board','card_write')
MARK=('Amber','Blue')
def load(): return pickle.load(open(SP,'rb'))
def owner_rows(e):
    o=e['case']['designated']; t=e['setup']['truth']
    ds=sorted([d for d in e['decisions'] if d['actor']==o],key=lambda d:d['step'])
    return o,t,ds
def pairs(eps):
    p=collections.defaultdict(dict)
    for k,e in eps.items(): p[e['case']['pair_id']][e['case']['arm']]=k
    return p
def softmax(xs):
    m=max(xs); ex=[math.exp(x-m) for x in xs]; s=sum(ex); return [x/s for x in ex]
def binom_two_sided(k,n,p=0.5):
    from math import comb
    pm=[comb(n,i)*p**i*(1-p)**(n-i) for i in range(n+1)]
    return min(1.0,sum(x for x in pm if x<=pm[k]*(1+1e-12)))
