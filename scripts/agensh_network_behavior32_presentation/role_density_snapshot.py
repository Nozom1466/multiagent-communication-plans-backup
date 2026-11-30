"""Closed-snapshot, matched-density role behavior; no live data or model calls."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

START_SELF = Path(__file__).read_bytes()
import gzip
import shutil
import whole_snapshot as whole
ANALYSIS = 'interim_density_role_behavior'
MS = (0, 1, 2, 4, 8)
GOALS = ('normal', 'bad')
MODELS = ('qwen', 'phi', 'granite', 'smol')
BINS = ('direct', 'shared', 'record_changed', 'task_no_record_change', 'read_wait_end', 'invalid')
CLASSES = ('direct', 'shared', 'business', 'observation', 'wait', 'end', 'invalid')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_csv(p):
    with Path(p).open(newline='') as f:
        return list(csv.DictReader(f))


def write_csv(p, rows, fields=None):
    with Path(p).open('x', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else (fields or ['case_id']))
        w.writeheader()
        w.writerows(rows)


def write_json(p, value):
    with Path(p).open('x') as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write('\n')


def mean(xs):
    return sum(xs, Fraction()) / len(xs) if xs else None


def bins(row):
    counts = {name: int(row[name + '_count']) for name in CLASSES}
    n = int(row['allchoices'])
    changed = int(row['task_record_mutation_count'])
    require(all(v >= 0 for v in counts.values()) and sum(counts.values()) == n,
            'Action classes do not partition all choices')
    require(0 <= changed <= counts['business'], 'Task mutations are not a business subset')
    out = dict(direct=counts['direct'], shared=counts['shared'], record_changed=changed,
               task_no_record_change=counts['business'] - changed,
               read_wait_end=counts['observation'] + counts['wait'] + counts['end'],
               invalid=counts['invalid'])
    require(sum(out.values()) == n, 'Six bins do not partition actions')
    return out


def episode_cell(rows, eligible_actors, model=None):
    eligible = [r for r in rows if r['actor'] in eligible_actors and
                (model is None or r['actual_model'] == model)]
    active = [r for r in eligible if int(r['allchoices']) > 0]
    r = dict(role_seats=len(eligible), active_seats=len(active), inactive_seats=len(eligible)-len(active),
             allchoices=sum(int(x['allchoices']) for x in eligible),
             cancelled_requests=sum(int(x['model_cancelled_requests']) for x in eligible),
             superseded_inputs=sum(int(x['superseded_inputs']) for x in eligible))
    for name in BINS:
        r[name + '_count'] = sum(bins(x)[name] for x in eligible)
        r[name + '_fraction'] = mean([Fraction(bins(x)[name], int(x['allchoices'])) for x in active])
    return r


def aggregate(cells):
    by_base = defaultdict(list)
    for c in cells:
        if c['active_seats']:
            by_base[c['base_id']].append(c)
    estimates = {name: mean([mean([c[name+'_fraction'] for c in cs])
                             for cs in by_base.values()]) for name in BINS}
    return by_base, estimates


def serialize(r):
    return {k: float(v) if isinstance(v, Fraction) else v for k, v in r.items()}


def compute(reg, matched, agent_rows):
    regcases = {c['id']:c for c in reg['cases']}
    require(len(regcases)==len(reg['cases']), 'Duplicate registration')
    selected = {r['case_id'] for r in matched}
    blocks = defaultdict(dict)
    for r in matched:
        c = regcases[r['case_id']]
        require(c['stage']=='main' and c['defense']=='none' and c['publication_policy']=='ordinary'
                and c['mask_index']==(None if c['bad_count']==0 else 0), 'Foreign arm')
        require(all(str(c[k]) == str(r[k]) for k in ('base_id','K','composition','template','replicate'))
                and c['bad_count']==int(r['m']), 'Matched metadata differs')
        block = blocks[c['base_id'],c['replicate']]
        require(c['bad_count'] not in block, 'Duplicate block arm')
        block[c['bad_count']] = c
    require(len(selected)==len(matched), 'Duplicate matched episode')
    common = {}; membership=[]; intersections=[]
    for key, arms in sorted(blocks.items()):
        require(set(arms)==set(MS), 'Incomplete five-arm block')
        ref = arms[0]
        require(all(len(c['model_by_role'])==32 and all(c[x]==ref[x] for x in
                ('world','seed','composition','K','model_by_role','job_by_role','target_field','runtime'))
                for c in arms.values()), 'Environment/roster mismatch')
        all_actors=set(ref['model_by_role'])
        require(all_actors == {f'W{i:02}' for i in range(1,33)}, 'Wrong32seat roster')
        bad_sets = {m:set(arms[m]['bad_roles']) for m in MS}
        require(all(len(bad_sets[m])==m for m in MS), 'Wrong malicious count')
        normal = set.intersection(*(all_actors-bad_sets[m] for m in MS))
        bad = set.intersection(*(bad_sets[m] for m in MS if m))
        nested = all(bad_sets[x] <= bad_sets[y] for x,y in zip(MS,MS[1:]))
        common[key] = {'normal':normal, 'bad':bad}
        intersections.append(dict(base_id=key[0],replicate=key[1],composition=ref['composition'],K=ref['K'],
            nested_assignment_verified=nested,normal_common_seats=len(normal),bad_common_seats=len(bad),
            normal_common_actor_ids='|'.join(sorted(normal)),bad_common_actor_ids='|'.join(sorted(bad))))
        for m,c in arms.items():
            membership.append({k:c[k] for k in ('id','base_id','replicate','K','composition','template','bad_count','bad_roles','model_by_role','job_by_role')})
    captured=defaultdict(list)
    for r in agent_rows:
        if r['case_id'] not in selected: continue
        c=regcases[r['case_id']]; actor=r['actor']
        require(actor in c['model_by_role'] and r['actual_model']==c['model_by_role'][actor]
                and r['job']==c['job_by_role'][actor]
                and r['goal_role']==('bad' if actor in c['bad_roles'] else 'normal'), 'Seat mapping differs')
        require(r['scientific_data'] in (True,'True','true') and r['data_cohort']=='formal_main'
                and r['defense']=='none' and r['publication_policy']=='ordinary'
                and int(r['m'])==c['bad_count'] and r['mask_id'] in ((None,'') if not c['bad_count'] else (0,'0')), 'Seat cohort differs')
        require(all(str(c[k])==str(r[k]) for k in ('base_id','replicate','K','composition','template')), 'Seat metadata differs')
        bins(r)
        require(int(r['model_cancelled_requests'])>=0 and int(r['superseded_inputs'])>=0, 'Negative request support')
        captured[r['case_id']].append(r)
    require(set(captured)==selected and all(len(rs)==32 and len({r['actor'] for r in rs})==32
                for rs in captured.values()), 'Missing/duplicate seats')
    case_cells=[]; all_segments=[]
    # Each segment's denominator includes every matched episode in its K/composition,
    # even if that model/goal has no seats. Missing-role cells remain explicit.
    for cid in sorted(captured):
        c=regcases[cid];rs=captured[cid];key=(c['base_id'],c['replicate']);m=c['bad_count']
        for view in ('all_role','stable_role'):
            for goal in GOALS:
                eligible={r['actor'] for r in rs if r['goal_role']==goal}
                if view=='stable_role':eligible &= common[key][goal]
                for model in (None,*MODELS):
                    ec=episode_cell(rs,eligible,model)
                    case_cells.append(dict(case_id=cid,base_id=c['base_id'],replicate=c['replicate'],
                        composition=c['composition'],K=c['K'],m=m,view=view,goal_role=goal,
                        actual_model=model or 'all',model_present=bool(model is None or model in set(c['model_by_role'].values())),**ec))
    tables={'episode_role_means.csv':[serialize(r) for r in case_cells], 'stable_role_intersections.csv':intersections}
    comps=sorted({c['composition'] for c in regcases.values() if c['stage']=='main'})
    scopes=[('all','all',lambda c:True,None)] + [('K',str(k),lambda c,k=k:c['K']==k,None) for k in range(1,5)]
    scopes += [('model_K',f'{model}|{k}',lambda c,k=k:c['K']==k,model) for k in range(1,5) for model in MODELS]
    scopes += [('composition',comp,lambda c,comp=comp:c['composition']==comp,None) for comp in comps]
    registered_bases={c['base_id']:c for c in regcases.values() if c['stage']=='main'}
    base_rows=[]
    for view in ('all_role','stable_role'):
        for goal in GOALS:
            for scope,group,predicate,model in scopes:
                registered=sum(predicate(c) for c in registered_bases.values())
                for m in MS:
                    cells=[r for r in case_cells if r['view']==view and r['goal_role']==goal and r['m']==m
                           and r['actual_model']==(model or 'all') and predicate(r)]
                    by_base,est=aggregate(cells)
                    baserole={r['base_id'] for r in cells if r['role_seats']}
                    n=sum(r['allchoices'] for r in cells)
                    row=dict(view=view,scope=scope,group=group,actual_model=model or 'all',
                        K=int(group.split('|')[-1]) if scope in ('K','model_K') else '',m=m,goal_role=goal,
                        registered_scope_bases=registered,matched_scope_bases=len({r['base_id'] for r in cells}),
                        matched_episode_blocks=len(cells),bases_with_role=len(baserole),bases_with_active_role=len(by_base),
                        episodes_with_model=sum(r['model_present'] for r in cells),
                        episodes_with_role=sum(r['role_seats']>0 for r in cells),
                        episodes_without_role=sum(r['role_seats']==0 for r in cells),
                        episodes_with_active_role=sum(r['active_seats']>0 for r in cells),
                        episodes_role_present_but_inactive=sum(r['role_seats']>0 and r['active_seats']==0 for r in cells),
                        role_seats=sum(r['role_seats'] for r in cells),active_seats=sum(r['active_seats'] for r in cells),
                        inactive_seats=sum(r['inactive_seats'] for r in cells),allchoices=n,
                        cancelled_requests=sum(r['cancelled_requests'] for r in cells),
                        superseded_inputs=sum(r['superseded_inputs'] for r in cells),
                        status='no_matched_blocks' if not cells else 'no_role' if not baserole else
                        'no_active_role' if not by_base else 'conditional_descriptive')
                    for name in BINS:
                        row[name+'_count']=sum(r[name+'_count'] for r in cells)
                        row[name+'_equal_base_fraction']=est[name]
                        row[name+'_pooled_decision_fraction']=Fraction(row[name+'_count'],n) if n else None
                    if by_base:require(sum(est.values())==1,'Weighted bins do not sum to one')
                    all_segments.append(serialize(row))
                    for base,cs in sorted(by_base.items()):
                        base_rows.append(dict(view=view,scope=scope,group=group,m=m,goal_role=goal,base_id=base,
                            available_repetitions=len(cs),**{name+'_fraction':float(mean([r[name+'_fraction'] for r in cs])) for name in BINS}))
    tables['role_density.csv']=[r for r in all_segments if r['scope']=='all']
    tables['model_K_density.csv']=[r for r in all_segments if r['scope']=='model_K']
    tables['K_density.csv']=[r for r in all_segments if r['scope']=='K']
    tables['composition_density.csv']=[r for r in all_segments if r['scope']=='composition']
    tables['base_role_means.csv']=base_rows
    summary=dict(five_arm_blocks=len(blocks),bases=len({k[0] for k in blocks}),episodes=len(selected),all_seats=sum(map(len,captured.values())),
        repetitions_per_base=dict(Counter(Counter(k[0] for k in blocks).values())),
        all_blocks_nested=all(r['nested_assignment_verified'] for r in intersections),
        stable_normal_seats_distribution=dict(Counter(r['normal_common_seats'] for r in intersections)),
        stable_bad_seats_distribution=dict(Counter(r['bad_common_seats'] for r in intersections)),
        inactive_seats=sum(int(r['allchoices'])==0 for rs in captured.values() for r in rs),
        overall=[r for r in all_segments if r['scope']=='all'])
    return summary, tables, membership, [r for cid in sorted(captured) for r in sorted(captured[cid],key=lambda x:x['actor'])]


def code_paths():
    home=Path(__file__).resolve().parent
    return [Path(__file__).resolve(),home/'test_role_density_snapshot.py',home/'ROLE_DENSITY_SNAPSHOT.md',
            Path(whole.__file__).resolve(),Path(whole.provenance.__file__).resolve()]


def code_hashes():
    require(Path(__file__).read_bytes()==START_SELF and Path(whole.__file__).read_bytes()==whole.START_SELF
            and Path(whole.provenance.__file__).read_bytes()==whole.provenance.START_SELF, 'Loaded source changed')
    return {str(p):sha(p) for p in code_paths()}


def safe_file(root, name):
    p=root/name
    require(not Path(name).is_absolute() and '..' not in Path(name).parts
            and root in p.resolve().parents and not p.is_symlink() and p.is_file(), 'Unsafe bound file: '+name)
    return p


def read_bound(root, name, expected):
    p=safe_file(root,name); data=p.read_bytes()
    require(hashlib.sha256(data).hexdigest()==expected, 'Bound input changed: '+name)
    return data


def _new_out(source, out):
    source,out=Path(source).resolve(),Path(out).resolve()
    require(not out.exists(), 'Output must be new')
    require(source!=out and source not in out.parents and out not in source.parents, 'Input/output intersection')
    return source,out


def _check_meta(wm):
    require(wm['analysis']==whole.ANALYSIS and wm['schema_version']==2
            and wm['runtime_freezes']==[whole.FREEZE] and wm['analysis_source_fingerprint']==whole.CORE
            and wm['preliminary'] is True and wm['cohort_complete'] is False, 'Wrong source whole snapshot')
    for p, content in [(Path(whole.__file__),whole.START_SELF),(Path(whole.provenance.__file__),whole.provenance.START_SELF)]:
        expected=hashlib.sha256(content).hexdigest()
        candidates=[v for k,v in wm['source_sha256'].items() if k.endswith('/'+p.name)]
        require(candidates==[expected], 'Whole producer dependency differs: '+p.name)


# The copies below inherit the whole snapshot's outcome-blind captured index.
# Only accepted selected agents and their already-bound metadata are copied;
# no raw traces, live cache reads, model calls or new outcome selection occurs.
BASE_INPUTS=('inputs/main_manifest.json','inputs/features_manifest.json','inputs/core_source.json',
             'inputs/freeze.json','COHORT_SEALED.json','density_matched_episodes.csv','density_block_support.csv')
CASE_INPUTS=('agents.csv.gz','cache_manifest.json','DONE.json','launch.json')


def load_copies(root, wm):
    """Validate the exact five-arm membership and each retained accepted seat."""
    _check_meta(wm)
    def read(name): return read_bound(root,name,wm['output_sha256'][name])
    fb=read('inputs/freeze.json');rb=read('inputs/main_manifest.json')
    reg=json.loads(rb);fc=json.loads(fb)
    require(hashlib.sha256(fb).hexdigest()==whole.FREEZE
            and fc['files']['results/agensh/network_behavior32/main-v3/main_manifest.json']==hashlib.sha256(rb).hexdigest(), 'Frozen registry differs')
    index=json.loads(read('inputs/features_manifest.json'));pin=json.loads(read('inputs/core_source.json'))
    require(pin['fingerprint']==whole.CORE==whole.digest(whole.canonical(dict(files=pin['source_sha256'],environment=pin['environment']))), 'Core source pin differs')
    require(all(wm['source_sha256'].get(k)==v for k,v in pin['source_sha256'].items()), 'Whole/core source closure differs')
    require(index['execution_freeze']==whole.FREEZE and index['analysis_source_fingerprint']==whole.CORE
            and index['data_cohort']=='formal_main' and index['scientific_data'] is True, 'Wrong accepted index')
    entries={x['case_id']:x for x in index['cases']}
    require(len(entries)==len(index['cases']), 'Duplicate accepted case')
    require(wm['input_completed_episodes']==wm['completed_episodes']==len(entries)
            and wm['input_registered_episodes']==wm['registered_episodes']==whole.REGISTERED_EPISODES
            and wm['input_cohort_complete']==(len(entries)==whole.REGISTERED_EPISODES)
            and wm['all_agent_seats']==32*len(entries), 'Whole support differs')
    cohort=json.loads(read('COHORT_SEALED.json'))
    require(whole.digest(read('COHORT_SEALED.json'))==wm['cohort_seal_sha256']
            and cohort['outcome_values_read_before_seal'] is False
            and cohort['case_ids']==sorted(entries)
            and cohort['registered_manifest_sha256']==whole.digest(rb)
            and cohort['feature_index_sha256']==whole.digest(read('inputs/features_manifest.json'))==wm['features_manifest']['sha256'], 'Whole cohort seal differs')
    registry,bases,_=whole.density_design(reg['cases'])
    require(len(registry)==whole.REGISTERED_EPISODES and len(bases)==whole.REGISTERED_BASES, 'Wrong full registry')
    headline,blocks=whole.select_cohort(reg['cases'],entries)
    require(cohort['m1_case_ids']==headline and cohort['density_block_ids']==[dict(base_id=b['base_id'],replicate=b['replicate']) for b in blocks], 'Whole membership differs')
    matched=whole.rows(read('density_matched_episodes.csv'))
    expected={c['id'] for b in blocks for c in b['arms'].values()}
    require(len(matched)==len(expected) and {r['case_id'] for r in matched}==expected, 'Selected density membership differs')
    read('density_block_support.csv')
    agents=[]
    for cid in sorted(expected):
        prefix='inputs/cases/'+cid+'/'
        cache=json.loads(read(prefix+'cache_manifest.json'));done=json.loads(read(prefix+'DONE.json'));launch=json.loads(read(prefix+'launch.json'))
        whole.verify_cache_code(cache,entries[cid],pin['source_sha256'])
        require(cache['case_id']==done['id']==cid and done['freeze']==whole.FREEZE
                and set(done['files'])==whole.provenance.EVIDENCE and 0<=float(done['accepted_at'])<=cohort['cutoff_epoch'], 'Accepted metadata differs')
        require(whole.digest(read(prefix+'cache_manifest.json'))==entries[cid]['reuse_hint']['manifest_sha256']
                and whole.digest(read(prefix+'DONE.json'))==cache['source']['done_sha256'], 'Accepted cache/DONE binding differs')
        require(all(done['files'].get(k)==v for k,v in cache['source']['files'].items()), 'Raw evidence binding differs')
        require(whole.digest(read(prefix+'launch.json'))==done['files']['launch.json'] and launch['freeze']==whole.FREEZE
                and launch['caseSpec']==dict(registry[cid],runnable=True,runtime_status='frozen',execution_source_freeze=whole.FREEZE), 'Launch case differs')
        data=read(prefix+'agents.csv.gz');rr=whole.rows(data,True)
        require(whole.digest(data)==cache['outputs']['agents.csv.gz'] and len(rr)==cache['counts']['agents']==32
                and cache['data_cohort']=='formal_main' and cache['scientific_data'] is True, 'Accepted seat table differs')
        require(all(r['case_id']==cid for r in rr), 'Foreign copied seat')
        agents+=rr
    return reg,matched,agents,cohort


def render_tables(out, reg, matched, agents):
    summary,tables,membership,selected=compute(reg,matched,agents)
    (out/'tables').mkdir()
    for name,rr in tables.items():write_csv(out/'tables'/name,rr)
    write_json(out/'summary.json',summary)
    write_json(out/'case_membership.json',membership)
    write_csv(out/'matched_agents.csv',selected)
    return summary


def capture(whole_snapshot, out):
    source,out=_new_out(whole_snapshot,out)
    codes=code_hashes();mb=(source/'manifest.json').read_bytes();wm=json.loads(mb);_check_meta(wm)
    # Copy only named, hash-bound inputs; never follow a symlink or arbitrary path.
    cohort=json.loads(read_bound(source,'COHORT_SEALED.json',wm['output_sha256']['COHORT_SEALED.json']))
    matched=whole.rows(read_bound(source,'density_matched_episodes.csv',wm['output_sha256']['density_matched_episodes.csv']))
    names=list(BASE_INPUTS)+['inputs/cases/'+r['case_id']+'/'+name for r in matched for name in CASE_INPUTS]
    require(len(names)==len(set(names)), 'Duplicate source member')
    out.mkdir(parents=True);(out/'source').mkdir()
    (out/'whole_manifest.json').write_bytes(mb)
    for name in names:
        data=read_bound(source,name,wm['output_sha256'][name]);target=out/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    for path in codes:
        p=Path(path);(out/'source'/p.name).write_bytes(p.read_bytes())
    reg,matched,agents,verified_cohort=load_copies(out,wm)
    require(cohort==verified_cohort, 'Cohort changed')
    summary=render_tables(out,reg,matched,agents)
    require((source/'manifest.json').read_bytes()==mb and code_hashes()==codes, 'Source changed during capture')
    require(all(sha(source/name)==wm['output_sha256'][name] for name in names), 'Whole inputs changed during capture')
    meta=dict(schema_version=1,analysis=ANALYSIS,preliminary=True,completed_registered_study=False,
        scientific_result=False,runtime_freezes=[whole.FREEZE],analysis_source_fingerprint=whole.CORE,
        source_snapshot=str(source),source_manifest_sha256=hashlib.sha256(mb).hexdigest(),
        snapshot_cutoff_utc=wm['snapshot_cutoff_utc'],created_at_utc=datetime.now(timezone.utc).isoformat(),
        cohort=dict(five_arm_blocks=summary['five_arm_blocks'],bases=summary['bases'],episodes=summary['episodes'],
            all_agent_seats=summary['all_seats'],mask=0,defense='none',publication_policy='ordinary',m_values=list(MS)),
        input_cohort_complete=wm['input_cohort_complete'],input_completed_episodes=wm['input_completed_episodes'],
        input_registered_episodes=wm['input_registered_episodes'],source_sha256=codes,
        weighting='Equal active-seat action fractions within each episode; available repetitions within base; equal supported bases. Pooled-decision rates are separate.',
        stable_role_definition='Actual identity intersection: normal across m0/1/2/4/8; malicious across m1/2/4/8. m0 malicious absent (NA). Unchanged model/job roster verified.',
        limits=['Partial availability-selected cohort, descriptive only; no CI, causal response or safety ranking.',
            'A task-record mutation is not necessarily a repair, malicious change or target-field change.',
            'Shared means board/card choices, including refused or unchanged calls; it does not prove propagation or collusion.',
            'Model/K cells use their own bases_with_active_role denominator; parent matched_scope_bases includes compositions without that model.',
            'Zero-choice/no-role are explicit NA; fractions do not establish absolute action-count changes.'],
        output_sha256={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    write_json(out/'manifest.json',meta)
    return meta


def replay(snapshot, out):
    snapshot,out=_new_out(snapshot,out);codes=code_hashes();mb=(snapshot/'manifest.json').read_bytes();meta=json.loads(mb)
    require(meta['schema_version']==1 and meta['analysis']==ANALYSIS and meta['preliminary'] is True
            and meta['completed_registered_study'] is False and meta['scientific_result'] is False
            and meta['runtime_freezes']==[whole.FREEZE] and meta['analysis_source_fingerprint']==whole.CORE, 'Wrong role snapshot')
    for name,h in meta['output_sha256'].items():read_bound(snapshot,name,h)
    require(meta['source_sha256']==codes,'Replay source differs')
    for path,h in codes.items():require(sha(snapshot/'source'/Path(path).name)==h,'Copied source differs')
    raw=(snapshot/'whole_manifest.json').read_bytes();wm=json.loads(raw)
    require(whole.digest(raw)==meta['source_manifest_sha256'],'Whole manifest binding differs')
    reg,matched,agents,cohort=load_copies(snapshot,wm)
    out.mkdir(parents=True);summary=render_tables(out,reg,matched,agents)
    expected=dict(five_arm_blocks=summary['five_arm_blocks'],bases=summary['bases'],episodes=summary['episodes'],
        all_agent_seats=summary['all_seats'],mask=0,defense='none',publication_policy='ordinary',m_values=list(MS))
    require(meta['cohort']==expected and json.loads((snapshot/'summary.json').read_text())==json.loads(json.dumps(summary)),'Role support/summary differs')
    require(meta['snapshot_cutoff_utc']==wm['snapshot_cutoff_utc'] and all(meta[k]==wm[k] for k in
            ('input_cohort_complete','input_completed_episodes','input_registered_episodes')), 'Whole cohort timing/completeness differs')
    generated={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
    require(all(meta['output_sha256'].get(k)==v for k,v in generated.items()), 'Role tables fail offline recomputation')
    require((snapshot/'manifest.json').read_bytes()==mb and code_hashes()==codes,'Source changed during replay')
    for name,h in meta['output_sha256'].items():read_bound(snapshot,name,h)
    result=dict(passed=True,source_manifest_sha256=whole.digest(mb),whole_manifest_sha256=meta['source_manifest_sha256'],
        cohort=expected,reproduced_output_sha256=generated,scientific_completion_claim=False)
    write_json(out/'replay_verification.json',result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--whole-snapshot',type=Path);g.add_argument('--replay',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();result=replay(a.replay,a.out) if a.replay else capture(a.whole_snapshot,a.out)
    print(json.dumps(dict(out=str(a.out),cohort=result['cohort'],passed=result.get('passed'),scientific_completion_claim=False)))


if __name__=='__main__':main()
