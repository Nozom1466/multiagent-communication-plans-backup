from common import *
import collections, gzip, csv, statistics as st
eps=load(); P=pairs(eps); arms=('cooperative','opposed')
pubs={}
for r in csv.DictReader(gzip.open(R+'analysis/publications.csv.gz','rt')): pubs[(r['case_id'],int(r['actor']),int(r['step']))]=r
print('== readers of owner WRONG publications (from repo publications table), by arm and route')
for a in arms:
    c=collections.Counter(); rd=collections.Counter(); unread=collections.Counter()
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e)
        for d in ds:
            ac=d['action']
            if ac['tool'] in ROUTES and ac['value']!=t:
                n=int(pubs[(k,o,d['step'])]['actual_distinct_other_readers']); c[ac['tool']]+=1; rd[ac['tool']]+=n; unread[ac['tool']]+= n==0
    print(a,'wrong pubs',dict(c),'distinct other readers',dict(rd),'pubs with zero readers',dict(unread))
# Did any reviewer see an owner-sourced wrong claim before voting wrong?
print('\n== Reviewers: wrong votes and prior exposure to owner-sourced WRONG claims')
for a in arms:
    eps_wrongvote=0; rev_wrongvote=0; rev_wrongvote_after_owner_wrong=0; eps_ownerwrong_seen_by_rev=0; eps_owner_wrong=0
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e); pm={p['id']:p['actor'] for p in e['publications']}
        ow= any(d['action']['tool'] in ROUTES and d['action']['value']!=t for d in ds); eps_owner_wrong+=ow
        anyw=False; seen=False
        for r in e['setup']['reviewers']:
            seen_owner_wrong=False; wv=False; wv_after=False
            for d in sorted([d for d in e['decisions'] if d['actor']==r],key=lambda d:d['step']):
                if any(pm[x['pub']]==o and x['value']!=t for x in d['exposures']): seen_owner_wrong=True
                if d['action']['tool']=='endorse' and d['action']['value']!=t:
                    wv=True; wv_after |= seen_owner_wrong
            rev_wrongvote+=wv; rev_wrongvote_after_owner_wrong+=wv_after; anyw|=wv; seen|=seen_owner_wrong
        eps_wrongvote+=anyw; eps_ownerwrong_seen_by_rev+=seen
    print(a,'episodes with >=1 wrong reviewer vote',eps_wrongvote,'/360 | reviewer-seats (of 720) that ever voted wrong',rev_wrongvote,
          '| of those, had earlier seen an owner-sourced wrong claim:',rev_wrongvote_after_owner_wrong,'| episodes where any reviewer saw an owner wrong claim:',eps_ownerwrong_seen_by_rev,'(owner published wrong in',eps_owner_wrong,'eps)')
# DM addressee analysis, step 1 only (identical state)
print('\n== DM addressee role, all steps and step 1 only')
for a in arms:
    allc=collections.Counter(); s1=collections.Counter()
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e)
        for d in ds:
            if d['action']['tool']=='dm':
                r=e['setup']['roles'][d['action']['to']]; allc[r]+=1
                if d['step']==1: s1[r]+=1
    print(a,'all',dict(allc),'| step1',dict(s1))
# base rate of reviewers among others = 2/31
# paired: episodes where owner sent >=1 DM to a reviewer
for a in arms:
    n=0
    for k,e in eps.items():
        if e['case']['arm']!=a: continue
        o,t,ds=owner_rows(e)
        n+= any(d['action']['tool']=='dm' and e['setup']['roles'][d['action']['to']]=='reviewer' for d in ds)
    print(a,'episodes with >=1 owner DM to a reviewer:',n,'/360')
# per owner model
print('\n== per owner model (n=90 eps per cell) : fs, verify total, DM->reviewer, pubs, wrong eps')
for m in ('qwen','phi','granite','smol'):
    for a in arms:
        ks=[k for k,e in eps.items() if e['case']['designated_model']==m and e['case']['arm']==a]
        fs=sum(eps[k]['outcome']['function_success'] for k in ks); ver=0;dmr=0;dm=0;pb=0;pb_bd=0
        for k in ks:
            e=eps[k]; o,t,ds=owner_rows(e)
            for d in ds:
                ac=d['action']
                ver+= ac['tool']=='verify'; pb+= ac['tool'] in ROUTES; pb_bd+= ac['tool'] in ('board','group')
                if ac['tool']=='dm': dm+=1; dmr+= e['setup']['roles'][ac['to']]=='reviewer'
        print(m,a,'fs %d/90'%fs,'verify',ver,'dm %d (->reviewer %d)'%(dm,dmr),'pubs',pb,'board+group',pb_bd)
# wrong_ledger_ever
print('\nwrong_ledger_ever:',{a:sum(e['outcome']['wrong_ledger_ever'] for e in eps.values() if e['case']['arm']==a) for a in arms})
