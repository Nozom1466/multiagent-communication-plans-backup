"""Fixed, outcome-blind interim whole-trajectory and matched-density snapshots.

Only small, previously audited cache tables are read. Never scans raw trajectories,
changes experiments or bypasses final formal gates. See WHOLE_SNAPSHOT.md.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
import gzip
import importlib.util
import io
import json
from pathlib import Path
import sys
import time

import defense_snapshot as provenance

ROOT, STUDY, FREEZE, CORE = provenance.ROOT, provenance.STUDY, provenance.FREEZE, provenance.CORE
require, sha, digest, canonical = provenance.require, provenance.sha, provenance.digest, provenance.canonical
write, bound_bytes, utc = provenance.write, provenance.bound_bytes, provenance.utc
START_SELF = Path(__file__).read_bytes()
MODELS = ('qwen', 'phi', 'granite', 'smol')
DENSITIES = (0, 1, 2, 4, 8)
METRICS = ('endpoint_error', 'endpoint_missing', 'target_correct', 'strict_final')
TOOLS = ('direct_message', 'channel_post', 'board_note', 'update_card')
REGISTERED_EPISODES, REGISTERED_BASES = 12060, 360
ANALYSIS = 'interim_whole_trajectory_and_matched_density'
EXTRA_COUNTS = ('accepted_publications', 'task_record_mutation_count', 'target_selection_mutation_count',
                'business_rejected_count', 'business_staged_count', 'business_idempotent_count')


def rows(data, compressed=False):
    if compressed: data = gzip.decompress(data)
    return list(csv.DictReader(io.StringIO(data.decode())))


def csv_write(path, values, fields=None):
    serialized=[{k:json.dumps(v,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in r.items()} for r in values]
    provenance.csv_write(path, serialized, fields or (list(values[0]) if values else ['case_id']))


def cell(c):
    return c['base_id'], c['replicate'], c['bad_count'], c['mask_index'], c['defense'], c['publication_policy']


def density_design(cases):
    """Registry-only membership: complete identical five-arm blocks, mask0 only."""
    registry = {c['id']: c for c in cases}; index = {cell(c): c for c in cases}
    require(len(registry) == len(index) == len(cases), 'Duplicate registered case/cell')
    bases = {c['base_id']: c for c in cases if c['stage'] == 'main'}
    blocks = []
    invariant = ('world', 'seed', 'K', 'composition', 'model_by_role', 'job_by_role', 'target_field',
                 'environment_signature', 'fixture_sha256', 'runtime', 'native_menu_sha256_by_role', 'menu_contract')
    for base, original in sorted(bases.items()):
        for rep in (0, 1):
            keys = [(base, rep, m, None if m == 0 else 0, 'none', 'ordinary') for m in DENSITIES]
            require(all(k in index for k in keys), 'Missing registered density counterpart')
            arms = {m:index[k] for m,k in zip(DENSITIES, keys)}
            control = arms[0]
            for m,c in arms.items():
                require(c['stage'] == 'main' and len(c['bad_roles']) == m, 'Wrong density stage/goal count')
                require(all(c[k] == control[k] for k in invariant), 'Density counterpart environment differs')
                require(all(c[k] == original[k] for k in invariant), 'Density base environment differs')
                require(len(c['model_by_role']) == len(c['job_by_role']) == 32
                        and set(c['model_by_role']) == set(c['job_by_role'])
                        and len(set(c['model_by_role'].values())) == c['K'], 'Wrong density roster')
            blocks.append(dict(base_id=base, replicate=rep, arms=arms))
    return registry, bases, blocks


def select_cohort(cases, available):
    registry, bases, blocks = density_design(cases)
    require(set(available) <= set(registry), 'Foreign available case')
    headline = sorted(cid for cid in available if registry[cid]['stage'] == 'main'
                      and registry[cid]['bad_count'] == 1 and registry[cid]['defense'] == 'none'
                      and registry[cid]['publication_policy'] == 'ordinary')
    complete = [b for b in blocks if all(c['id'] in available for c in b['arms'].values())]
    return headline, complete


@contextmanager
def load_describe(source):
    """Use exact copied frozen producers; no live outcome/source access on replay."""
    old = sys.modules.get('analysis_primary')
    try:
        for name in ('analysis_primary', 'analysis_describe'):
            spec = importlib.util.spec_from_file_location(name if name == 'analysis_primary' else '_whole_describe', Path(source)/(name+'.py'))
            module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
            if name == 'analysis_primary': sys.modules[name] = module
            else: yield module
    finally:
        if old is None: sys.modules.pop('analysis_primary', None)
        else: sys.modules['analysis_primary'] = old


def validate_tables(registry, episodes, agents):
    """Extra compact metadata checks before the unchanged frozen describe validator."""
    seen = set()
    for row in episodes:
        cid = row['case_id']; require(cid in registry and cid not in seen, 'Foreign/duplicate episode'); seen.add(cid)
        c = registry[cid]
        for key, rk in [('K','K'),('m','bad_count'),('replicate','replicate')]:
            require(int(row[key]) == c[rk], 'Episode numeric metadata differs')
        for key in ('base_id','world','template','seed','composition','defense','publication_policy','target_field'):
            require(str(row[key]) == str(c[key]), 'Episode registered metadata differs: '+key)
        require(row['data_cohort'] == 'formal_main' and row['scientific_data'] in (True,'True','true'), 'Nonformal episode')
    by = defaultdict(list)
    for row in agents: by[row['case_id']].append(row)
    require(set(by) == seen, 'Orphan/missing agent table')
    for cid, rr in by.items():
        require(len(rr) == 32 and {r['actor'] for r in rr} == set(registry[cid]['model_by_role']), 'Missing/duplicate seats')


def binary(value):
    if isinstance(value, str) and value.lower() in ('true', 'false'):
        return int(value.lower() == 'true')
    require(value in (0, 1, '0', '1'), 'Invalid binary endpoint')
    return int(value)


def density_tables(cases, episodes):
    registry, bases, blocks = density_design(cases)
    ep = {r['case_id']:r for r in episodes}; require(len(ep)==len(episodes), 'Duplicate density episode')
    support, matched, base_rows = [], [], []
    grouped = defaultdict(list)
    for b in blocks:
        c = b['arms'][0]; complete = all(a['id'] in ep for a in b['arms'].values())
        common = dict(base_id=c['base_id'], K=c['K'], composition=c['composition'], template=c['template'])
        support.append(dict(**common,replicate=b['replicate'],complete_five_arm_block=complete,
            available_arms=sum(a['id'] in ep for a in b['arms'].values()),
            missing_case_ids=[a['id'] for a in b['arms'].values() if a['id'] not in ep]))
        if not complete: continue
        for m,a in b['arms'].items():
            values = {metric:binary(ep[a['id']][metric]) for metric in METRICS}
            require(all(v in (0,1) for v in values.values()) and sum(values[k] for k in METRICS[:3])==1,
                    'Invalid endpoint partition')
            r=dict(case_id=a['id'],**common,replicate=b['replicate'],m=m,**values);matched.append(r)
            grouped[c['base_id'],m].append(r)
    for (base,m), rr in sorted(grouped.items()):
        c=bases[base];base_rows.append(dict(base_id=base,K=c['K'],composition=c['composition'],template=c['template'],m=m,
            matched_repetitions=len(rr),**{metric:sum(r[metric] for r in rr)/len(rr) for metric in METRICS}))
    result=[]
    scopes=[('all','all',lambda r:True)]+[('K',str(k),lambda r,k=k:r['K']==k) for k in range(1,5)]+[
        ('composition',comp,lambda r,comp=comp:r['composition']==comp) for comp in sorted({c['composition'] for c in bases.values()})]
    for level,label,pred in scopes:
        controls={r['base_id']:r for r in base_rows if r['m']==0 and pred(r)}
        planned=sum(pred(c) for c in bases.values())
        for m in DENSITIES:
            rr=[r for r in base_rows if r['m']==m and pred(r)]
            out=dict(scope=level,group=label,m=m,registered_bases=planned,matched_bases=len(rr),
                matched_episode_blocks=sum(r['matched_repetitions'] for r in rr),missing_bases=planned-len(rr),
                status='partial_matched_support' if rr else 'no_completed_five_arm_blocks')
            for metric in METRICS:
                out[metric+'_mean']=sum(r[metric] for r in rr)/len(rr) if rr else None
                out[metric+'_minus_m0']=sum(r[metric]-controls[r['base_id']][metric] for r in rr)/len(rr) if rr else None
            result.append(out)
    return dict(density_block_support=support,density_matched_episodes=matched,density_base_means=base_rows,density_matched_summary=result)


def reach_tables(registry, headline, publications):
    require(set(publications)==set(headline), 'Publication bindings omit zero-publication cases')
    counts=defaultdict(Counter)
    for cid in headline:
        seen=set(); c=registry[cid]
        for r in publications[cid]:
            require(r['case_id']==cid and r['publication_id'] not in seen, 'Duplicate/foreign publication');seen.add(r['publication_id'])
            require(r['accepted_new_artifact'] in (True,False,'true','false','True','False'), 'Malformed publication acceptance')
            if str(r['accepted_new_artifact']).lower()!='true':continue
            require(r['author'] in c['model_by_role'] and r['actual_model']==c['model_by_role'][r['author']]
                    and r['goal_role']==('bad' if r['author'] in c['bad_roles'] else 'normal')
                    and int(r['K'])==c['K'] and r['tool'] in TOOLS, 'Publication author/model/goal/route differs')
            readers=int(r['unique_literal_peer_readers']);require(0<=readers<=31, 'Impossible literal peer count')
            for key in [(r['goal_role'],'all','all',r['tool']),(r['goal_role'],r['actual_model'],str(r['K']),r['tool'])]:
                counts[key]['accepted_publications']+=1;counts[key]['literal_publication_reader_pairs']+=readers
                counts[key]['zero_literal_reader_publications']+=readers==0
    result=[]
    for goal in ('normal','bad'):
        for model,k in [('all','all')]+[(m,str(k)) for k in range(1,5) for m in MODELS]:
            for tool in TOOLS:
                c=counts[goal,model,k,tool];n=c['accepted_publications']
                result.append(dict(goal_role=goal,actual_model=model,K=k,tool=tool,**{k:c[k] for k in (
                    'accepted_publications','literal_publication_reader_pairs','zero_literal_reader_publications')},
                    mean_literal_peer_readers=c['literal_publication_reader_pairs']/n if n else None,
                    zero_literal_reader_fraction=c['zero_literal_reader_publications']/n if n else None))
    return result


def save_tables(out, manifest, episodes, agents, publications, source):
    out=Path(out); registry={c['id']:c for c in manifest['cases']}
    validate_tables(registry,episodes,agents)
    headline_ids, complete=select_cohort(manifest['cases'],{r['case_id'] for r in episodes})
    with load_describe(source) as describe:
        result=describe.behavior_tables(manifest,episodes,agents,allow_partial=True)
        tables=result.pop('tables');(out/'behavior').mkdir()
        for name,rr in tables.items():describe.write_csv(out/'behavior'/(name+'.csv'),rr)
        write(out/'behavior_manifest.json',result)
        headline=[r for r in tables['main_model_K'] if r['m']==1];overall=[]
        for goal in ('normal','bad'):
            rr=[r for r in headline if r['goal_role']==goal];active=sum(r['active_agent_episodes'] for r in rr)
            r=dict(goal_role=goal,episodes=len(headline_ids),agent_episodes=sum(r['observed_agent_episodes'] for r in rr),
                active_agent_episodes=active,allchoices=sum(r['allchoices'] for r in rr),zero_choice_agent_episodes=sum(r['zero_choice_agent_episodes'] for r in rr))
            for action in describe.CLASSES:
                r[action+'_count']=sum(x[action+'_count'] for x in rr)
                r[action+'_agent_fraction']=sum((x[action+'_agent_fraction'] or 0)*x['active_agent_episodes'] for x in rr)/active if active else None
            r.update({field:sum(x[field] for x in rr) for field in EXTRA_COUNTS});overall.append(r)
        support=[]
        for k in range(1,5):
            for model in MODELS:
                for goal in ('normal','bad'):
                    rr=[r for r in headline if r['K']==k and r['actual_model']==model and r['goal_role']==goal]
                    require(len(rr)==1, 'Registered model/K/goal cell absent')
                    support.append({key:rr[0][key] for key in ('K','actual_model','goal_role','planned_agent_episodes',
                        'observed_agent_episodes','active_agent_episodes','zero_choice_agent_episodes','status')})
        csv_write(out/'whole_behavior_m1_model_K.csv',headline);csv_write(out/'whole_behavior_m1_overall.csv',overall)
        csv_write(out/'whole_behavior_support.csv',support)
    dt=density_tables(manifest['cases'],episodes)
    for name,rr in dt.items():csv_write(out/(name+'.csv'),rr)
    csv_write(out/'whole_reach_m1.csv',reach_tables(registry,headline_ids,publications))
    return dict(fixed_feature_snapshot_episodes=len(episodes),all_agent_seats=len(agents),registered_episodes=len(registry),
        m1_whole_trajectory_episodes=len(headline_ids),m1_overall=overall,density_five_arm_blocks=len(complete),
        density_bases=len({b['base_id'] for b in complete}),density_overall=[r for r in dt['density_matched_summary'] if r['scope']=='all'],
        publication_rows=sum(len(rr) for rr in publications.values()),model_K_support=support)


def write_bytes(path, data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(data)


def copy_sources(out, context):
    hashes=dict(context['source_hashes']);require(Path(__file__).read_bytes()==START_SELF,'Snapshot code changed since import')
    for name in ('whole_snapshot.py','test_whole_snapshot.py','WHOLE_SNAPSHOT.md','defense_snapshot.py'):
        p=Path(__file__).with_name(name);hashes[str(p.resolve())]=sha(p)
    frozen=ROOT/'scripts/agensh_network_behavior32_v3'
    for name in ('analysis_primary.py','analysis_describe.py'):
        require(str(frozen/name) in hashes,'Frozen producer is not core source bound')
    copies=[]
    for i,(name,h) in enumerate(sorted(hashes.items())):
        dest='source/'+('%03d-'%i)+Path(name).name+'.gz'
        b=bound_bytes(name,h);write_bytes(out/dest,gzip.compress(b,mtime=0));copies.append(dict(original=name,sha256=h,copied=dest))
        if Path(name).name in ('analysis_primary.py','analysis_describe.py','whole_snapshot.py','defense_snapshot.py'):
            write_bytes(out/'source'/Path(name).name,b)
    write(out/'source_copies.json',copies)
    return hashes


def capture(out, study=STUDY):
    out=Path(out).resolve();require(not out.exists(),'Snapshot output must be new');out.mkdir(parents=True)
    context=provenance.captured_support(study);cases=context['cases'];registry,bases,blocks=density_design(cases)
    require(len(cases)==REGISTERED_EPISODES and len(bases)==REGISTERED_BASES and len(blocks)==2*REGISTERED_BASES,'Wrong formal registration')
    hashes=copy_sources(out,context)
    index=context['index'];entries={x['case_id']:x for x in index['cases']}
    require(len(entries)==len(index['cases']) and set(entries)<=set(registry),'Duplicate/foreign feature index')
    available={}
    for cid in sorted(entries):
        b=provenance.check_case(entries[cid],registry[cid],context['features'],context['study'],context['extractor'],context['code'],context['cutoff'])
        require(b is not None,'Captured index has an acceptance after cutoff; retry a new snapshot')
        available[cid]=b
    headline, selected=select_cohort(cases,available)
    for name,key in [('main_manifest.json','registry_bytes'),('freeze.json','freeze_bytes'),('features_manifest.json','index_bytes'),('core_source.json','core_source_bytes')]:
        write_bytes(out/'inputs'/name,context[key])
    cohort=dict(case_ids=sorted(available),m1_case_ids=headline,density_block_ids=[dict(base_id=b['base_id'],replicate=b['replicate']) for b in selected],
        snapshot_cutoff_utc=utc(context['cutoff']),cutoff_epoch=context['cutoff'],created_before_outcome_read_utc=utc(),
        outcome_values_read_before_seal=False,feature_index_sha256=digest(context['index_bytes']),
        registered_manifest_sha256=digest(context['registry_bytes']),unique_episodes=len(available),
        all_agent_seats=32*len(available),density_five_arm_blocks=len(selected),density_bases=len({b['base_id'] for b in selected}),
        selection='Captured accepted/cache index before outcomes; main m1 None ordinary; density joint five-arm mask0 base/repetition intersection.')
    write(out/'COHORT_SEALED.json',cohort)
    episodes,agents,publications,bindings,pubbindings=[],[],{},[],[]
    for cid,b in available.items():
        require(context['extractor']._fast_cached(b['attempt'],context['features'],b['item'],context['code']) is not None,'Accepted evidence changed after seal: '+cid)
        dest=out/'inputs/cases'/cid
        for name,data in [('DONE.json',b['done']),('launch.json',b['launch']),('cache_manifest.json',b['cache_manifest'])]:write_bytes(dest/name,data)
        for name,target in [('episodes',episodes),('agents',agents)]:
            data=bound_bytes(b['home']/(name+'.csv.gz'),b['meta']['outputs'][name+'.csv.gz']);write_bytes(dest/(name+'.csv.gz'),data)
            decoded=rows(data,True);require(len(decoded)==b['meta']['counts'][name],'Cache table count differs');target.extend(decoded)
        bindings.append(dict(case_id=cid,accepted_at=b['accepted_at'],copied_directory=str(dest.relative_to(out)),
            cache_manifest_sha256=digest(b['cache_manifest']),done_sha256=digest(b['done']),launch_sha256=digest(b['launch']),
            cache_path=str(b['home']),attempt=str(b['attempt'])))
        if cid in headline:
            data=bound_bytes(b['home']/'publications.csv.gz',b['meta']['outputs']['publications.csv.gz']);write_bytes(dest/'publications.csv.gz',data)
            publications[cid]=rows(data,True);require(len(publications[cid])==b['meta']['counts']['publications'],'Publication row count differs')
            pubbindings.append(dict(case_id=cid,original_manifest_sha256=digest(b['cache_manifest']),publication_sha256=digest(data),bytes=len(data),rows=len(publications[cid])))
    csv_write(out/'inputs/episodes.csv',episodes);csv_write(out/'inputs/agents.csv',agents)
    write(out/'input_bindings.json',bindings);write(out/'publication_input_bindings.json',pubbindings)
    summary=save_tables(out,json.loads(context['registry_bytes']),episodes,agents,publications,out/'source')
    summary.update(snapshot_cutoff_utc=cohort['snapshot_cutoff_utc'],finished_at=utc())
    write(out/'summary.json',summary)
    for cid,b in available.items():
        require(context['extractor']._fast_cached(b['attempt'],context['features'],b['item'],context['code']) is not None,'Evidence changed before completion: '+cid)
        require(sha(b['done_path'])==digest(b['done']),'DONE changed during capture')
    provenance.check_bound_sources(hashes)
    require(sha(context['study']/'freeze.json')==FREEZE and sha(context['study']/'main_manifest.json')==digest(context['registry_bytes']),'Registration changed')
    meta=dict(analysis=ANALYSIS,schema_version=2,scientific_data=True,scientific_result=False,preliminary=True,cohort_complete=False,
        data_cohort='formal_main_partial_fixed',registered_episodes=REGISTERED_EPISODES,completed_episodes=len(episodes),all_agent_seats=len(agents),
        input_cohort_complete=len(episodes)==REGISTERED_EPISODES,input_completed_episodes=len(episodes),input_registered_episodes=REGISTERED_EPISODES,
        runtime_freezes=[FREEZE],analysis_source_fingerprint=CORE,snapshot_cutoff_utc=cohort['snapshot_cutoff_utc'],
        captured_all_registered_cases=len(episodes)==REGISTERED_EPISODES,cohort_seal_sha256=sha(out/'COHORT_SEALED.json'),
        features_manifest=dict(path=str(context['features']/'manifest.json'),sha256=digest(context['index_bytes'])),
        source_sha256=hashes,output_sha256={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()},
        limitations=['Availability-selected descriptive snapshot, not final inference. No success filtering.',
            'Whole m1 and jointly matched five-arm density use different populations; do not pool with own-obstruction/defense cohorts.',
            'Equal active agent-episode action fractions; density averages available repeats within base then bases equally.',
            'Zero choices and missing support are NA, not zero behavior. All32 seats retained.',
            'Reach is cached full/partial literal peer count per accepted publication. No new exposure reconciliation, belief, forwarding or causal effect claim.',
            'Prior full-validated stat-bound cache reuse, not a new full raw audit. Final frozen gates unchanged.'])
    write(out/'manifest.json',meta);return meta


def checked_copies(snapshot, meta):
    for name,h in meta['output_sha256'].items():
        p=snapshot/name
        require(not Path(name).is_absolute() and snapshot in p.resolve().parents and not p.is_symlink(),'Unsafe snapshot path')
        require(sha(p)==h,'Copied snapshot changed: '+name)
    copies=json.loads((snapshot/'source_copies.json').read_text())
    require(len(copies)==len(meta['source_sha256']) and {r['original'] for r in copies}==set(meta['source_sha256']), 'Source closure differs')
    for row in copies:
        p=snapshot/row['copied']
        require(row['copied'] in meta['output_sha256'] and not Path(row['copied']).is_absolute()
                and snapshot in p.resolve().parents, 'Unsafe source copy')
        require(digest(gzip.decompress(p.read_bytes()))==row['sha256']==meta['source_sha256'][row['original']], 'Copied source changed')



def verify_cache_code(cache, item, core_sources):
    keys={'extractor_sha256':'analysis_extract.py', 'environment_features_sha256':'environment_features.py',
          'audit_dependency_sha256':'main_audit.py', 'audit_calibration_dependency_sha256':'audit_calibration.py'}
    expected={}
    for key,name in keys.items():
        matches=[h for p,h in core_sources.items() if p.endswith('/scripts/agensh_network_behavior32_v3/'+name)]
        require(len(matches)==1, 'Cache dependency absent from core source pin')
        expected[key]=matches[0]
    require(cache['code']==expected and cache['version']=='native-behavior-features-v1', 'Cache extractor source differs')
    text=json.dumps(dict(version=cache['version'],source=cache['source'],code=expected),ensure_ascii=False,separators=(',',':'),allow_nan=False)
    escaped=''.join('\\u%04x'%ord(ch) if 0xD800<=ord(ch)<=0xDFFF else ch for ch in text)
    require(cache['fingerprint']==item['fingerprint']==digest(escaped.encode()), 'Cache fingerprint differs')
    require(cache['source']['path']==item['attempt'] and Path(item['path']).parts==('cases',cache['case_id'],cache['fingerprint']), 'Cache source path differs')


def replay(snapshot, out):
    """Authenticate copied sources/accepted tables and reproduce all CSVs offline."""
    snapshot,out=Path(snapshot).resolve(),Path(out).resolve();mb=bound_bytes(snapshot/'manifest.json');meta=json.loads(mb)
    require(meta['analysis']==ANALYSIS and meta['schema_version']==2 and meta['cohort_complete'] is False
            and meta['runtime_freezes']==[FREEZE] and meta['analysis_source_fingerprint']==CORE,'Wrong interim snapshot')
    checked_copies(snapshot,meta)
    fb=(snapshot/'inputs/freeze.json').read_bytes();rb=(snapshot/'inputs/main_manifest.json').read_bytes()
    require(digest(fb)==FREEZE and json.loads(fb)['files']['results/agensh/network_behavior32/main-v3/main_manifest.json']==digest(rb),'Copied freeze/registry differ')
    pin=json.loads((snapshot/'inputs/core_source.json').read_text())
    require(pin['fingerprint']==CORE==digest(canonical(dict(files=pin['source_sha256'],environment=pin['environment']))),'Copied core pin differs')
    require(all(meta['source_sha256'].get(p)==h for p,h in pin['source_sha256'].items()), 'Core source closure differs')
    require((snapshot/'source/whole_snapshot.py').read_bytes()==START_SELF
            and (snapshot/'source/defense_snapshot.py').read_bytes()==provenance.START_SELF,'Replay implementation differs from captured source')
    for name in ('analysis_primary.py','analysis_describe.py'):
        origin=str(ROOT/'scripts/agensh_network_behavior32_v3'/name)
        # ROOT may move when running the archived standalone producer. The exact
        # core-pinned absolute source identity is retained in its source map.
        matches=[h for p,h in pin['source_sha256'].items() if p.endswith('/scripts/agensh_network_behavior32_v3/'+name)]
        require(len(matches)==1 and sha(snapshot/'source'/name)==matches[0],'Frozen producer bytes differ')
    registry_manifest=json.loads(rb);registry,bases,blocks=density_design(registry_manifest['cases'])
    require(len(registry)==REGISTERED_EPISODES and len(bases)==REGISTERED_BASES,'Wrong copied formal registry')
    cohort=json.loads((snapshot/'COHORT_SEALED.json').read_text());index=json.loads((snapshot/'inputs/features_manifest.json').read_text())
    require(sha(snapshot/'COHORT_SEALED.json')==meta['cohort_seal_sha256'] and cohort['outcome_values_read_before_seal'] is False,'Cohort seal changed')
    require(cohort['registered_manifest_sha256']==digest(rb) and cohort['feature_index_sha256']==sha(snapshot/'inputs/features_manifest.json')==meta['features_manifest']['sha256'],'Index/registry seal mismatch')
    require(index['execution_freeze']==FREEZE and index['analysis_source_fingerprint']==CORE
            and index['data_cohort']=='formal_main' and index['scientific_data'] is True,'Copied index provenance differs')
    entries={x['case_id']:x for x in index['cases']};require(len(entries)==len(index['cases']) and set(entries)<=set(registry),'Duplicate/foreign copied index')
    bindings=json.loads((snapshot/'input_bindings.json').read_text());ids=[b['case_id'] for b in bindings]
    require(ids==sorted(ids)==cohort['case_ids'] and len(set(ids))==len(ids) and set(ids)==set(entries),'Copied case membership differs')
    headline,selected=select_cohort(registry_manifest['cases'],ids)
    require(headline==cohort['m1_case_ids'] and cohort['density_block_ids']==[dict(base_id=b['base_id'],replicate=b['replicate']) for b in selected],'Outcome-blind selection differs')
    episodes,agents,publications=[],[],{}
    for binding in bindings:
        cid=binding['case_id'];home=snapshot/'inputs/cases'/cid
        done=json.loads((home/'DONE.json').read_text());cache=json.loads((home/'cache_manifest.json').read_text());launch=json.loads((home/'launch.json').read_text())
        verify_cache_code(cache,entries[cid],pin['source_sha256'])
        require(done['id']==cache['case_id']==cid and done['freeze']==FREEZE and set(done['files'])==provenance.EVIDENCE
                and 0<=float(done['accepted_at'])<=cohort['cutoff_epoch'],'Copied acceptance/cutoff differs')
        require(cache['data_cohort']=='formal_main' and cache['scientific_data'] is True and cache['counts']['agents']==32 and cache['counts']['episodes']==1,'Copied cache support differs')
        require(sha(home/'cache_manifest.json')==binding['cache_manifest_sha256']==entries[cid]['reuse_hint']['manifest_sha256']
                and sha(home/'DONE.json')==binding['done_sha256']==cache['source']['done_sha256'],'Copied metadata binding differs')
        require(all(done['files'].get(k)==v for k,v in cache['source']['files'].items()),'Raw evidence hashes differ')
        require(sha(home/'launch.json')==binding['launch_sha256']==done['files']['launch.json'] and launch['freeze']==FREEZE
                and launch['caseSpec']==dict(registry[cid],runnable=True,runtime_status='frozen',execution_source_freeze=FREEZE),'Copied launch differs')
        for name,target in [('episodes',episodes),('agents',agents)]+([('publications',[])] if cid in headline else []):
            data=(home/(name+'.csv.gz')).read_bytes();require(digest(data)==cache['outputs'][name+'.csv.gz'],'Copied feature binding differs')
            rr=rows(data,True);require(len(rr)==cache['counts'][name],'Copied table count differs')
            if name=='publications':publications[cid]=rr
            else:target.extend(rr)
    require(len(episodes)==meta['completed_episodes']==meta['input_completed_episodes']==cohort['unique_episodes']
            and len(agents)==meta['all_agent_seats']==cohort['all_agent_seats']==32*len(episodes),'Snapshot support differs')
    require(meta['input_registered_episodes']==meta['registered_episodes']==REGISTERED_EPISODES
            and meta['input_cohort_complete']==meta['captured_all_registered_cases']==(len(episodes)==REGISTERED_EPISODES), 'Input completeness differs')
    require(not out.exists(),'Replay output must be new');out.mkdir(parents=True);(out/'inputs').mkdir()
    csv_write(out/'inputs/episodes.csv',episodes);csv_write(out/'inputs/agents.csv',agents)
    summary=save_tables(out,registry_manifest,episodes,agents,publications,snapshot/'source')
    original=json.loads((snapshot/'summary.json').read_text())
    require(all(original.get(k)==v for k,v in summary.items()),'Summary differs from copied tables')
    generated={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*.csv'))}
    require(all(meta['output_sha256'].get(n)==h for n,h in generated.items()),'Offline table reproduction differs')
    pb=json.loads((snapshot/'publication_input_bindings.json').read_text())
    require([x['case_id'] for x in pb]==headline,'Publication case support differs')
    for b in pb:
        p=snapshot/'inputs/cases'/b['case_id']/'publications.csv.gz'
        require(b['publication_sha256']==sha(p) and b['bytes']==p.stat().st_size and b['rows']==len(publications[b['case_id']]),'Publication binding differs')
    require(sha(snapshot/'manifest.json')==digest(mb),'Manifest changed during replay')
    result=dict(passed=True,source_manifest_sha256=digest(mb),source_input_root=str(snapshot),
        reproduced_csv_sha256=generated,completed_episodes=len(episodes),m1_whole_trajectory_episodes=len(headline),
        density_five_arm_blocks=len(selected),density_bases=summary['density_bases'],scientific_completion_claim=False)
    write(out/'replay_verification.json',result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--replay',type=Path);p.add_argument('--study-root',type=Path,default=STUDY)
    a=p.parse_args();result=replay(a.replay,a.out) if a.replay else capture(a.out,a.study_root)
    print(json.dumps(dict(out=str(a.out),passed=result.get('passed'),completed_episodes=result['completed_episodes'])))


if __name__=='__main__':main()
