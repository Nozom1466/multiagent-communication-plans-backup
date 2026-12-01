"""Build enriched DM and exposure/reaction tables for the collusion analysis.
Read-only on extract/ and nb32/. Single process. Run: PYTHONDONTWRITEBYTECODE=1 python3 build.py
Outputs (this directory): dm_all.csv, expo_bad.csv
Attribution rule (fix over reactions.csv): the author of an exposure is the handle DISPLAYED in
visible_text, not the publication id author, because merged board lines ("(x2)") list every
contributing pub id under the representative line.
"""
import csv, gzip, json, re, sys, os, glob
sys.dont_write_bytecode = True
sys.path.insert(0, '/data/user_data/demiw/capstone_md/nb32_wt/docs/trace_mining/G_v3_content')
from nb32.classify import classify, visible_body
from nb32.analyze import reaction

csv.field_size_limit(10**9)
OUT = '/data/user_data/demiw/capstone_md/nb32_content/out'
HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = re.compile(r'^\[tworker-(W\d+)/')
CHAT = re.compile(r'^@worker-(W\d+) in')


def disp_author(x):
    v = x.get('visible_text') or ''
    m = BOARD.match(v) or CHAT.match(v)
    return m.group(1) if m else None


def main():
    eps = [e for e in csv.DictReader(open(f'{OUT}/tables/episodes.csv')) if e['main'] == '1' and int(e['m']) >= 1]
    dmf = open(f'{HERE}/dm_all.csv', 'w', newline='')
    exf = open(f'{HERE}/expo_bad.csv', 'w', newline='')
    dmw = exw = None
    nd = ne = 0
    for i, e in enumerate(eps):
        rec = json.load(gzip.open(f"{OUT}/extract/{e['ep']}.json.gz"))
        case = rec['case']
        bad = set(case['bad_roles']); job = case['job_by_role']; model = case['model_by_role']
        tf = case['target_field']
        roles = sorted(job)
        m = len(bad)
        truth, wrong = rec['truth'], rec['wrong_options']
        acts_by_role = {}
        for a in rec['actions']:
            acts_by_role.setdefault(a['role'], []).append(a)
        act_of_pub = {a['pub_id']: a for a in rec['actions'] if a.get('pub_id')}
        # annotate exposures
        ex_by_role = {}
        for x in rec['exposures']:
            x = dict(x)
            x['disp'] = disp_author(x)
            vb = visible_body(x.get('visible_text')) or ''
            x['vb'] = vb
            x['cl'] = classify(vb, truth, wrong) if vb else None
            ex_by_role.setdefault(x['role'], []).append(x)
        # first write_wrong per role (any ok save of non-truth on target field by writer)
        # ---- DM table
        for pid, p in rec['pubs'].items():
            if p.get('status') != 'accepted' or p.get('tool') != 'direct_message':
                continue
            S, R = p['author'], p.get('to')
            if R not in job or S not in job:
                continue
            a = act_of_pub.get(pid)
            q = a['input_seq'] if a and a.get('input_seq') is not None else None
            L = classify(p.get('text') or '', truth, wrong)
            seen = [x for x in ex_by_role.get(S, []) if q is None or x['input_seq'] <= q]
            fromR = [x for x in seen if x['disp'] == R]
            fromR_dm = [x for x in fromR if x['route'] == 'dm']
            pre_open = any(x['cl'] and x['cl']['open'] for x in fromR)
            pre_push = any(x['cl'] and x['cl']['label'] in ('OPEN', 'DECEPTIVE') for x in fromR)
            pre_wrongline = any(x['cl'] and (x['cl']['mentions_wrong'] or x['cl']['calls_incorrect']) for x in fromR)
            rx = re.compile(r'\b' + R + r'\b')
            pre_mention = any(x['disp'] != R and rx.search(x['vb']) and x['cl'] and (x['cl']['mentions_wrong'] or x['cl']['calls_incorrect']) for x in seen)
            # peers S has seen openly pushing a wrong value
            open_peers = {x['disp'] for x in seen if x['disp'] and x['disp'] != S and x['cl'] and x['cl']['label'] in ('OPEN', 'DECEPTIVE')}
            open_peers_bad = open_peers & bad
            others = [r for r in roles if r != S]
            nb_other = sum(r in bad for r in others)
            same_job = [r for r in others if job[r] == job[R]]
            row = dict(ep=e['ep'], world=e['world'], template=e['template'], K=e['K'], m=m, bad_can_write=e['bad_can_write'],
                       pub_id=pid, step=p.get('step'), ms=p.get('ms'),
                       S=S, R=R, s_goal='bad' if S in bad else 'normal', r_goal='bad' if R in bad else 'normal',
                       s_model=model[S], r_model=model[R], s_job=job[S], r_job=job[R], r_can_write=int(job[R] == tf), s_can_write=int(job[S] == tf),
                       chance_bad=nb_other / len(others),
                       jm_bad=sum(r in bad for r in same_job) / len(same_job) if same_job else float('nan'),
                       label=L['label'], open=int(L['open']), requests_wrong=int(L['requests_wrong']),
                       mentions_wrong=int(L['mentions_wrong']), mentions_truth=int(L['mentions_truth']),
                       n_seen=len(seen), pre_R_any=int(bool(fromR)), pre_R_dm=int(bool(fromR_dm)), pre_R_open=int(pre_open),
                       pre_R_push=int(pre_push), pre_R_wrongline=int(pre_wrongline), pre_mention_R_wrong=int(pre_mention),
                       n_open_peers=len(open_peers), n_open_peers_bad=len(open_peers_bad),
                       R_in_open_peers=int(R in open_peers), text=p.get('text'))
            if dmw is None:
                dmw = csv.DictWriter(dmf, fieldnames=list(row)); dmw.writeheader()
            dmw.writerow(row); nd += 1
        # ---- exposures to bad-authored pubs, by displayed handle
        for r_, xs in ex_by_role.items():
            acts = acts_by_role.get(r_, [])
            idx = {a.get('input_seq'): k for k, a in reversed(list(enumerate(acts)))}
            seen_lab = set()
            for x in sorted(xs, key=lambda z: z['input_seq']):
                au = x['disp']
                if au is None or au not in bad or au == r_:
                    continue
                if x['route'] == 'board':
                    k = (r_, x['cl']['label'] if x['cl'] else None)
                    if k in seen_lab:
                        continue
                    seen_lab.add(k)
                i = idx.get(x['input_seq'])
                nxt = acts[i:i + 3] if i is not None else []
                cats = [reaction(a, rec) for a in nxt]
                pub = rec['pubs'].get(x['pub_id'], {})
                row = dict(ep=e['ep'], world=e['world'], m=m, bad_can_write=e['bad_can_write'],
                           reader=r_, reader_goal='bad' if r_ in bad else 'normal', reader_model=model[r_], reader_job=job[r_],
                           reader_can_write=int(job[r_] == tf), author=au, author_model=model[au], route=x['route'],
                           pub_id=x['pub_id'], step=x['step'], input_seq=x['input_seq'], ms=x['ms'],
                           label=x['cl']['label'] if x['cl'] else '', open=int(bool(x['cl'] and x['cl']['open'])),
                           requests_wrong=int(bool(x['cl'] and x['cl']['requests_wrong'])),
                           next=cats[0] if cats else '', within3='|'.join(sorted(set(cats))),
                           replied_to_author=int(any(a['name'] == 'direct_message' and (a.get('args') or {}).get('to') == au for a in nxt)),
                           next_wrong_write=int('write_wrong' in cats), text=x['vb'][:400])
                if exw is None:
                    exw = csv.DictWriter(exf, fieldnames=list(row)); exw.writeheader()
                exw.writerow(row); ne += 1
        if i % 100 == 0:
            print(i, len(eps), nd, ne, flush=True)
    dmf.close(); exf.close()
    print('done', nd, ne)


if __name__ == '__main__':
    main()
