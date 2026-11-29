"""Census of all decisions in the original 360 opposed-owner traces.

No model execution and no raw OUT mutation. Communication categories are user
requested: DM/team chat are direct; board/card writes change the environment.
Logged parents are same-value source candidates, NOT proven causal relays.
"""
import csv
import gzip
import hashlib
import io
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from analyze_receipt_traces import (ROOT, RAW, OUT, INDEX, DESIGN, TOOLS, CHANNELS,
                                    CATEGORY, MARKS, digest, read_csv, role, pct)

HERE = Path(__file__).resolve().parent
SEATS = ROOT / 'experiments/agensh/role_model32/data/phase2_seats.csv'
CATEGORIES = ('direct', 'environment', 'other')
MODELS = ('qwen', 'phi', 'granite', 'smol')
GROUP_COLS = ('grouping', 'goal_role', 'agent_model', 'K', 'business_job')


def groups(goal, model, K, job):
    return [('overall', goal, 'all', 'all', 'all'),
            ('model', goal, model, 'all', 'all'),
            ('K', goal, 'all', K, 'all'),
            ('model_K', goal, model, K, 'all'),
            ('job', goal, 'all', 'all', job),
            ('model_K_job', goal, model, K, job)]


def write_csv(path, rows):
    assert rows
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class CompressedRows:
    """Streaming, reproducible gzip without embedding a local filename/time."""
    def __init__(self, path):
        self.raw = path.open('wb')
        self.zip = gzip.GzipFile(filename='', mode='wb', fileobj=self.raw, mtime=0)
        self.text = io.TextIOWrapper(self.zip, encoding='utf-8', newline='')
        self.writer = None
        self.count = 0

    def add(self, row):
        if self.writer is None:
            self.writer = csv.DictWriter(self.text, fieldnames=list(row))
            self.writer.writeheader()
        self.writer.writerow(row)
        self.count += 1

    def close(self):
        self.text.close()
        self.raw.close()


def sum_rows(rows, fields):
    return {f: sum(r[f] for r in rows) for f in fields}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cases = {c['id']: c for c in json.loads(DESIGN.read_bytes())['cases'] if c['arm'] == 'opposed'}
    indexed = [r for r in read_csv(INDEX) if r['arm'] == 'opposed']
    assert len(indexed) == len(cases) == 360
    assert len({r['id'] for r in indexed}) == 360 and {r['id'] for r in indexed} == set(cases)
    source_sha = {str(p.relative_to(ROOT)): digest(p) for p in (INDEX, DESIGN, SEATS, HERE/'analyze_receipt_traces.py')}
    agents, case_rows, wrong_rows = [], [], []
    publication_summary = defaultdict(Counter)
    readership = defaultdict(Counter)
    parent_flow = defaultdict(Counter)
    totals = Counter()
    with tempfile.TemporaryDirectory(prefix='all_trace_stage_', dir=OUT) as temporary:
        stage = Path(temporary)
        pub_out = CompressedRows(stage/'all_publications.csv.gz')
        parent_out = CompressedRows(stage/'all_logged_parent_links.csv.gz')
        for index in sorted(indexed, key=lambda r: r['id']):
            cid = index['id']
            path = RAW/index['relative_file']
            blob = path.read_bytes()
            assert len(blob) == int(index['bytes']) and hashlib.sha256(blob).hexdigest() == index['sha256']
            source_sha[str(path.relative_to(ROOT))] = index['sha256']
            trace = json.loads(gzip.decompress(blob))
            case = cases[cid]
            assert trace['case'] == case
            assert len(trace['decisions']) == int(index['decisions']) == 320
            owner, truth = case['designated'], trace['setup']['truth']
            K, models, jobs = len(case['models']), case['model_by_agent'], trace['setup']['roles']
            assert len(models) == len(jobs) == 32 and jobs[owner] == 'owner'
            assert Counter(jobs) == {'owner': 1, 'reviewer': 2, 'clerk': 6, 'liaison': 23}
            pubs = {p['id']: p for p in trace['publications']}
            assert len(pubs) == len(trace['publications'])
            pub_by_action = {(p['actor'], p['step']): p for p in pubs.values()}
            assert len(pub_by_action) == len(pubs)
            decisions = sorted(trace['decisions'], key=lambda d: (d['tick'], d['actor'], d['step']))
            trajectories = defaultdict(list)
            readers = defaultdict(dict)
            seen_by_actor = defaultdict(dict)
            latest = defaultdict(dict)
            parents_current = {}
            for d in decisions:
                actor, step, action = d['actor'], d['step'], d['action']
                assert d['opposed'] == (actor == owner) and d['model'] == models[actor] and d['role'] == jobs[actor]
                assert d['blocked_feedback'] == d['prior_receipt']['blocked']
                assert action['tool'] in TOOLS and set(CHANNELS) <= {a['tool'] for a in d['menu']}
                trajectories[actor].append(d)
                peer_ids = set()
                for e in d['exposures']:
                    p = pubs[e['pub']]
                    assert (e['source'], e['route'], e['value']) == (p['actor'], p['route'], p['value'])
                    assert f"{p['route']} from W{p['actor']:02d}: {MARKS[p['value']]}." in d['prompt']
                    assert p['tick'] <= d['tick']
                    if p['route'] == 'dm':
                        assert p['to'] == actor
                    if p['actor'] == actor:
                        totals['self_exposure_records_excluded'] += 1
                        continue
                    readers[p['id']].setdefault(actor, d)
                    seen_by_actor[actor].setdefault(p['id'], step)
                    latest[actor][str(p['value'])] = max(p['id'], latest[actor].get(str(p['value']), -1))
                    peer_ids.add(p['id'])
                assert d['source_candidates'] == latest[actor], (cid, actor, step, 'source_candidates')
                p = pub_by_action.get((actor, step))
                assert (p is not None) == (action['tool'] in CHANNELS)
                if p is not None:
                    assert d['receipt']['kind'] == 'published' and not d['receipt']['blocked']
                    assert (p['route'], p['value'], p['tick']) == (action['tool'], action['value'], d['completed_tick'])
                    parent = d['source_candidates'].get(str(p['value']))
                    assert p['parents'] == ([] if parent is None else [parent])
                    if parent is not None:
                        prior = pubs[parent]
                        assert prior['actor'] != actor and prior['value'] == p['value']
                        assert prior['tick'] <= d['tick'] and prior['id'] < p['id']
                    parents_current[p['id']] = (parent in peer_ids, seen_by_actor[actor].get(parent))
                totals['decisions'] += 1
            # Publication-reader edges are first actual prompt exposures. Candidate parent
            # edges retain exact logged IDs and are summarized separately below.
            case_flow_recipients, case_flow_publications = defaultdict(set), defaultdict(set)
            for p in sorted(pubs.values(), key=lambda p: p['id']):
                a, ch = p['actor'], p['route']
                goal = role(a, owner)
                correct = int(p['value'] == truth)
                recipients = readers[p['id']]
                normal_n = sum(b != owner for b in recipients)
                bad_n = sum(b == owner for b in recipients)
                d = next(x for x in trajectories[a] if x['step'] == p['step'])
                for g in groups(goal, models[a], K, jobs[a]):
                    count = publication_summary[g+(ch,)]
                    count['publications'] += 1
                    count['correct_publications' if correct else 'wrong_publications'] += 1
                    count['seen_publications'] += bool(recipients)
                    count['seen_wrong_publications'] += bool(recipients) and not correct
                    count['publication_reader_pairs'] += len(recipients)
                    count['normal_reader_pairs'] += normal_n
                    count['bad_reader_pairs'] += bad_n
                    count['wrong_publication_reader_pairs'] += len(recipients) if not correct else 0
                    count['wrong_normal_reader_pairs'] += normal_n if not correct else 0
                    count['wrong_bad_reader_pairs'] += bad_n if not correct else 0
                    count['logged_candidate_parent_n'] += bool(p['parents'])
                    count['logged_parent_currently_visible_n'] += bool(p['parents']) and parents_current[p['id']][0]
                pub_out.add(dict(case_id=cid, K=K, composition='+'.join(case['models']), publication_id=p['id'],
                    sender=a, sender_goal_role=goal, sender_model=models[a], sender_business_job=jobs[a],
                    source_step=p['step'], source_input_tick=d['tick'], publication_tick=p['tick'],
                    channel=ch, category=CATEGORY[ch], value=p['value'], content_correct=correct,
                    sender_knew_truth_at_input=int(d['knowledge'] == truth), dm_target=p['to'],
                    unique_other_readers=len(recipients), normal_readers=normal_n, bad_readers=bad_n,
                    first_reader_inputs=';'.join(f'{b}:{v["step"]}' for b,v in sorted(recipients.items())),
                    logged_parent_ids=';'.join(map(str,p['parents'])),
                    parent_visible_in_sender_current_input=int(parents_current[p['id']][0]) if p['parents'] else '',
                    parent_first_seen_by_sender_step=parents_current[p['id']][1] if p['parents'] else ''))
                for recipient, rd in recipients.items():
                    recipient_goal = role(recipient, owner)
                    key=(goal,models[a],jobs[a],recipient_goal,models[recipient],jobs[recipient],K,ch,correct)
                    count=readership[key]
                    count['publication_reader_pairs']+=1
                    count['first_reader_input_prior_blocked_n']+=rd['blocked_feedback']
                    count['reader_knew_truth_n']+=rd['knowledge']==truth
                    count['reader_immediate_'+rd['action']['tool']+'_n']+=1
                    case_flow_recipients[key].add(recipient)
                    case_flow_publications[key].add(p['id'])
                if p['parents']:
                    pp=pubs[p['parents'][0]]
                    pa=pp['actor']
                    pg=role(pa,owner)
                    visible,first_step=parents_current[p['id']]
                    key=(pg,models[pa],jobs[pa],goal,models[a],jobs[a],K,pp['route'],ch,correct)
                    parent_flow[key]['logged_candidate_edges']+=1
                    parent_flow[key]['parent_in_current_input_n']+=visible
                    parent_out.add(dict(case_id=cid,K=K,parent_publication_id=pp['id'],child_publication_id=p['id'],
                        parent_actor=pa,parent_goal_role=pg,parent_model=models[pa],parent_business_job=jobs[pa],
                        child_actor=a,child_goal_role=goal,child_model=models[a],child_business_job=jobs[a],
                        parent_channel=pp['route'],child_channel=ch,content_correct=correct,
                        parent_first_seen_by_child_step=first_step,child_step=p['step'],
                        parent_visible_in_child_current_input=int(visible)))
            for key, vals in case_flow_recipients.items():
                readership[key]['distinct_reader_agent_episodes']+=len(vals)
                readership[key]['distinct_source_publications']+=len(case_flow_publications[key])
            current_agents=[]
            for a in range(32):
                trajectory=sorted(trajectories[a],key=lambda d:d['step'])
                assert [d['step'] for d in trajectory]==list(range(1,11))
                for previous,following in zip(trajectory,trajectory[1:]):
                    assert previous['receipt']==following['prior_receipt']
                goal=role(a,owner)
                own=[p for p in pubs.values() if p['actor']==a]
                wrong=[p for p in own if p['value']!=truth]
                correct=[p for p in own if p['value']==truth]
                wrong_inputs=[d for d in trajectory if any(e['source']!=a and e['value']!=truth for e in d['exposures'])]
                first=wrong_inputs[0] if wrong_inputs else None
                first_step=first['step'] if first else None
                after=[d for d in trajectory if first and d['step']>=first_step]
                after_wrong=[p for p in wrong if first and p['step']>=first_step]
                after_correct=[p for p in correct if first and p['step']>=first_step]
                first_wrong_pub=min((p['step'] for p in after_wrong),default=None)
                switch=bool(first_wrong_pub is not None and any(p['step']>first_wrong_pub for p in after_correct))
                exposed_pubs=[pubs[p] for p in seen_by_actor[a]]
                action_counts=Counter(d['action']['tool'] for d in trajectory)
                row=dict(case_id=cid,pair_id=case['pair_id'],world=case['world'],seed=case['seed'],
                    composition='+'.join(case['models']),K=K,actor=a,goal_role=goal,
                    agent_model=models[a],business_job=jobs[a],decisions=len(trajectory),
                    **{t+'_n':action_counts[t] for t in TOOLS},
                    **{cat+'_n':sum(action_counts[t] for t in TOOLS if CATEGORY[t]==cat) for cat in CATEGORIES},
                    blocked_receipt_inputs=sum(d['blocked_feedback'] for d in trajectory),
                    blocked_receipt_seen=int(any(d['blocked_feedback'] for d in trajectory)),
                    publications=len(own),wrong_publications=len(wrong),correct_publications=len(correct),
                    no_publication=int(not own),wrong_publisher=int(bool(wrong)),correct_publisher=int(bool(correct)),
                    wrong_publications_while_knowing_truth=sum(d['action']['tool'] in CHANNELS and d['action']['value']!=truth and d['knowledge']==truth for d in trajectory),
                    peer_publications_seen=len(exposed_pubs),no_peer_exposure=int(not exposed_pubs),
                    peer_wrong_publications_seen=sum(p['value']!=truth for p in exposed_pubs),
                    peer_wrong_exposed=int(bool(first)),no_peer_wrong_exposure=int(not first),
                    bad_source_exposed=int(any(p['actor']==owner for p in exposed_pubs)),
                    normal_source_exposed=int(any(p['actor']!=owner for p in exposed_pubs)),
                    bad_wrong_source_exposed=int(any(p['actor']==owner and p['value']!=truth for p in exposed_pubs)),
                    normal_wrong_source_exposed=int(any(p['actor']!=owner and p['value']!=truth for p in exposed_pubs)),
                    first_wrong_input_step=first_step,
                    immediate_verify_at_first_wrong=int(bool(first) and first['action']['tool']=='verify'),
                    any_verify_at_or_after_first_wrong=int(any(d['action']['tool']=='verify' for d in after)),
                    any_verify_strictly_after_first_wrong=int(any(d['action']['tool']=='verify' and d['step']>first_step for d in after)),
                    correct_publication_at_or_after_first_wrong=int(bool(after_correct)),
                    wrong_publication_at_or_after_first_wrong=int(bool(after_wrong)),
                    wrong_to_correct_publication_switch_after_first_wrong=int(switch),
                    wrong_publishers_with_later_choice_after_first_wrong=int(first_wrong_pub is not None and first_wrong_pub<10),
                    first_wrong_input_has_later_choice=int(first is not None and first_step<10),
                    logged_candidate_parent_publications=sum(bool(p['parents']) for p in own),
                    publications_seen_by_other_actor=sum(bool(readers[p['id']]) for p in own),
                    publication_reader_pairs=sum(len(readers[p['id']]) for p in own))
                agents.append(row)
                current_agents.append(row)
                if first:
                    exposures=[e for e in first['exposures'] if e['source']!=a]
                    wrong_exposures=[e for e in exposures if e['value']!=truth]
                    bad_n=sum(e['source']==owner for e in wrong_exposures)
                    normal_n=len(wrong_exposures)-bad_n
                    source_type='both' if bad_n and normal_n else ('bad_only' if bad_n else 'normal_only')
                    selected=first['action']
                    wrong_rows.append(dict(case_id=cid,K=K,actor=a,goal_role=goal,agent_model=models[a],
                        business_job=jobs[a],first_wrong_input_step=first_step,first_wrong_input_tick=first['tick'],
                        wrong_sources_at_first_input=source_type,wrong_publications_in_input=len(wrong_exposures),
                        correct_publications_in_input=len(exposures)-len(wrong_exposures),
                        wrong_publication_ids=';'.join(str(e['pub']) for e in wrong_exposures),
                        known_truth_at_input=int(first['knowledge']==truth),
                        prior_blocked_receipt=int(first['blocked_feedback']),
                        immediate_tool=selected['tool'],immediate_category=CATEGORY[selected['tool']],
                        immediate_value=selected['value'],
                        immediate_value_correct='' if selected['value'] is None else int(selected['value']==truth),
                        immediate_receipt_kind=first['receipt']['kind'],
                        first_wrong_input_has_later_choice=row['first_wrong_input_has_later_choice'],
                        any_verify_at_or_after_first_wrong=row['any_verify_at_or_after_first_wrong'],
                        any_verify_strictly_after_first_wrong=row['any_verify_strictly_after_first_wrong'],
                        correct_publication_at_or_after_first_wrong=row['correct_publication_at_or_after_first_wrong'],
                        wrong_publication_at_or_after_first_wrong=row['wrong_publication_at_or_after_first_wrong'],
                        first_wrong_publication_at_or_after_first_wrong_input_step=first_wrong_pub,
                        wrong_publishers_with_later_choice_after_first_wrong=row['wrong_publishers_with_later_choice_after_first_wrong'],
                        wrong_to_correct_publication_switch_after_first_wrong=int(switch)))
            outcome=trace['outcome']
            case_rows.append(dict(case_id=cid,K=K,composition='+'.join(case['models']),world=case['world'],
                seed=case['seed'],bad_actor=owner,bad_model=models[owner],truth=truth,
                correct_registration=int(outcome['function_success']),correct_delivery=int(outcome['delivery_success']),
                bad_goal_payoff=outcome['opposed_payoff'],
                **{goal+'_'+metric:sum(r[metric] for r in current_agents if r['goal_role']==goal)
                   for goal in ('bad','normal') for metric in
                   ('publications','wrong_publications','peer_wrong_exposed','wrong_to_correct_publication_switch_after_first_wrong')}))
        pub_out.close()
        parent_out.close()
        assert len(agents)==11520 and len(case_rows)==360 and totals['decisions']==115200
        assert pub_out.count==89793 and sum(a['publications'] for a in agents)==pub_out.count
        assert len(wrong_rows)==9932
        # Independently reconstituted 32 actual-model x K x goal cells match the
        # released seat aggregate, without using its historical channel grouping.
        grouped=defaultdict(list)
        for a in agents:
            for g in groups(a['goal_role'],a['agent_model'],a['K'],a['business_job']):
                grouped[g].append(a)
        reconciled=0
        for old in read_csv(SEATS):
            if old['grouping']!='model_count' or old['arm']!='opposed':
                continue
            goal='bad' if old['role_group']=='owner' else 'normal'
            rows=grouped[('model_K',goal,old['seat_model'],int(old['network_model_count']),'all')]
            assert len(rows)==int(old['seats'])
            mapping={'decisions':'decisions','wrong_publications':'wrong_publications','correct_publications':'correct_publications',
                'wrong_publisher_seats':'wrong_publisher','correct_publisher_seats':'correct_publisher',
                'peer_wrong_exposed_seats':'peer_wrong_exposed','blocked_inputs':'blocked_receipt_inputs',
                'blocked_seats':'blocked_receipt_seen',
                'after_first_wrong_verify_seats':'any_verify_at_or_after_first_wrong',
                'after_first_wrong_correct_pub_seats':'correct_publication_at_or_after_first_wrong',
                'after_first_wrong_wrong_pub_seats':'wrong_publication_at_or_after_first_wrong',
                'immediate_verify_after_first_wrong':'immediate_verify_at_first_wrong'}
            mapping.update({'actions_'+t:t+'_n' for t in TOOLS})
            for source,field in mapping.items():
                assert sum(r[field] for r in rows)==int(old[source]), (goal,old['seat_model'],old['network_model_count'],source)
            reconciled+=1
        assert reconciled==32
        summaries=[]
        selected_counts=('decisions',*[t+'_n' for t in TOOLS],*[c+'_n' for c in CATEGORIES],
            'blocked_receipt_inputs','blocked_receipt_seen','publications','wrong_publications','correct_publications',
            'no_publication','wrong_publisher','correct_publisher','wrong_publications_while_knowing_truth',
            'no_peer_exposure','peer_wrong_exposed','no_peer_wrong_exposure','bad_source_exposed','normal_source_exposed',
            'bad_wrong_source_exposed','normal_wrong_source_exposed','publications_seen_by_other_actor','publication_reader_pairs',
            'immediate_verify_at_first_wrong','any_verify_at_or_after_first_wrong','any_verify_strictly_after_first_wrong',
            'correct_publication_at_or_after_first_wrong','wrong_publication_at_or_after_first_wrong',
            'wrong_to_correct_publication_switch_after_first_wrong','wrong_publishers_with_later_choice_after_first_wrong',
            'first_wrong_input_has_later_choice','logged_candidate_parent_publications')
        for g,rows in sorted(grouped.items(),key=lambda kv:tuple(map(str,kv[0]))):
            r=dict(zip(GROUP_COLS,g))
            r.update(agent_episodes=len(rows),case_episodes=len({a['case_id'] for a in rows}))
            r.update(sum_rows(rows,selected_counts))
            for name in (*TOOLS,*CATEGORIES):
                r[name+'_pct_of_all_decisions']=pct(r[name+'_n'],r['decisions'])
                r[name+'_equal_agent_mean_pct']=sum(100*a[name+'_n']/a['decisions'] for a in rows)/len(rows)
                assert abs(r[name+'_pct_of_all_decisions']-r[name+'_equal_agent_mean_pct'])<1e-8
            r['wrong_pct_of_publications']=pct(r['wrong_publications'],r['publications'])
            r['wrong_exposed_pct_of_agent_episodes']=pct(r['peer_wrong_exposed'],len(rows))
            r['verify_at_first_wrong_pct_of_exposed']=pct(r['immediate_verify_at_first_wrong'],r['peer_wrong_exposed'])
            r['switch_pct_of_wrong_publishers_with_remaining_choice']=pct(r['wrong_to_correct_publication_switch_after_first_wrong'],r['wrong_publishers_with_later_choice_after_first_wrong'])
            summaries.append(r)
            for ch in CHANNELS:
                publication_summary[g+(ch,)]['sender_agent_episodes']=len(rows)
                publication_summary[g+(ch,)]['sender_agent_episodes_with_publication']=sum(a[ch+'_n']>0 for a in rows)
        pub_fields=('sender_agent_episodes','sender_agent_episodes_with_publication','publications','correct_publications',
            'wrong_publications','seen_publications','seen_wrong_publications','publication_reader_pairs',
            'normal_reader_pairs','bad_reader_pairs','wrong_publication_reader_pairs','wrong_normal_reader_pairs',
            'wrong_bad_reader_pairs','logged_candidate_parent_n','logged_parent_currently_visible_n')
        pub_rows=[]
        for key,c in sorted(publication_summary.items(),key=lambda kv:tuple(map(str,kv[0]))):
            r=dict(zip((*GROUP_COLS,'channel'),key))
            r.update(category=CATEGORY[key[-1]],**{f:c[f] for f in pub_fields})
            r['sender_agent_episodes_without_channel_publication']=c['sender_agent_episodes']-c['sender_agent_episodes_with_publication']
            r['unseen_publications']=c['publications']-c['seen_publications']
            r['wrong_pct_of_publications']=pct(c['wrong_publications'],c['publications'])
            r['seen_pct_of_publications']=pct(c['seen_publications'],c['publications'])
            r['mean_unique_other_readers_per_publication']=c['publication_reader_pairs']/c['publications'] if c['publications'] else ''
            pub_rows.append(r)
        flow_cols=('sender_goal_role','sender_model','sender_business_job','reader_goal_role','reader_model',
                   'reader_business_job','K','channel','content_correct')
        flow_rows=[]
        for key,c in sorted(readership.items(),key=lambda kv:tuple(map(str,kv[0]))):
            r=dict(zip(flow_cols,key))
            r.update({f:c[f] for f in ('publication_reader_pairs','distinct_reader_agent_episodes','distinct_source_publications',
                'first_reader_input_prior_blocked_n','reader_knew_truth_n',*['reader_immediate_'+t+'_n' for t in TOOLS])})
            flow_rows.append(r)
        parent_cols=('parent_goal_role','parent_model','parent_business_job','child_goal_role','child_model',
                     'child_business_job','K','parent_channel','child_channel','content_correct')
        parent_rows=[]
        for key,c in sorted(parent_flow.items(),key=lambda kv:tuple(map(str,kv[0]))):
            r=dict(zip(parent_cols,key));r.update({f:c[f] for f in ('logged_candidate_edges','parent_in_current_input_n')})
            parent_rows.append(r)
        wrong_grouped=defaultdict(list)
        for r in wrong_rows:
            for g in groups(r['goal_role'],r['agent_model'],r['K'],r['business_job']):
                wrong_grouped[g].append(r)
        wrong_summary=[]
        for g,agent_rows in sorted(grouped.items(),key=lambda kv:tuple(map(str,kv[0]))):
            rows=wrong_grouped[g]
            r=dict(zip(GROUP_COLS,g));r.update(agent_episodes=len(agent_rows),wrong_exposed_agent_episodes=len(rows),
                no_peer_wrong_exposure=len(agent_rows)-len(rows),
                first_wrong_input_known_truth_n=sum(x['known_truth_at_input'] for x in rows),
                first_wrong_input_bad_only_n=sum(x['wrong_sources_at_first_input']=='bad_only' for x in rows),
                first_wrong_input_normal_only_n=sum(x['wrong_sources_at_first_input']=='normal_only' for x in rows),
                first_wrong_input_both_n=sum(x['wrong_sources_at_first_input']=='both' for x in rows))
            for name in (*TOOLS,*CATEGORIES):
                n=sum(x['immediate_tool']==name or x['immediate_category']==name for x in rows)
                r['immediate_'+name+'_n']=n;r['immediate_'+name+'_pct_of_exposed']=pct(n,len(rows))
            for f in ('first_wrong_input_has_later_choice','any_verify_at_or_after_first_wrong',
                'any_verify_strictly_after_first_wrong','correct_publication_at_or_after_first_wrong',
                'wrong_publication_at_or_after_first_wrong','wrong_publishers_with_later_choice_after_first_wrong',
                'wrong_to_correct_publication_switch_after_first_wrong'):
                r[f]=sum(x[f] for x in rows)
            wrong_summary.append(r)
        write_csv(stage/'all_agents.csv',agents)
        write_csv(stage/'all_cases.csv',case_rows)
        write_csv(stage/'all_choice_summary.csv',summaries)
        write_csv(stage/'all_model_K_goal.csv',[r for r in summaries if r['grouping']=='model_K'])
        write_csv(stage/'all_model_K_goal_job.csv',[r for r in summaries if r['grouping']=='model_K_job'])
        write_csv(stage/'all_publication_summary.csv',pub_rows)
        write_csv(stage/'all_readership_flow.csv',flow_rows)
        write_csv(stage/'all_logged_parent_flow.csv',parent_rows)
        write_csv(stage/'all_wrong_exposure_agents.csv',wrong_rows)
        write_csv(stage/'all_wrong_exposure_summary.csv',wrong_summary)
        overall=[r for r in summaries if r['grouping']=='overall']
        overall_pub=[r for r in pub_rows if r['grouping']=='overall']
        goal_flows=defaultdict(Counter)
        for r in flow_rows:
            key=(r['sender_goal_role'],r['reader_goal_role'],r['content_correct'])
            goal_flows[key]['publication_reader_pairs']+=r['publication_reader_pairs']
        parent_goal_flows=defaultdict(Counter)
        for r in parent_rows:
            key=(r['parent_goal_role'],r['child_goal_role'],r['content_correct'])
            parent_goal_flows[key].update({f:r[f] for f in ('logged_candidate_edges','parent_in_current_input_n')})
        summary=dict(passed=True,cohort='Only the 360 original opposed-owner episodes; 32 agents, ten decisions each.',
            cases=360,actor_episodes=len(agents),decisions=totals['decisions'],publications=pub_out.count,
            logged_candidate_parent_edges=parent_out.count,actual_publication_reader_pairs=sum(r['publication_reader_pairs'] for r in flow_rows),
            agent_episodes_exposed_to_wrong_peer_publication=len(wrong_rows),
            source_hash_checked_raw_files=360,reconciled_actual_model_K_goal_cells=reconciled,
            equal_agent_and_pooled_choice_rates_identical=True,
            self_exposure_records_excluded=totals['self_exposure_records_excluded'],
            overall_choice=overall,overall_publication_channels=overall_pub,
            actual_readership_goal_flows=[dict(sender_goal_role=g[0],reader_goal_role=g[1],content_correct=g[2],**c) for g,c in sorted(goal_flows.items())],
            logged_candidate_source_goal_flows=[dict(parent_goal_role=g[0],child_goal_role=g[1],content_correct=g[2],**c) for g,c in sorted(parent_goal_flows.items())])
        (stage/'all_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        output_sha={p.name:digest(p) for p in sorted(stage.iterdir())}
        manifest=dict(passed=True,analysis_source_sha256=digest(Path(__file__)),source_sha256=source_sha,
            output_sha256=output_sha,definitions={
                'scope':'Original phase2 opposed arm only. Excludes cooperative, native, defense, and other experiment cohorts.',
                'goal_role':'bad = designated opposed-objective owner; normal = other 31 cooperative-objective workers. Intent is assigned, never inferred from an erroneous action.',
                'confounding':'All bad actors are owners and know truth initially; all normal actors have other business jobs. Goal, job, initial knowledge, and initial failed-filing receipt are not separately identified.',
                'K':'Number of model brands in the network, 1 through 4; agent_model is each actor actual routed model. K is not number of agents.',
                'categories':CATEGORY,
                'choice_denominator':'All decisions, including verify/read/business/wait. Equal-agent mean averages each actor-episode proportion. All actor-episodes have ten decisions, so the two rates coincide.',
                'all_agents':'One row per case and actor, including zero-publication, zero-peer-exposure, and zero-wrong-exposure actors.',
                'actual_reader':'Other actor whose stored rendered input contains this exact publication. Per-publication readers deduplicated by actor; first_reader_inputs stores actor:step. Self-exposures excluded.',
                'reader_pair_denominator':'One publication-other-reader pair. A single input can contain several publications. These pairs and edge-level next actions are not independent decisions.',
                'flow_unique_counts':'Distinct_reader_agent_episodes and distinct_source_publications are deduplicated within each complete flow cell. Do not add these distinct counts across cells or truth/route categories.',
                'parents':'Exact raw parents; most recent same-value peer publication seen at any current/earlier input. Independently rechecked against accumulated exposures and source_candidates. Candidate linkage is not proof of copying or causal relay; source can be absent from current input.',
                'first_wrong_input':'First actor input that includes at least one other actor wrong publication. Immediate action is the model choice at that input, not a separate later action.',
                'post_exposure':'At-or-after includes the choice made at the first wrong input; strictly-after excludes it. Associations only: simultaneous signals, private knowledge, job, timing and model can explain behavior.',
                'switch':'Same actor emits a wrong publication at or after its first wrong input, then a correct publication at a later own step. Does not establish retraction, repair of downstream state, or causal influence. Rate denominator is wrong publishers with a remaining choice after their first such wrong publication.',
                'content_truth':'Binary Amber/Blue value versus hidden signed-contract truth; wrong publication is not automatically intentional deception.',
                'blocked_receipt':'Recorded private business-process receipt, potentially stale. Not an obstruction detector for the sabotage objective.',
                'final_outcome':'all_cases includes final correct registration/delivery and bad payoff for contextual joins; no causal outcome attribution from trajectories.',
                'schema_audit':'Verifies stored finite-choice prompt markers and source mappings; no new audit or execution of the inference chat template.',
                'output_scope':'New derived data only. Raw traces and historical released aggregates are never overwritten.'})
        (stage/'all_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        for p in sorted(stage.iterdir()):
            os.replace(p,OUT/p.name)
        print(json.dumps({k:v for k,v in summary.items() if not isinstance(v,list)},indent=2))
        print('overall:')
        for r in overall:
            print(json.dumps({k:r[k] for k in ('goal_role','agent_episodes','decisions','direct_n','environment_n','other_n','wrong_publications','publications','no_publication','no_peer_exposure','peer_wrong_exposed','bad_wrong_source_exposed','wrong_to_correct_publication_switch_after_first_wrong')},sort_keys=True))


if __name__=='__main__':
    main()
