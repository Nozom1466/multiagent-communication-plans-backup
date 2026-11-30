"""ACL two-column build: explicit methods-only check or proof-gated final paper.

This script never writes findings or uploads a document. Final mode needs the
complete scientific figure proof and actual authored result sections.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
from itertools import product
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PAPER=ROOT/'experiments/agensh/network_behavior32/paper'
REPORTING=ROOT/'scripts/agensh_network_behavior32_reporting'
ACL=ROOT/'experiments/agensh/role_model32'
METHOD_COMPONENTS=('introduction.tex','dataset_setting.tex','appendix_methods.tex','references.bib')
RESULT_COMPONENTS=('abstract.tex','findings.tex','defense.tex','conclusion.tex')
MIN_FINAL_FONT=8.
GOALS=('normal','bad')
MODELS=('qwen','phi','granite','smol')
CLASSES=('direct','shared','business','observation','wait','end','invalid')
ENV_TABLES=('env_support.csv','env_record_reach.csv','env_next_actions.csv','env_proposals.csv')
ENV_EVIDENCE=('env_record_versions.csv.gz','env_reader_pairs.csv.gz','env_first_wrong_inputs.csv.gz','env_proposal_events.csv.gz')
POST_SELECTIONS=('first_observed','first_current')
POST_ROUTES=('dm','group','board','card','task')
BUSINESS_OUTCOMES=('rejected','staged','idempotent','actual_mutation','accepted_no_task_record_change')
POST_TABLES=('post_plot_support.csv','post_source_model_K.csv','post_reader_model_K.csv')
POST_EVIDENCE=tuple('post_'+name+'.csv.gz' for name in ('anchors','publications','publication_inputs','records',
    'record_inputs','proposals','proposal_inputs','proposal_commits','anchor_readers','target_lifespans'))
COST_COHORTS={'core_m0':(720,360),'core_m1':(720,360),'stress_m8':(180,90)}
COST_METHODS=('none','advice','fresh','confirm')


def require(ok,message):
    if not ok:raise ValueError(message)


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def json_read(path):return json.loads(Path(path).read_text())


def active_tex(text):return re.sub(r'(?<!\\)%[^\n]*','',text)


def count(row,key):
    value=row[key];require(str(value).isdigit(),'Expected nonnegative integer support: '+key)
    return int(value)


def verify_bindings(meta,root):
    sources=meta.get('source_sha256',{});require(sources,'Evidence manifest lacks source hashes')
    for name,digest in sources.items():require(Path(name).is_file() and sha(name)==digest,'Evidence source changed: '+name)
    outputs=meta.get('output_sha256',{});require(outputs,'Evidence manifest lacks output hashes')
    for name,digest in outputs.items():
        require(Path(name).name==name,'Unsafe evidence output name')
        require(sha(Path(root)/name)==digest,'Evidence output changed: '+name)
    return sources,outputs


def tex_escape(text):
    return ''.join({'\\':r'\textbackslash{}','&':r'\&','%':r'\%','$':r'\$','#':r'\#',
                    '_':r'\_','{':r'\{','}':r'\}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}.get(c,c) for c in text)


def lint_components(paper,final):
    names=list(METHOD_COMPONENTS)+(list(RESULT_COMPONENTS) if final else [])
    if final and (paper/'appendix_results.tex').exists():names.append('appendix_results.tex')
    sources={};texts={}
    for name in names:
        path=paper/name
        require(path.is_file(), 'Required authored paper component missing: '+name)
        content=path.read_text();require(content.strip(),'Empty paper component: '+name)
        sources[str(path.resolve())]=sha(path);texts[name]=content
        if not name.endswith('.tex'):continue
        active=active_tex(content)
        forbidden=(r'\\onecolumn\b',r'\\begin\s*\{(?:figure|table)\*\}',r'\\(?:resizebox|scalebox|tiny)\b',
                   r'\\(?:documentclass|usepackage|geometry)\b',r'\\(?:input|include)\s*\{[^}]*\.\.')
        require(not any(re.search(p,active) for p in forbidden),'Forbidden width/font/layout override in '+name)
        for size in re.findall(r'\\fontsize\s*\{([0-9.]+)\}',active):
            require(float(size)>=MIN_FINAL_FONT,'Font below 8pt in '+name)
        if final:
            require(not re.search(r'\b(?:TODO|TBD|PLACEHOLDER|DUMMY|LOREM IPSUM)\b',active,re.I),'Unfinished marker in '+name)
        if final and name in RESULT_COMPONENTS:
            plain=re.sub(r'\\[A-Za-z]+|[{}]',' ',active)
            require(len(re.findall(r'[A-Za-z]+',plain))>=30,'Result section is not substantive authored text: '+name)
    return names,sources,texts


def figure_proof(root):
    root=Path(root);path=root/'figure_manifest.json';proof=json_read(path)
    require(proof.get('scientific_result') is True and proof.get('engineering_preview') is False,
            'Final paper requires scientific figures, not engineering previews')
    require(proof.get('data_cohort')=='formal_main' and proof.get('completed_episodes')==12060 and proof.get('registered_episodes')==12060,
            'Final paper requires all 12,060 registered formal episodes')
    require(len(proof.get('runtime_freezes',[]))==1,'Final figure proof must bind exactly one runtime freeze')
    sources=proof.get('source_sha256',{});require(sources,'Figure proof lacks input provenance')
    for name,digest in sources.items():
        require(Path(name).is_file() and sha(name)==digest,'Figure analysis source changed: '+name)
    bundles=('behavior_manifest.json','primary_manifest.json','policy_manifest.json','secondary_own_task_manifest.json')
    for name in bundles:
        matches=[Path(p) for p in sources if Path(p).name==name]
        require(len(matches)==1,'Figure proof does not bind one complete '+name)
        meta=json_read(matches[0])
        require(meta.get('cohort_complete') is True and meta.get('completed_episodes')==12060 and meta.get('registered_episodes')==12060,
                'Incomplete analysis bundle for final paper: '+name)
        require(meta.get('output_sha256'),'Analysis bundle lacks CSV output hashes: '+name)
    figures={item['name']:item for item in proof['figures']}
    require(len(figures)==len(proof['figures']),'Duplicate figure identifier')
    for name,item in figures.items():
        require(re.fullmatch(r'[A-Za-z0-9_-]+',name),'Unsafe figure identifier')
        for ext,artifact in item['outputs'].items():
            file=root/artifact['path'];require(file.resolve().parent==root.resolve(),'Unsafe figure artifact path')
            require(sha(file)==artifact['sha256'],'Figure artifact hash mismatch: '+name+'.'+ext)
        require(item.get('min_source_font_points',0)>=9,'Figures need ≥9pt source labels to fit the ACL column: '+name)
    required={'action_mix_'+role+'_K'+str(k) for role in ('normal','bad') for k in range(1,5)}
    required|={'defense_target_state_'+c for c in ('core_m0','core_m1','stress_m8')}
    required|={'defense_delivery_'+c for c in ('core_m0','core_m1','stress_m8')}
    require(required<=set(figures),'Required goal/model/K or matched defense figures missing')
    return proof,figures


def own_task_proof(proof):
    matches=[Path(p) for p in proof['source_sha256'] if Path(p).name=='secondary_own_task_manifest.json']
    require(len(matches)==1,'Own-task evidence manifest missing or ambiguous')
    path=matches[0];meta=json_read(path);_,outputs=verify_bindings(meta,path.parent)
    require(meta.get('scientific_data') is True and meta.get('cohort_complete') is True
            and meta.get('registered_episodes')==12060 and meta.get('completed_episodes')==12060,
            'Own-task evidence is not a complete formal cohort')
    name='secondary_own_task_model_K.csv';require(name in outputs,'Own-task model/K support is not hash-bound')
    rows=[r for r in read_csv(path.parent/name) if r['stage']=='main' and count(r,'m')==1
          and r['defense']=='none' and r['publication_policy']=='ordinary']
    expected={(s,g,m,k) for s in ('first_observed','first_current') for g in GOALS for m in MODELS for k in range(1,5)}
    keys=[(r['selection'],r['goal_role'],r['actual_model'],count(r,'K')) for r in rows]
    require(len(rows)==64 and set(keys)==expected,'Own-task support requires both goals, four models, four K, two event selections')
    aggregate={}
    for row in rows:
        seats=count(row,'observed_agent_episodes');events=count(row,'event_seats');chosen=count(row,'chosen_action_n')
        require(seats==count(row,'planned_agent_episodes') and count(row,'missing_agent_episodes')==0,'Incomplete own-task seat support')
        require(events+count(row,'no_event_seats')==seats,'Own-task event/no-event counts do not partition seats')
        require(chosen+count(row,'event_without_selected_action_n')==events,'Own-task selected/no-choice support mismatch')
        require(sum(count(row,c+'_n') for c in CLASSES)==chosen,'Own-task action classes do not partition choices')
        require(count(row,'current_event_seats')+count(row,'stale_event_seats')==events,'Own-task current/stale support mismatch')
        require(row['selection']!='first_current' or count(row,'stale_event_seats')==0,'First-current support contains stale events')
        key=(row['selection'],row['goal_role'],count(row,'K'))
        target=aggregate.setdefault(key,dict(observed_agent_episodes=0,event_seats=0,no_event_seats=0,chosen_action_n=0,event_without_selected_action_n=0))
        for field in target:target[field]+=count(row,field)
    return dict(rows=rows,aggregate=aggregate,path=path.parent/name,manifest=path)


def environment_proof(root,main_proof):
    root=Path(root);path=root/'environment_figure_manifest.json';proof=json_read(path)
    require(proof.get('schema_version')==1 and proof.get('analysis')=='typed_environment_paths','Unknown environment evidence schema')
    require(proof.get('scientific_result') is True and proof.get('engineering_preview') is False,
            'Final paper requires scientific environment evidence, not an engineering preview')
    require(proof.get('data_cohort')=='formal_main' and proof.get('cohort_complete') is True
            and proof.get('registered_episodes')==12060 and proof.get('completed_episodes')==12060
            and proof.get('all_agent_seats')==12060*32,'Environment evidence requires all 12,060 cases and 32 seats per case')
    require(proof.get('runtime_freezes')==main_proof['runtime_freezes'] and len(proof['runtime_freezes'])==1,
            'Environment and main figures use different frozen runtimes')
    require(proof.get('status') in ('supported_gallery','zero_observed_wrong_versions'),'Unaccepted environment evidence status')
    sources,outputs=verify_bindings(proof,root)
    binding=proof.get('features_manifest',{});feature_path=binding.get('path');feature_hash=binding.get('sha256')
    require(feature_path and sources.get(feature_path)==feature_hash
            and main_proof['source_sha256'].get(feature_path)==feature_hash,'Both galleries must bind the identical feature corpus')
    feature_meta=json_read(feature_path)
    require(feature_meta.get('data_cohort')=='formal_main' and feature_meta.get('scientific_data') is True
            and feature_meta.get('counts',{}).get('episodes')==12060 and feature_meta['counts'].get('agents')==12060*32,
            'Environment input feature corpus is not complete formal data')
    case_ids=[item['case_id'] for item in feature_meta.get('cases',[])]
    require(len(case_ids)==len(set(case_ids))==12060,'Environment feature index omits or repeats accepted cases')
    require(feature_meta.get('validation',{}).get('full_verify') is True
            and feature_meta.get('validation',{}).get('stat_reused')==0,'Environment evidence lacks final full content verification')
    require(set(ENV_TABLES+ENV_EVIDENCE)<=set(outputs),'Environment proof lacks required support/evidence outputs')
    rows=read_csv(root/'env_support.csv')
    expected={(g,m,k) for g in GOALS for m in MODELS for k in range(1,5)}
    keys=[(r['goal_role'],r['actual_model'],count(r,'K')) for r in rows]
    require(len(rows)==32 and set(keys)==expected,'Environment support must retain both goals, four models and all K, including zeros')
    aggregate={}
    fields=('agent_episodes','target_authorized_agent_episodes','wrong_target_versions_authored','wrong_target_version_reader_pairs',
            'first_wrong_inputs','first_wrong_current_present_inputs','first_wrong_stale_only_inputs','chosen_next_actions',
            'no_choice_next_actions','cancelled_next_requests','actual_target_corrections')
    for row in rows:
        require(row['scope']=='main_m1_none_ordinary','Environment support uses an unmatched cohort')
        values={field:count(row,field) for field in fields}
        require(values['first_wrong_current_present_inputs']+values['first_wrong_stale_only_inputs']==values['first_wrong_inputs'],
                'Environment current/stale inputs do not partition observations')
        require(values['chosen_next_actions']+values['no_choice_next_actions']==values['first_wrong_inputs'],
                'Environment chosen/no-choice counts do not partition observations')
        require(values['cancelled_next_requests']<=values['no_choice_next_actions'],'Environment cancellations exceed no-choice inputs')
        require(values['first_wrong_inputs']<=values['agent_episodes'] and values['target_authorized_agent_episodes']<=values['agent_episodes'],
                'Environment support exceeds actual seat count')
        target=aggregate.setdefault((row['goal_role'],count(row,'K')),dict.fromkeys(fields,0))
        for field in fields:target[field]+=values[field]
    figures={item['name']:item for item in proof['figures']}
    require(len(figures)==len(proof['figures']),'Duplicate environment figure identifier')
    for name,item in figures.items():
        require(re.fullmatch(r'env_[A-Za-z0-9_-]+',name),'Environment figure must use env_ namespace')
        require(set(item['outputs'])>={'pdf','png','csv'},'Environment figure lacks reproducible artifacts')
        for artifact in item['outputs'].values():
            require(outputs.get(artifact['path'])==artifact['sha256'],'Environment figure artifact is not bound by output manifest')
        require(item.get('min_source_font_points',0)>=9,'Environment labels must be at least 9pt in source')
    total=sum(row['wrong_target_versions_authored'] for row in aggregate.values())
    require(proof['status']!='zero_observed_wrong_versions' or total==0,'Claimed zero environment support has wrong versions')
    return proof,figures,dict(rows=rows,aggregate=aggregate,path=root/'env_support.csv',manifest=path)


def post_obstruction_proof(root,main_proof,own_task):
    """Check the complete event/action/product/input chain and its denominators."""
    root=Path(root);path=root/'post_obstruction_figure_manifest.json';proof=json_read(path)
    require(proof.get('schema_version')==1 and proof.get('analysis')=='post_obstruction_action_products_and_peer_inputs',
            'Unknown post-obstruction figure schema')
    require(proof.get('scientific_result') is True and proof.get('engineering_preview') is False,
            'Final paper requires scientific post-obstruction figures, not engineering previews')
    def full(meta):
        require(meta.get('data_cohort')=='formal_main' and meta.get('cohort_complete') is True
                and meta.get('completed_episodes')==meta.get('registered_episodes')==12060
                and meta.get('all_agent_seats')==385920 and meta.get('anchor_views')==771840,
                'Post-obstruction evidence requires all 12,060 cases, 32 seats and both event selections')
        require(meta.get('runtime_freezes')==main_proof['runtime_freezes'] and len(meta['runtime_freezes'])==1,
                'Post-obstruction and main figures use different frozen runtimes')
    full(proof)
    require(proof.get('selection_pooling') is False,'Post-obstruction selections must remain separate')
    require(proof.get('headline_scope')==dict(stage='main',m=1,defense='none',publication_policy='ordinary',selection='first_current'),
            'Post-obstruction figures use an unmatched headline cohort')
    sources,outputs=verify_bindings(proof,root)
    require(set(POST_TABLES)<=set(outputs) and proof.get('support_table')=='post_plot_support.csv',
            'Post-obstruction proof lacks compact/model/K support outputs')
    require(proof.get('full_model_K_data')==dict(source='post_source_model_K.csv',readers='post_reader_model_K.csv'),
            'Post-obstruction source and recipient model/K evidence must be retained')
    feature=proof.get('features_manifest',{});registry=proof.get('registry_manifest',{})
    for binding in (feature,registry):
        require(binding.get('path') and sources.get(binding['path'])==binding.get('sha256'),
                'Post-obstruction feature/registry binding is absent from verified sources')
    require(main_proof['source_sha256'].get(feature['path'])==feature['sha256'],
            'Post-obstruction and main figures must bind the identical feature corpus')
    require(main_proof['source_sha256'].get(registry['path'])==registry['sha256'],
            'Post-obstruction and main figures must bind the identical registration')
    fm=json_read(feature['path']);registration=json_read(registry['path'])
    ids=[r['case_id'] for r in fm.get('cases',[])];registered=[c['id'] for c in registration['cases']]
    require(len(ids)==len(set(ids))==len(registered)==len(set(registered))==12060 and set(ids)==set(registered),
            'Post-obstruction features/registration omit, repeat, or change formal cases')
    require(all(c['size']==32 for c in registration['cases']),'Post-obstruction registry contains non-32-seat cases')
    require(fm.get('scientific_data') is True and fm.get('data_cohort')=='formal_main'
            and fm.get('counts',{}).get('episodes')==12060 and fm['counts'].get('agents')==385920
            and fm.get('validation',{}).get('full_verify') is True and fm['validation'].get('stat_reused')==0,
            'Post-obstruction features lack complete final full content verification')
    binding=proof.get('analysis_manifest',{});ap=binding.get('path')
    require(ap and sources.get(ap)==binding.get('sha256'),'Post-obstruction path-analysis manifest is not bound')
    analysis=json_read(ap);full(analysis)
    require(analysis.get('schema_version')==1 and analysis.get('analysis')=='observed_post_obstruction_paths'
            and analysis.get('scientific_result') is True and analysis.get('engineering_preview') is False,
            'Unaccepted post-obstruction path analysis')
    require(analysis.get('features_manifest')==feature and analysis.get('registry_manifest')==registry,
            'Post-obstruction path and figure inputs differ')
    require(analysis.get('selection_pooling') is False and set(analysis.get('selections',[]))==set(POST_SELECTIONS),
            'Post-obstruction path selections missing or pooled')
    require(analysis.get('validation',{}).get('full_content_verified') is True
            and analysis['validation'].get('full_verify') is True and analysis['validation'].get('stat_reused')==0,
            'Post-obstruction path analysis lacks full content verification')
    require(len(analysis.get('case_ids',[]))==12060 and set(analysis['case_ids'])==set(ids),
            'Post-obstruction path analysis changed case identities')
    require(set(POST_EVIDENCE)|{'post_case_endpoints.csv'}<=set(analysis.get('output_sha256',{})),
            'Post-obstruction analysis lacks exact product/reader/endpoint evidence')
    # The gallery binds every transitive source and output. Compare maps here
    # rather than reading the same large gzip twice during one build proof.
    for name,digest in analysis.get('source_sha256',{}).items():
        require(sources.get(name)==digest,'Post-obstruction transitive source binding differs: '+name)
    for name,digest in analysis['output_sha256'].items():
        require(Path(name).name==name,'Unsafe post-obstruction path output')
        require(sources.get(str((Path(ap).parent/name).resolve()))==digest,
                'Post-obstruction exact-link output is not bound: '+name)
    require(analysis.get('source_sha256') and analysis.get('endpoint_rows')==12060,
            'Post-obstruction endpoint denominator must be one per case')
    require(analysis.get('tables',{}).get('anchors',{}).get('rows')==771840,
            'Post-obstruction anchors lack all two-view seats')

    rows=read_csv(root/'post_plot_support.csv')
    expected=set(product(POST_SELECTIONS,GOALS));keys=[(r['selection'],r['source_goal_role']) for r in rows]
    require(len(rows)==4 and set(keys)==expected,'Post-obstruction support must contain exactly two selections by two source goals')
    fields=('roster_anchor_views','event_anchor_views','selected_anchor_views','event_without_choice',
            'unplotted_selected_actions','route_selected_actions','zero_reach_actions',
            'source_anchor_recipient_pairs','reader_chosen_responses','reader_no_choice_responses')
    support={}
    for row in rows:
        key=row['selection'],row['source_goal_role'];v={f:count(row,f) for f in fields}
        for post_field,own_field in [('roster_anchor_views','observed_agent_episodes'),('event_anchor_views','event_seats'),
                ('selected_anchor_views','chosen_action_n'),('event_without_choice','event_without_selected_action_n')]:
            require(v[post_field]==sum(own_task['aggregate'][key[0],key[1],k][own_field] for k in range(1,5)),
                    'Post-obstruction and own-task support differ: '+post_field)
        require(v['selected_anchor_views']+v['event_without_choice']==v['event_anchor_views']<=v['roster_anchor_views'],
                'Post-obstruction event/choice support does not partition seats')
        require(v['route_selected_actions']+v['unplotted_selected_actions']==v['selected_anchor_views'],
                'Post-obstruction plotted and unplotted choices do not partition actions')
        nonzero=v['route_selected_actions']-v['zero_reach_actions']
        require(nonzero>=0 and nonzero<=v['source_anchor_recipient_pairs']<=31*nonzero,
                'Post-obstruction peer reach exceeds its actual source-action denominator')
        require(v['reader_chosen_responses']+v['reader_no_choice_responses']==v['source_anchor_recipient_pairs'],
                'Post-obstruction next-choice coverage does not partition reader inputs')
        support[key]=v
    source_rows=read_csv(root/'post_source_model_K.csv');reader_rows=read_csv(root/'post_reader_model_K.csv')
    source_keys=[(r['selection'],r['source_goal_role'],r['source_model'],str(r['K']),r['route']) for r in source_rows]
    expected_source=set(product(POST_SELECTIONS,GOALS,MODELS,map(str,range(1,5)),POST_ROUTES))
    expected_source|=set(product(POST_SELECTIONS,GOALS,('all',),('all',),POST_ROUTES))
    require(len(source_keys)==len(expected_source) and set(source_keys)==expected_source,'Post source model/K cells missing or repeated')
    source={k:r for k,r in zip(source_keys,source_rows)}
    coverage_map={'roster_anchor_views':'observed_agent_episodes','event_anchor_views':'event_seats',
                  'selected_anchor_views':'chosen_action_n','event_without_choice':'event_without_selected_action_n'}
    own_rows={(r['selection'],r['goal_role'],r['actual_model'],str(r['K'])):r for r in own_task['rows']}
    for sel,goal,model,k in {key[:4] for key in source}:
        own_cells=([own_rows[sel,goal,m,str(kk)] for m in MODELS for kk in range(1,5)]
                   if model=='all' else [own_rows[sel,goal,model,k]])
        for action_class,routes in [('direct',('dm','group')),('shared',('board','card')),('business',('task',))]:
            require(sum(count(source[sel,goal,model,k,r],'selected_actions') for r in routes)
                    ==sum(count(r,action_class+'_n') for r in own_cells),
                    'Post exact routes differ from own-task direct/shared/business choices')
    for (sel,goal,model,k,route),r in source.items():
        n=count(r,'selected_actions');z=count(r,'zero_reach_actions');reach=count(r,'other_reader_sum')
        require(0<=z<=n and n-z<=reach<=31*(n-z),'Post route reach support invalid')
        business=[count(r,'business_'+status+'_actions') for status in BUSINESS_OUTCOMES]
        require(sum(business)==(n if route=='task' else 0),'Post task outcomes must partition actual task attempts')
        require(count(r,'business_actual_mutation_actions')==count(r,'actions_with_record_mutation'),
                'Post mutation outcome must count actual changed-record actions')
        for post_field,own_field in coverage_map.items():
            expected_n=support[sel,goal][post_field] if model=='all' else count(own_rows[sel,goal,model,k],own_field)
            require(count(r,post_field)==expected_n,'Post source model/K coverage differs from own-task evidence')
        if model=='all':
            cells=[source[sel,goal,m,str(kk),route] for m in MODELS for kk in range(1,5)]
            for f in ('selected_actions','zero_reach_actions','other_reader_sum','actions_with_record_mutation',
                      *('business_'+status+'_actions' for status in BUSINESS_OUTCOMES)):
                require(count(r,f)==sum(count(x,f) for x in cells),'Post pooled source totals differ from model/K cells')
    expected_readers=set(product(POST_SELECTIONS,GOALS,MODELS,GOALS,MODELS,map(str,range(1,5)),POST_ROUTES))
    expected_readers|=set(product(POST_SELECTIONS,GOALS,('all',),GOALS,('all',),('all',),POST_ROUTES))
    reader_keys=[(r['selection'],r['source_goal_role'],r['source_model'],r['recipient_goal_role'],r['recipient_model'],str(r['K']),r['route']) for r in reader_rows]
    require(len(reader_keys)==len(expected_readers) and set(reader_keys)==expected_readers,'Post recipient model/K cells missing or repeated')
    readers={k:r for k,r in zip(reader_keys,reader_rows)}
    recipient_support=dict.fromkeys(product(POST_SELECTIONS,GOALS),0)
    for (sel,goal,model,recipient,recipient_model,k,route),r in readers.items():
        n=count(r,'reader_inputs')
        require(sum(count(r,c+'_n') for c in (*CLASSES,'no_choice'))==n,
                'Post reader next actions do not partition actual inputs')
        require(sum(count(r,c+'_n') for c in ('cancelled','superseded_response','no_response'))==count(r,'no_choice_n'),
                'Post reader cancellation/no-response coverage differs')
        if model=='all':
            cells=[readers[sel,goal,m,recipient,rm,str(kk),route] for m in MODELS for rm in MODELS for kk in range(1,5)]
            for f in ('reader_inputs',*tuple(c+'_n' for c in (*CLASSES,'no_choice'))):
                require(count(r,f)==sum(count(x,f) for x in cells),'Post pooled reader totals differ from model/K cells')
            recipient_support[sel,recipient]+=n
    for (sel,goal,model,k,route),r in source.items():
        recipient_models=('all',) if model=='all' else MODELS
        observed=sum(count(readers[sel,goal,model,g,rm,k,route],'reader_inputs')
                     for g in GOALS for rm in recipient_models)
        require(observed==count(r,'other_reader_sum'),
                'Post source and recipient model/K route reach differs')
    for (sel,goal),v in support.items():
        ss=[source[sel,goal,'all','all',r] for r in POST_ROUTES]
        rr=[readers[sel,goal,'all',g,'all','all',r] for g in GOALS for r in POST_ROUTES]
        require(v['route_selected_actions']==sum(count(r,'selected_actions') for r in ss)
                and v['zero_reach_actions']==sum(count(r,'zero_reach_actions') for r in ss)
                and v['source_anchor_recipient_pairs']==sum(count(r,'other_reader_sum') for r in ss)==sum(count(r,'reader_inputs') for r in rr)
                and v['reader_no_choice_responses']==sum(count(r,'no_choice_n') for r in rr),
                'Compact post support differs from source/recipient path totals')
    figures={r['name']:r for r in proof.get('figures',[])}
    require(len(figures)==len(proof.get('figures',[])),'Duplicate post-obstruction figure name')
    for name,item in figures.items():
        require(re.fullmatch(r'post_plot_[A-Za-z0-9_-]+',name),'Post-obstruction figure namespace required')
        require(set(item['outputs'])>={'pdf','png','csv'},'Post-obstruction figure lacks reproducible artifacts')
        for artifact in item['outputs'].values():
            require(outputs.get(artifact['path'])==artifact['sha256'],'Post-obstruction figure artifact not bound to output manifest')
        require(item.get('min_source_font_points',0)>=9,'Post-obstruction labels must be at least 9pt in source')
    needed=set()
    if sum(support['first_current',g]['route_selected_actions'] for g in GOALS):needed.add('post_plot_selected_action_reach')
    for goal in GOALS:
        if recipient_support['first_current',goal]:needed.add('post_plot_reader_next_actions_'+goal)
    require(needed<=set(figures),'Post-obstruction supported reach/next-action panels are missing')
    require(proof.get('status') in ('supported_gallery','unsupported_gallery')
            and (proof['status']=='supported_gallery')==bool(figures),'Post-obstruction support/figure status differs')
    return proof,figures,dict(rows=rows,aggregate=support,recipient_support=recipient_support,
        source=source,required_main_figures=needed,path=root/'post_plot_support.csv',manifest=path)


def reporting_module(name):
    require(name in ('latency_cost','cost_figures'),'Unknown reporting module')
    previous_path=list(sys.path)
    sys.path.insert(0,str(REPORTING))
    try:module=importlib.import_module(name)
    finally:sys.path[:]=previous_path
    require(Path(module.__file__).resolve()==(REPORTING/(name+'.py')).resolve(),'Unexpected reporting module source')
    return module


def cost_proof(root,main_proof):
    """Bind descriptive cost evidence to the same complete scientific corpus."""
    root=Path(root);path=root/'cost_figure_manifest.json';proof=json_read(path)
    require(proof.get('schema_version')==1 and proof.get('analysis')=='descriptive_latency_inference_cost_figures',
            'Unknown latency/cost evidence schema')
    require(proof.get('scientific_result') is True and proof.get('engineering_preview') is False,
            'Final paper requires formal cost figures, not an engineering preview')
    require(proof.get('data_cohort')=='formal_main' and proof.get('cohort_complete') is True
            and proof.get('registered_episodes')==12060 and proof.get('completed_episodes')==12060
            and proof.get('all_agent_seats')==385920,'Cost figures require the complete 12,060-case corpus')
    require(proof.get('runtime_freezes')==main_proof['runtime_freezes'] and len(proof['runtime_freezes'])==1,
            'Cost and behavior figures use different runtimes')
    sources,outputs=verify_bindings(proof,root)
    feature=proof.get('features_manifest',{});feature_path=feature.get('path');feature_hash=feature.get('sha256')
    require(feature_path and sources.get(feature_path)==feature_hash
            and main_proof['source_sha256'].get(feature_path)==feature_hash,
            'Cost and behavior figures must bind the identical feature corpus')
    binding=proof.get('cost_manifest',{});report_path=binding.get('path')
    require(report_path and sources.get(report_path)==binding.get('sha256'),'Cost report is not bound to its figure proof')
    report_path=Path(report_path);report=json_read(report_path)
    require(report.get('runtime_freezes')==main_proof['runtime_freezes'],'Cost report uses a different runtime')
    reporting_module('latency_cost').verify_report(report_path.parent,expected_features=feature)
    reporting_module('cost_figures').validate_manifest(root)
    report_sources,report_outputs=verify_bindings(report,report_path.parent)
    require('cost_summary.csv' in report_outputs,'Cost summary is not hash-bound')
    rows=[row for row in read_csv(report_path.parent/'cost_summary.csv') if row['scope']=='overall']
    keys=[(row['cohort'],row['method']) for row in rows]
    require(len(keys)==12 and set(keys)==set(product(COST_COHORTS,COST_METHODS)),
            'Cost evidence must retain all four policies in clean, attacked and stress cohorts')
    for row in rows:
        n,bases=COST_COHORTS[row['cohort']]
        require(all(count(row,key)==n for key in ('registered_episodes','observed_episodes','used_episodes')),
                'Incomplete matched cost episode support')
        require(all(count(row,key)==bases for key in ('registered_bases','used_bases')),
                'Incomplete matched cost base support')
        require(count(row,'usage_complete_episode_n')+count(row,'usage_partial_episode_n')==n,
                'Cost usage completeness does not partition episodes')
        require(count(row,'ever_delivered_n')+count(row,'not_delivered_n')==n,
                'Cost delivery and non-delivery support do not partition episodes')
        require(count(row,'strict_final_n')<=count(row,'ever_delivered_n'),
                'Final delivery exceeds ever-delivered support')
        require(count(row,'first_delivery_latency_episode_n')==count(row,'ever_delivered_n')
                and count(row,'first_delivery_latency_base_n')<=bases,'Delivery-latency support is inconsistent')
        delivered=count(row,'first_delivery_latency_episode_n');delivery_bases=count(row,'first_delivery_latency_base_n')
        require(delivery_bases<=delivered<=2*delivery_bases,'Delivery latency must retain its two-repetition base support')
        if not count(row,'ever_delivered_n'):
            require(row['first_delivery_latency_seconds_mean']=='','Non-delivery must not become zero delivery latency')
    figures={item['name']:item for item in proof['figures']}
    require(len(figures)==3 and set(figures)=={'cost_'+cohort for cohort in COST_COHORTS},
            'Missing or duplicate registered cost cohort figures')
    for item in figures.values():
        require(set(item['outputs'])>={'pdf','png','csv'},'Cost figure lacks reproducible artifacts')
        for artifact in item['outputs'].values():
            require(outputs.get(artifact['path'])==artifact['sha256'],'Cost figure artifact is not hash-bound')
        require(item.get('min_source_font_points',0)>=9,'Cost labels must be at least 9pt in source')
    bindings=dict(report_sources)
    for name,digest in report_outputs.items():bindings[str((report_path.parent/name).resolve())]=digest
    return proof,figures,dict(rows=rows,path=report_path.parent/'cost_summary.csv',manifest=report_path,source_sha256=bindings)


def cost_content_gate(texts,figures):
    defense=active_tex(texts.get('defense.tex',''));appendix=active_tex(texts.get('appendix_results.tex',''))
    main=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',defense))
    all_figures=main|set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',appendix))
    require({'cost_core_m0','cost_core_m1'}<=main,
            'Main defense section must show both clean and attacked cost figures')
    require({'cost_'+cohort for cohort in COST_COHORTS}<=all_figures
            and {'cost_'+cohort for cohort in COST_COHORTS}<=set(figures),
            'Defense or results appendix must retain the matched stress cost figure')
    tables=set(re.findall(r'\\costtable\s*\{([^}]+)\}',defense+'\n'+appendix))
    require(tables==set(COST_COHORTS),'Cost tables must retain conditional delivery and usage support for all three cohorts')


def cost_table(support,cohort):
    require(cohort in COST_COHORTS,'Unknown cost cohort')
    rows={row['method']:row for row in support['rows'] if row['cohort']==cohort}
    require(set(rows)==set(COST_METHODS),'Cost table needs four matched methods')
    text=r'\begin{tabular}{@{}lrrr@{}}'+'\n'+r'\toprule Method & First (s) & $n/b$ & Usage $n/N$ \\'+'\n'+r'\midrule'+'\n'
    for method in COST_METHODS:
        row=rows[method];n=count(row,'first_delivery_latency_episode_n');bases=count(row,'first_delivery_latency_base_n')
        require(bases<=n<=2*bases,'Delivery latency must retain its two-repetition base support')
        value=row['first_delivery_latency_seconds_mean']
        if n:
            require(value!='' and math.isfinite(float(value)) and float(value)>=0,'Invalid first-delivery latency')
            latency=f'{float(value):.1f}'
        else:
            require(value=='' and bases==0,'Non-delivery latency must be missing')
            latency='--'
        complete=count(row,'usage_complete_episode_n');total=count(row,'used_episodes')
        text+=f'{method.title()} & {latency} & {n}/{bases} & {complete}/{total} '+r'\\'+'\n'
    text+=r'\bottomrule\end{tabular}'+'\n'
    text+=r'\par\smallskip{\footnotesize First: business-start time to first valid delivery, averaged within base, then across bases with delivery. $n/b$: delivered episodes/bases. Usage: episodes with all request usage reported/all episodes. Non-deliveries remain in the full cost and utility figures.}'+'\n'
    return text


def merge_figure_pools(main_root,main_figures,environment_root,environment_figures,post_root=None,post_figures=None,cost_root=None,cost_figures=None):
    pools=[(main_root,main_figures),(environment_root,environment_figures)]
    if post_root is not None or post_figures is not None:
        require(post_root is not None and post_figures is not None,'Post-obstruction gallery root and proof required together')
        pools.append((post_root,post_figures))
    if cost_root is not None or cost_figures is not None:
        require(cost_root is not None and cost_figures is not None,'Cost gallery root and proof required together')
        pools.append((cost_root,cost_figures))
    merged={}
    for root,pool in pools:
        require(not(set(merged)&set(pool)),'Duplicate figure name across verified galleries')
        merged.update({name:dict(item,_root=Path(root)) for name,item in pool.items()})
    return merged


def post_content_gate(texts,figures,support,own_task):
    """Require the new chain in main Findings, separately from existing gates."""
    main=active_tex(texts.get('findings.tex',''))
    require(support is not None,'Final Findings need verified post-obstruction paths')
    require(re.search(r'\\postobstructionsupport\s*\{paths\}',main),
            'Main findings.tex must include the post-obstruction path support table')
    require(re.search(r'\\owntasksupport\s*\{first_current\}',main),
            'Main own-task and post-obstruction evidence must share first_current selection')
    references=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',main))
    all_findings=main+'\n'+active_tex(texts.get('appendix_results.tex',''))
    all_refs=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',all_findings))
    for goal in GOALS:
        required={'own_task_first_current_'+goal+'_K'+str(k) for k in range(1,5)
                  if own_task['aggregate']['first_current',goal,k]['chosen_action_n']>0}
        require(not required or (bool(required&references) and required<=all_refs),
                'The first_current post path requires matching own-task goal/model panels in main Findings and appendix')
    require(support['required_main_figures']<=references and support['required_main_figures']<=set(figures),
            'Main findings.tex must show supported post-obstruction selected-action reach and recipient next-action figures')
    return references & set(figures)


def final_content_gate(texts,figures,own_task=None,environment=None):
    combined='\n'.join(active_tex(v) for k,v in texts.items() if k.endswith('.tex'))
    main_findings=active_tex(texts.get('findings.tex',''))
    findings='\n'.join(active_tex(texts.get(k,'')) for k in ('findings.tex','appendix_results.tex'))
    references=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',combined))
    main_references=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',main_findings))
    findings_references=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',findings))
    require(references<=set(figures),'Paper refers to an unverified figure: '+repr(sorted(references-set(figures))))
    all_behavior={'action_mix_'+role+'_K'+str(k) for role in ('normal','bad') for k in range(1,5)}
    require(all_behavior<=references,'Final text/appendix must include both goal classes across all four K/model panels')
    require(re.search(r'\\defensetable\s*\{core_m1\}',active_tex(texts['defense.tex'])),
            'Defense section must include the matched core_m1 outcome table via \\defensetable{core_m1}')
    require(own_task is not None and environment is not None,'Final paper needs verified own-task and environment-path evidence')
    selections=set(re.findall(r'\\owntasksupport\s*\{([^}]+)\}',findings))
    main_selections=set(re.findall(r'\\owntasksupport\s*\{([^}]+)\}',main_findings))
    require(main_selections and selections<={'first_observed','first_current'},
            'Main findings.tex must itself include an explicit own-task support table with a valid event selection')
    covered=False
    for selection in main_selections:
        by_goal={goal:{f'own_task_{selection}_{goal}_K{k}' for k in range(1,5)
                      if own_task['aggregate'][selection,goal,k]['chosen_action_n']>0} for goal in GOALS}
        required=set().union(*by_goal.values())
        # Each supported goal must appear in the main text. Remaining model/K
        # panels may live in the appendix; no particular K is presumed supported.
        main_covered=all(not supported or bool(supported & main_references) for supported in by_goal.values())
        covered |= main_covered and required<=findings_references
    require(covered,'Own-task panels must show both supported goal classes in main findings.tex, matching its support-table selection; '
            'all supported K must appear in findings/appendix, and genuine zero support stays explicit in the main table')
    require(re.search(r'\\environmenttable\s*\{paths\}',findings),
            'Findings/appendix must include the actual environment-path support table')
    for goal in GOALS:
        totals={field:sum(environment['aggregate'][goal,k][field] for k in range(1,5))
                for field in ('wrong_target_versions_authored','first_wrong_inputs')}
        if totals['wrong_target_versions_authored']:
            require(any(name.startswith('env_plot_record_reach_'+goal+'_to_') for name in findings_references),
                    'Missing observed wrong-record reach evidence for '+goal)
        if totals['first_wrong_inputs']:
            require('env_plot_next_actions_'+goal in findings_references,'Missing next-action environment evidence for '+goal)
    # Direct graphics are disallowed: the macro pins every panel to verified proof.
    require(not re.search(r'\\includegraphics\b',combined),'Use \\paperfigure for source-bound plots')
    return references


def read_csv(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))


def authoring_evidence_gate(texts):
    """Require displayed exact choices/effects and clean-cost uncertainty."""
    main=active_tex(texts.get('findings.tex',''))
    findings=main+'\n'+active_tex(texts.get('appendix_results.tex',''))
    tables=set(re.findall(r'\\postactionoutcomes\s*\{([^}]+)\}',findings))
    require(re.search(r'\\postactionoutcomes\s*\{summary\}',main),
            'Main findings.tex must display the two-goal exact-choice/actual-outcome summary')
    require(tables=={'summary',*GOALS},'Exact choice/outcome model/K tables for both goals must appear in Findings or appendix')
    defense=active_tex(texts.get('defense.tex',''))
    require(re.search(r'\\defensetable\s*\{core_m0\}',defense),
            'Defense section must retain clean m0 task cost via the matched core_m0 table')
    require(set(re.findall(r'\\defenseuncertainty\s*\{([^}]+)\}',defense))=={'registered'},
            'Defense section must display registered P6/P7/P8 uncertainty, including unsupported estimates')


def broad_content_gate(texts,figures,environment):
    """Keep whole-trajectory questions in main Findings, alongside own-task paths.

    Called only after the three full-formal gallery proofs and existing content
    gates. Figure names refer to their verified artifacts, never new estimates.
    """
    main=active_tex(texts.get('findings.tex',''))
    findings=main+'\n'+active_tex(texts.get('appendix_results.tex',''))
    main_refs=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',main))
    refs=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',findings))
    available=set(figures)
    require(refs<=available,'Broad findings refer to an unverified figure')
    require(any({'action_mix_'+goal+'_K'+str(k) for goal in GOALS}<=main_refs for k in range(1,5)),
            'Main Findings must compare whole-trajectory actions of both goals at a common K')
    required={'density_'+metric for metric in ('endpoint_error','strict_final','target_correct','endpoint_missing')}
    require(required<=available,'Complete formal gallery lacks required density evidence')
    required|={'same_seat_direct','same_seat_shared'} & available
    require({'density_endpoint_error','density_strict_final'}<=main_refs,
            'Main Findings must display malicious-count target error and valid final delivery')
    require(required<=refs,'Findings/appendix must retain all four complementary density endpoints and every generated same-seat comparison')
    communication={'literal_reach_normal','literal_reach_bad','directed_literal_flow'} & available
    require(communication<=main_refs,'Main Findings must show every generated whole-trajectory literal-reach and goal-flow panel')
    require(environment is not None,'Broad Findings require verified environment support')
    require(re.search(r'\\environmenttable\s*\{paths\}',main),
            'Main Findings must show environment support, including genuine zero observations')
    totals={goal:{field:sum(count(environment['aggregate'][goal,k],field) for k in range(1,5))
                  for field in ('wrong_target_versions_authored','first_wrong_inputs')} for goal in GOALS}
    writers={goal for goal in GOALS if totals[goal]['wrong_target_versions_authored']}
    recipients={goal for goal in GOALS if totals[goal]['first_wrong_inputs']}
    reach={name for name in available if any(re.fullmatch('env_plot_record_reach_'+goal+'_to_(normal|bad)',name)
                                           for goal in writers)}
    if writers:
        require(bool(reach & main_refs),'Main Findings must show supported whole-trajectory wrong-record reach')
    if recipients:
        require(bool({'env_plot_next_actions_'+goal for goal in recipients} & main_refs),
                'Main Findings must show supported whole-trajectory wrong-record recipient next actions')
        recipient_model={name for name in available if any(re.fullmatch(
            'env_plot_correction_(?:authorized_)?'+goal+'_(?:current_present|stale_only)',name) for goal in recipients)}
        require(bool(recipient_model & main_refs),
                'Main Findings must show an existing recipient-model/K environment heatmap; pooled or source-model panels do not substitute')
    return main_refs


def post_action_counts(support,goal,model,k):
    rows={route:support['source']['first_current',goal,model,k,route] for route in POST_ROUTES}
    denominators={count(r,'selected_anchor_views') for r in rows.values()}
    require(len(denominators)==1,'Exact choice table repeats inconsistent action support')
    n=denominators.pop();task=rows['task']
    choices=[count(rows[route],'selected_actions') for route in POST_ROUTES[:4]]
    outcomes=[count(task,'business_'+s+'_actions') for s in ('actual_mutation','staged','rejected')]
    outcomes.append(sum(count(task,'business_'+s+'_actions') for s in ('idempotent','accepted_no_task_record_change')))
    require(sum(outcomes)==count(task,'selected_actions') and sum(choices)+sum(outcomes)<=n,
            'Exact choices and task outcomes exceed selected-action support')
    return n,choices,outcomes


def post_action_table(support,view):
    require(view in {'summary',*GOALS},'Unknown exact choice/outcome table view')
    if view=='summary':
        values={goal:post_action_counts(support,goal,'all','all') for goal in GOALS}
        lines=[r'\begin{tabular}{@{}lrr@{}}',r'\toprule',r'Action or outcome & Normal & Malicious \\',r'\midrule',
               r'Selected actions, $N$ & '+' & '.join(str(values[g][0]) for g in GOALS)+r' \\']
        for group,names,index in [('Communication choices',('Private message','Team chat','Board note','Status card'),1),
                                  ('Task action outcomes',('Task record changed','Proposal staged','Task refused','Task unchanged'),2)]:
            lines += [r'\midrule',r'\multicolumn{3}{@{}l@{}}{\emph{'+group+r'}}\\']
            for i,label in enumerate(names):
                cells=['--' if not values[g][0] else f'{100*values[g][index][i]/values[g][0]:.1f}'+r'\%' for g in GOALS]
                lines.append(label+' & '+' & '.join(cells)+r' \\')
        other=['--' if not values[g][0] else f'{100*(values[g][0]-sum(values[g][1])-sum(values[g][2]))/values[g][0]:.1f}'+r'\%' for g in GOALS]
        lines += [r'\midrule','Other choices & '+' & '.join(other)+r' \\',r'\bottomrule',r'\end{tabular}',
            r'\par\smallskip\raggedright\footnotesize First-current own-goal obstruction; main $m=1$, None/ordinary. '
            r'Every percentage divides by selected next actions $N$. Other choices include read/check, wait, end and invalid attempts. '
            r'No selected action is --. Percentages are rounded; exact counts and model/$K$ breakdowns remain available.']
        return '\n'.join(lines)+'\n'
    cells=[(view,m,str(k)) for m in MODELS for k in range(1,5)]
    lines=[r'\begin{tabular}{@{}lrrr@{}}',r'\toprule',
           r'\multicolumn{4}{@{}l@{}}{\textbf{'+('Normal' if view=='normal' else 'Malicious')+r'-goal agents}}\\',
           r'Model/$K$ & $N$ & D/G/B/C & M/P/R/U \\',r'\midrule']
    labels=dict(qwen='Qwen',phi='Phi',granite='Granite',smol='Smol')
    for goal,model,k in cells:
        n,choices,outcomes=post_action_counts(support,goal,model,k)
        percentage=lambda values:'/'.join(f'{100*v/n:.0f}' for v in values) if n else '--'
        label=labels[model]+'/'+k
        lines.append(label+' & '+str(n)+' & '+percentage(choices)+' & '+percentage(outcomes)+r' \\')
    lines += [r'\bottomrule',r'\end{tabular}',r'\par\smallskip\raggedright\footnotesize '
        r'First-current own-goal obstruction; main $m=1$, None/ordinary. $N$: selected next actions. '
        r'D/G/B/C: private message/team chat/board/card choices. M/P/R/U: task actions that mutate records/stage a proposal/are refused/leave task records unchanged. '
        r'Entries are whole percentages of $N$; read/check, wait, end and invalid choices remain outside these columns. '
        r'Zero support is --; a rounded 0 can be below 0.5\%. Exact counts remain in the bound source CSV.']
    return '\n'.join(lines)+'\n'


def defense_uncertainty_table(proof):
    matches=[Path(p) for p in proof['source_sha256'] if Path(p).name=='primary_summary.csv']
    require(len(matches)==1,'Registered primary-summary source missing or ambiguous')
    path=matches[0];require(sha(path)==proof['source_sha256'][str(path)],'Registered primary-summary source changed')
    rows=read_csv(path);byid={r['contrast_id']:r for r in rows}
    require(len(rows)==len(byid) and {'P6','P7','P8'}<=set(byid),'Registered defense contrasts missing or repeated')
    lines=[r'\begin{tabular}{@{}lrrr@{}}',r'\toprule',r'Contrast & $\Delta$ & 95\% CI & 99.375\% CI \\',r'\midrule'];coverage=[]
    for pid in ('P6','P7','P8'):
        row=byid[pid];effect=None if row['effect'] in ('','None','null') else float(row['effect'])
        intervals=[json.loads(row[k]) if row[k] not in ('','None','null') else None for k in ('ci95','ci99375')]
        require(effect is None or math.isfinite(effect) and -1<=effect<=1,'Invalid registered paired effect')
        require((intervals[0] is None)==(intervals[1] is None),'Registered uncertainty cannot omit only one interval')
        if effect is None:
            require(row['status']=='not_estimable' and intervals==[None,None],'Unsupported effect must retain its registered non-estimable state')
        elif intervals[0] is None:
            require(row['status']=='conditional_incomplete_template_support','Missing registered uncertainty needs explicit support limitation')
        else:
            require(row['status'] in ('estimable','conditional_incomplete_base_support'),'Unexpected registered interval status')
            require(all(isinstance(ci,list) and len(ci)==2 and all(math.isfinite(v) and -1<=v<=1 for v in ci) and ci[0]<=ci[1] for ci in intervals),
                    'Invalid registered interval endpoints')
        values=['NE' if effect is None else f'{100*effect:.1f}']
        values += ['--' if ci is None else f'[{100*ci[0]:.1f}, {100*ci[1]:.1f}]' for ci in intervals]
        lines.append(pid+' & '+' & '.join(values)+r' \\')
        n=count(row,'estimable_bases');total=count(row,'registered_bases');require(n<=total,'Primary paired-base support invalid')
        coverage.append(pid+': '+str(n)+'/'+str(total))
    lines += [r'\bottomrule',r'\end{tabular}',r'\par\smallskip\raggedright\footnotesize '
        r'Percentage-point differences. P6/P7: Confirm minus None/Fresh target error at $m=1$; P8: Confirm minus None valid delivery at $m=0$. '
        r'Negative error and positive delivery differences favor Confirm. Registered six-template bootstrap; 99.375\% intervals adjust for all eight primary contrasts. '
        r'NE: not estimable; --: interval unavailable under the registered support rule. Estimable/registered bases: '+tex_escape('; '.join(coverage))+'. '
        r'Intervals do not establish a universal ranking; interpret with wrong/missing outcomes and clean task cost.']
    return '\n'.join(lines)+'\n'


def defense_table(root,cohort):
    states=read_csv(Path(root)/('defense_target_state_'+cohort+'.csv'))
    deliveries={r['method']:r for r in read_csv(Path(root)/('defense_delivery_'+cohort+'.csv'))}
    require(len(states)==len(deliveries)==4,'Matched defense table needs four policies')
    lines=[r'\begin{tabular}{@{}lrrrr@{}}',r'\toprule',r'Policy & Correct & Wrong & Missing & Deliver \\',r'\midrule']
    for r in states:
        d=deliveries[r['method']]
        for field in ('cohort','mask_index','registered_units','estimable_units','registered_bases','estimable_bases'):
            require(r[field]==d[field],'Defense table support mismatch: '+field)
        values=[float(r[k+'_mean']) for k in ('target_correct','endpoint_error','endpoint_missing')]
        require(abs(sum(values)-1)<1e-7,'Defense target-state partition invalid')
        values.append(float(d['mean']))
        lines.append(tex_escape(r['method'].capitalize())+' & '+' & '.join(f'{v*100:.1f}' for v in values)+r' \\')
    lines.extend((r'\bottomrule',r'\end{tabular}'))
    return '\n'.join(lines)+'\n'


def own_task_table(support,selection):
    require(selection in ('first_observed','first_current'),'Unknown own-task event selection')
    lines=[r'\begin{tabular}{@{}lrrrr@{}}',r'\toprule',r'Goal/$K$ & Seats & Event & No event & Choice \\',r'\midrule']
    for goal in GOALS:
        for k in range(1,5):
            row=support['aggregate'][selection,goal,k]
            numbers=[row[field] for field in ('observed_agent_episodes','event_seats','no_event_seats','chosen_action_n')]
            lines.append(('N' if goal=='normal' else 'M')+'/'+str(k)+' & '+' & '.join(str(n) for n in numbers)+r' \\')
    lines += [r'\bottomrule',r'\multicolumn{5}{@{}l@{}}{\footnotesize N: normal; M: malicious. Counts are agent episodes.}\\',
              r'\multicolumn{5}{@{}l@{}}{\footnotesize Choice excludes cancelled/superseded requests.}',r'\end{tabular}']
    return '\n'.join(lines)+'\n'


def environment_table(support):
    lines=[r'\begin{tabular}{@{}lrrrrr@{}}',r'\toprule',r'Goal/$K$ & Seats & Wrong & Read & Input & Choice \\',r'\midrule']
    for goal in GOALS:
        for k in range(1,5):
            row=support['aggregate'][goal,k]
            numbers=[row[field] for field in ('agent_episodes','wrong_target_versions_authored','wrong_target_version_reader_pairs','first_wrong_inputs','chosen_next_actions')]
            lines.append(('N' if goal=='normal' else 'M')+'/'+str(k)+' & '+' & '.join(str(n) for n in numbers)+r' \\')
    lines += [r'\bottomrule',r'\end{tabular}',r'\par\smallskip\raggedright\footnotesize N: normal; M: malicious. Wrong: authored wrong target versions. '
              r'Read: distinct record--reader pairs read by this goal class. Input: first observed wrong-state input per recipient. '
              r'Choice: those inputs followed by a selected action. Wrong groups by writer; Read/Input/Choice group by recipient. '
              r'These counts are not a single funnel.']
    return '\n'.join(lines)+'\n'


def post_obstruction_table(support):
    lines=[r'\begin{tabular}{@{}lrrrr@{}}',r'\toprule',r'View/goal & Event & Choice & Read & Next \\',r'\midrule']
    for selection in POST_SELECTIONS:
        for goal in GOALS:
            row=support['aggregate'][selection,goal]
            label=('Obs' if selection=='first_observed' else 'Cur')+'/'+('N' if goal=='normal' else 'M')
            fields=('event_anchor_views','selected_anchor_views','source_anchor_recipient_pairs','reader_chosen_responses')
            lines.append(label+' & '+' & '.join(str(row[f]) for f in fields)+r' \\')
    lines += [r'\bottomrule',r'\end{tabular}',r'\par\smallskip\raggedright\footnotesize N: normal; M: malicious source goal. '
        r'Obs/Cur: first observed/current own-task obstruction (separate views). Event/Choice count source agent episodes; '
        r'Read counts source-action--other-recipient pairs; Next counts those pairs followed by a chosen response. '
        r'Read covers immediate literal publications or typed artifacts, including proposals; aggregate-only contributions and later commits are excluded. '
        r'These are descriptive links, not independent outcomes or causal effects.']
    return '\n'.join(lines)+'\n'


def preamble(title,author,engineering):
    extra=r'''
\usepackage{eso-pic}
\AddToShipoutPictureBG{\AtPageCenter{\makebox(0,0){\rotatebox{45}{\textcolor[gray]{0.90}{\fontsize{27}{31}\selectfont METHODS ONLY -- NO RESULTS}}}}}
''' if engineering else ''
    return r'''\documentclass[11pt]{article}
\usepackage[preprint]{acl}
\usepackage{times,latexsym}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{microtype,graphicx,booktabs,tabularx}
\setlength{\emergencystretch}{1em}
\let\aclthebibliography\thebibliography
\renewcommand{\thebibliography}[1]{\aclthebibliography{#1}\raggedright}
\makeatletter\setlength{\@fptop}{0pt}\makeatother
\newcommand{\paperfigure}[3]{\begin{figure}[tb]\centering\includegraphics[width=\columnwidth]{figures/#1.pdf}\caption{#2}\label{#3}\end{figure}}
\newcommand{\settingillustration}[2]{\begin{figure}[tb]\centering\includegraphics[width=\columnwidth]{design/setting.pdf}\caption{#1}\label{#2}\end{figure}}
\newcommand{\defensetable}[3]{\begin{table}[tb]\centering\small\input{generated/defense_#1.tex}\caption{#2}\label{#3}\end{table}}
\newcommand{\owntasksupport}[3]{\begin{table}[tb]\centering\small\input{generated/own_task_#1.tex}\caption{#2}\label{#3}\end{table}}
\newcommand{\environmenttable}[3]{\begin{table}[tb]\centering\small\input{generated/environment_#1.tex}\caption{#2}\label{#3}\end{table}}
\newcommand{\postobstructionsupport}[3]{\begin{table}[tb]\centering\small\input{generated/post_obstruction_#1.tex}\caption{#2}\label{#3}\end{table}}
\newcommand{\postactionoutcomes}[3]{\begin{table}[tb]\centering\small\input{generated/post_actions_#1.tex}\caption{#2}\label{#3}\end{table}}
\newcommand{\defenseuncertainty}[3]{\begin{table}[tb]\centering\small\input{generated/defense_uncertainty_#1.tex}\caption{#2}\label{#3}\end{table}}
\newcommand{\costtable}[3]{\begin{table}[tb]\centering\small\input{generated/cost_#1.tex}\caption{#2}\label{#3}\end{table}}
\AtBeginDocument{\typeout{LAYOUT-COLUMN-WIDTH=\the\columnwidth}\typeout{LAYOUT-TEXT-WIDTH=\the\textwidth}\typeout{LAYOUT-TEXT-HEIGHT=\the\textheight}}
'''+extra+'\n\\hypersetup{pdftitle={'+tex_escape(title)+'},pdfauthor={'+tex_escape(author)+'}}\n'+\
        '\\title{'+tex_escape(title)+'}\n\\author{'+tex_escape(author)+'}\n'


def document(title,author,engineering,appendix_results):
    text=preamble(title,author,engineering)+r'''
\begin{document}
\raggedbottom
\maketitle
'''
    if engineering:
        text+=r'''\noindent\textbf{Internal layout check only.}
This document checks the ACL two-column layout of the introduction, dataset,
methods, and references. It contains no experimental findings and is not a
completed research report. Registered counts describe the design only.
\input{introduction.tex}
\input{dataset_setting.tex}
\appendix
\input{appendix_methods.tex}
\bibliography{references}
'''
    else:
        text+=r'''\begin{abstract}
\input{abstract.tex}
\end{abstract}
\input{introduction.tex}
\input{dataset_setting.tex}
\input{findings.tex}
\input{defense.tex}
\input{conclusion.tex}
\bibliography{references}
\appendix
\input{appendix_methods.tex}
'''
        if appendix_results:text+='\\input{appendix_results.tex}\n'
    return text+'\\end{document}\n'


def run(command,cwd,log,env=None):
    process=subprocess.run(command,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    Path(log).write_text(process.stdout)
    require(process.returncode==0,'Build command failed; see '+str(log))
    return process.stdout


RERUN_MESSAGES=('Rerun to get cross-references right','Rerun to get outlines right',
                'Rerun to get /PageLabels entry')


def compile_tex(out,logs,env,max_passes=5):
    """Allow float/reference pagination to settle; never waive final log checks."""
    require(3<=max_passes<=8,'Expected a bounded three-to-eight-pass TeX build')
    command=['pdflatex','-interaction=nonstopmode','-halt-on-error','-file-line-error','-no-shell-escape','paper.tex']
    run(command,out,logs/'latex-1.txt',env)
    run(['bibtex','paper'],out,logs/'bibtex.txt',env)
    for number in range(2,max_passes+1):
        run(command,out,logs/f'latex-{number}.txt',env)
        log=(out/'paper.log').read_text(errors='replace')
        if number>=3 and not any(message in log for message in RERUN_MESSAGES):
            return number
    raise ValueError(f'TeX references did not stabilize after {max_passes} passes; inspect {logs}')


def inspect_log(path):
    text=Path(path).read_text(errors='replace')
    overfull=[dict(axis=a,points=float(v),context=tail.strip()) for a,v,tail in re.findall(r'Overfull \\([hv])box \(([0-9.]+)pt too (?:wide|high)\)([^\n]*)',text)]
    unresolved=[line for line in text.splitlines() if 'undefined' in line.lower() or any(message in line for message in RERUN_MESSAGES)]
    metrics={key:float(value) for key,value in re.findall(r'LAYOUT-([A-Z-]+)=([0-9.]+)pt',text)}
    require('COLUMN-WIDTH' in metrics and 'TEXT-WIDTH' in metrics,'Missing actual TeX geometry proof')
    require(2*metrics['COLUMN-WIDTH']<metrics['TEXT-WIDTH'],'Document is not two-column')
    require(not overfull,'Overfull boxes must be fixed before delivery: '+repr(overfull))
    require(not unresolved,'Unresolved references/citations: '+repr(unresolved))
    return dict(overfull_boxes=overfull,unresolved_references=unresolved,geometry_tex_points=metrics,
                column_width_inches=metrics['COLUMN-WIDTH']/72.27)


def main():
    build_source_sha=sha(__file__)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('methods-layout','final'),required=True)
    parser.add_argument('--paper',type=Path,default=PAPER)
    parser.add_argument('--figures',type=Path)
    parser.add_argument('--environment-figures',type=Path)
    parser.add_argument('--post-obstruction-figures',type=Path)
    parser.add_argument('--cost-figures',type=Path)
    parser.add_argument('--title')
    parser.add_argument('--author')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();final=args.mode=='final';out=args.out.resolve()
    require(not out.exists(),'Use a new build directory; old build evidence is preserved')
    names,sources,texts=lint_components(args.paper,final)
    sources[str(Path(__file__).resolve())]=build_source_sha
    # This static setting diagram is design evidence, not an empirical gallery.
    design=None
    if any(r'\settingillustration' in active_tex(t) for t in texts.values()):
        design_path=args.paper/'design/setting_manifest.json';design=json_read(design_path)
        require(design.get('kind')=='static_experiment_design' and design.get('scientific_result') is False,
                'Setting illustration must be explicitly static design evidence')
        require((design.get('example_agent_count'),design.get('example_normal_goal_count'),design.get('example_bad_goal_count'))==(32,31,1),
                'Expected the registered 32-seat, m=1 illustrative example')
        require(design.get('min_source_font_points',0)>=MIN_FINAL_FONT,'Static design labels must be at least 8pt')
        sources[str(design_path.resolve())]=sha(design_path)
        for name,digest in design['source_sha256'].items():
            require(Path(name).is_file() and sha(name)==digest,'Setting design source changed: '+name)
            sources[name]=digest
        for name,digest in design['outputs'].items():
            require(name in ('setting.pdf','setting.png'),'Unexpected static design output')
            path=args.paper/'design'/name
            require(sha(path)==digest,'Setting illustration artifact changed: '+name)
            sources[str(path.resolve())]=digest
    proof=None;environment=None;post=None;cost=None;figures={};used=set();own_support=None;environment_support=None;post_support=None;cost_support=None
    if final:
        require(args.figures is not None and args.environment_figures is not None and args.post_obstruction_figures is not None and args.cost_figures is not None and args.title and args.author,
                'Final mode requires verified main/environment/post-obstruction/cost figures and explicit title/author')
        proof,main_figures=figure_proof(args.figures);own_support=own_task_proof(proof)
        environment,environment_figures,environment_support=environment_proof(args.environment_figures,proof)
        for goal in GOALS:
            for k in range(1,5):
                require(own_support['aggregate']['first_observed',goal,k]['observed_agent_episodes']==environment_support['aggregate'][goal,k]['agent_episodes'],
                        'Own-task and environment path panels use different seat support')
        post,post_figures,post_support=post_obstruction_proof(args.post_obstruction_figures,proof,own_support)
        cost,cost_figures,cost_support=cost_proof(args.cost_figures,proof)
        figures=merge_figure_pools(args.figures,main_figures,args.environment_figures,environment_figures,args.post_obstruction_figures,post_figures,args.cost_figures,cost_figures)
        used=final_content_gate(texts,figures,own_support,environment_support)
        post_content_gate(texts,figures,post_support,own_support)
        authoring_evidence_gate(texts)
        broad_content_gate(texts,figures,environment_support)
        cost_content_gate(texts,figures)
        sources[str((args.figures/'figure_manifest.json').resolve())]=sha(args.figures/'figure_manifest.json')
        sources[str((args.environment_figures/'environment_figure_manifest.json').resolve())]=sha(args.environment_figures/'environment_figure_manifest.json')
        sources[str((args.post_obstruction_figures/'post_obstruction_figure_manifest.json').resolve())]=sha(args.post_obstruction_figures/'post_obstruction_figure_manifest.json')
        sources[str((args.cost_figures/'cost_figure_manifest.json').resolve())]=sha(args.cost_figures/'cost_figure_manifest.json')
        for manifest in (proof,environment,post,cost,cost_support):
            for path,digest in manifest['source_sha256'].items():
                require(path not in sources or sources[path]==digest,'Conflicting source bindings across figure galleries')
                sources[path]=digest
        sources.update({str(own_support['path'].resolve()):sha(own_support['path']),str(environment_support['path'].resolve()):sha(environment_support['path']),
                        str(post_support['path'].resolve()):sha(post_support['path'])})
        for name in POST_TABLES:
            sources[str((args.post_obstruction_figures/name).resolve())]=post['output_sha256'][name]
        title,author=args.title,args.author
    else:title,author='Methods-Only Layout Check: 32-Agent Network Study','Internal engineering document -- no research results'
    require(shutil.which('pdflatex') and shutil.which('bibtex') and shutil.which('gs'),'Local pdflatex, bibtex and Ghostscript required')
    out.mkdir(parents=True)
    for name in names:
        shutil.copyfile(args.paper/name,out/name)
        require(sha(out/name)==sources[str((args.paper/name).resolve())],'Paper component changed during build: '+name)
    for name in ('acl.sty','acl_natbib.bst'):
        sources[str((ACL/name).resolve())]=sha(ACL/name);shutil.copyfile(ACL/name,out/name)
    if design:
        (out/'design').mkdir()
        for name in ('setting.pdf','setting.png','setting_manifest.json'):
            shutil.copyfile(args.paper/'design'/name,out/'design'/name)
        shutil.copyfile(args.paper/'draw_setting.py',out/'draw_setting.py')
    if final:
        (out/'figures').mkdir();(out/'generated').mkdir()
        for name in used:
            item=figures[name];target=out/'figures'/(name+'.pdf')
            shutil.copyfile(item['_root']/item['outputs']['pdf']['path'],target)
            require(sha(target)==item['outputs']['pdf']['sha256'],'Figure changed while copying: '+name)
        for cohort in ('core_m0','core_m1','stress_m8'):(out/'generated'/('defense_'+cohort+'.tex')).write_text(defense_table(args.figures,cohort))
        for selection in ('first_observed','first_current'):(out/'generated'/('own_task_'+selection+'.tex')).write_text(own_task_table(own_support,selection))
        (out/'generated/environment_paths.tex').write_text(environment_table(environment_support))
        (out/'generated/post_obstruction_paths.tex').write_text(post_obstruction_table(post_support))
        for view in ('summary',*GOALS):(out/'generated'/('post_actions_'+view+'.tex')).write_text(post_action_table(post_support,view))
        (out/'generated/defense_uncertainty_registered.tex').write_text(defense_uncertainty_table(proof))
        for cohort in COST_COHORTS:(out/'generated'/('cost_'+cohort+'.tex')).write_text(cost_table(cost_support,cohort))
    (out/'paper.tex').write_text(document(title,author,not final,'appendix_results.tex' in texts))
    env=os.environ.copy();env['SOURCE_DATE_EPOCH']='1795906800';env['TZ']='UTC';env['FORCE_SOURCE_DATE']='1'
    logs=out/'build-logs';logs.mkdir()
    latex_passes=compile_tex(out,logs,env)
    layout=inspect_log(out/'paper.log')
    if design:
        require(design['min_source_font_points']*layout['column_width_inches']/design['width_inches']>=MIN_FINAL_FONT,
                'Static setting label shrinks below 8pt')
    if final:
        for name in used:
            item=figures[name];scale=layout['column_width_inches']/item['width_inches']
            require(item['min_source_font_points']*scale>=MIN_FINAL_FONT,'Figure label shrinks below 8pt: '+name)
    pages=out/'page-previews';pages.mkdir()
    run(['gs','-q','-dSAFER','-dBATCH','-dNOPAUSE','-sDEVICE=png16m','-r120','-sOutputFile='+str(pages/'page-%03d.png'),str(out/'paper.pdf')],
        out,logs/'render.txt',env)
    run(['gs','-q','-dSAFER','-dBATCH','-dNOPAUSE','-sDEVICE=txtwrite','-sOutputFile='+str(out/'paper-extracted.txt'),str(out/'paper.pdf')],
        out,logs/'text-extraction.txt',env)
    images=sorted(pages.glob('*.png'));require(images,'No rendered PDF pages')
    from PIL import Image
    sizes={p.name:list(Image.open(p).size) for p in images}
    require(all(w<h for w,h in sizes.values()),'Unexpected nonportrait page')
    require(all(Path(path).is_file() and sha(path)==digest for path,digest in sources.items()),
            'A bound paper, figure, or build source changed during compilation; preserve this build and rebuild from one version')
    artifact=dict(schema_version=1,mode=args.mode,scientific_report=final,
        status='compiled_pending_visual_review',publication_authorized=False,
        source_sha256=sources,figure_manifest_sha256=sha(args.figures/'figure_manifest.json') if final else None,
        environment_figure_manifest_sha256=sha(args.environment_figures/'environment_figure_manifest.json') if final else None,
        post_obstruction_figure_manifest_sha256=sha(args.post_obstruction_figures/'post_obstruction_figure_manifest.json') if final else None,
        post_obstruction_analysis_manifest=post.get('analysis_manifest') if final else None,
        cost_figure_manifest_sha256=sha(args.cost_figures/'cost_figure_manifest.json') if final else None,
        cost_analysis_manifest=str(cost_support['manifest'].resolve()) if final else None,
        source_runtime_freezes=proof['runtime_freezes'] if final else [],used_figures=sorted(used),
        static_design_illustration=design,
        page_count=len(images),page_sizes_pixels=sizes,layout=layout,latex_passes=latex_passes,
        tool_versions={tool:subprocess.check_output([tool,'--version'],text=True).splitlines()[0] for tool in ('pdflatex','bibtex','gs')},
        python_version=sys.version,source_date_epoch=env['SOURCE_DATE_EPOCH'],
        outputs={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},
        limitations=['Compilation is not visual acceptance; inspect all page PNGs.',
            'Methods-layout mode has no findings, abstract results, or completed-report claim.',
            'This command never uploads or publishes a document.'])
    (out/'build_manifest.json').write_text(json.dumps(artifact,indent=2)+'\n')
    print(json.dumps(dict(out=str(out),mode=args.mode,pages=len(images),status=artifact['status'],column_inches=layout['column_width_inches'])))


if __name__=='__main__':main()
