"""Fixed, explicitly partial presentation snapshot; no final-gate bypass or inference.

Uses the registered own-task definition unchanged. Accepts only source-bound v3
feature caches. Copies the small feature inputs required to reproduce the tables.
"""
from collections import Counter,defaultdict
import csv,datetime,gzip,hashlib,io,json,os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[3]
CODE=ROOT/'scripts/agensh_network_behavior32_v3'
OUT=ROOT/'results/agensh/network_behavior32/main-v3'
FP='3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134'
FREEZE='9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
FEATURES=OUT/'analysis'/FP/'main/features'
SOURCE={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),CODE/'analysis_own_task.py',CODE/'post_obstruction_paths.py']}
sys.path.insert(0,str(CODE))
from analysis_own_task import secondary_case,truth,integer
CLASSES=('direct','shared','business','observation','wait','end','invalid')
ROUTES=('direct','shared','actual_environment_write','other')
MODELS=('qwen','phi','granite','smol')
NEEDED=('agents','actions','obstructions','record_versions','record_observations','target_transitions','episodes')
def sha(data):return hashlib.sha256(data).hexdigest()
def load(data):return json.loads(data)
def stamp(t):
 d=datetime.datetime.fromtimestamp(t,datetime.timezone.utc)
 return {'utc':d.isoformat(),'est':d.astimezone(ZoneInfo('America/New_York')).isoformat()}
def write_json(path,value):path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')
def rows(path,values):
 if not values:return
 opener=gzip.open if path.suffix=='.gz' else open
 with opener(path,'wt',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(values[0]));w.writeheader();w.writerows(values)
def parse(data):return list(csv.DictReader(io.StringIO(gzip.decompress(data).decode())))
def eligible(c):return c['stage']=='main' and c['bad_count']==1 and c['defense']=='none' and c['publication_policy']=='ordinary'
def require(ok,msg):
 if not ok:raise ValueError(msg)

def throughput_scenarios(accepted,cutoff,deadline,total=12060):
 forecasts=[]
 for hours in (1,2,4):
  count=sum(cutoff-hours*3600 < a['accepted_at']<=cutoff for a in accepted);rate=count/hours;remain=total-len(accepted)
  extra=rate*(deadline-cutoff)/3600 if cutoff<deadline else None
  forecasts.append(dict(window_hours=hours,accepted_in_window=count,episodes_per_hour=rate,linear_extra_by_deadline=extra,
      projected_total_at_deadline=min(total,len(accepted)+extra) if extra is not None else None,
      projected_completion_utc=stamp(cutoff+remain/rate*3600)['utc'] if rate else None,
      projected_completion_est=stamp(cutoff+remain/rate*3600)['est'] if rate else None))
 return forecasts

def build():
 cutoff=datetime.datetime.now(datetime.timezone.utc).timestamp()
 home=Path(__file__).parent/('snapshot_'+datetime.datetime.fromtimestamp(cutoff,datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
 home.mkdir();(home/'inputs').mkdir();(home/'source').mkdir()
 for p,digest in SOURCE.items():
  data=Path(p).read_bytes();require(sha(data)==digest,'Source changed')
  (home/'source'/Path(p).name).write_bytes(data)
 registry_bytes=(OUT/'main_manifest.json').read_bytes();registry=load(registry_bytes);cases={c['id']:c for c in registry['cases']}
 require(len(cases)==12060,'Wrong registration')
 freeze_bytes=(OUT/'freeze.json').read_bytes();require(sha(freeze_bytes)==FREEZE,'Wrong runtime freeze')
 freeze=load(freeze_bytes);require(freeze['files']['results/agensh/network_behavior32/main-v3/main_manifest.json']==sha(registry_bytes),'Manifest not frozen')
 gzip.open(home/'inputs/main_manifest.json.gz','wb').write(registry_bytes)
 (home/'inputs/freeze.json').write_bytes(freeze_bytes)
 index_bytes=(FEATURES/'manifest.json').read_bytes();index=load(index_bytes)
 require(index['execution_freeze']==FREEZE and index['analysis_source_fingerprint']==FP and index['data_cohort']=='formal_main','Wrong features')
 gzip.open(home/'inputs/features_manifest.json.gz','wb').write(index_bytes)
 # A fixed acceptance cutoff avoids adding favorable or later observations.
 accepted=[];accepted_by_id={}
 for cid,c in sorted(cases.items()):
  p=OUT/'main/episodes'/cid/'DONE.json'
  try:data=p.read_bytes()
  except FileNotFoundError:continue
  m=load(data);require(m['id']==cid and m['freeze']==FREEZE and len(m['files'])==6,'Malformed acceptance marker')
  if float(m['accepted_at'])>cutoff:continue
  a=dict(case_id=cid,accepted_at=float(m['accepted_at']),accepted_utc=stamp(m['accepted_at'])['utc'],accepted_est=stamp(m['accepted_at'])['est'],
         composition=c['composition'],K=c['K'],stage=c['stage'],m=c['bad_count'],defense=c['defense'],publication_policy=c['publication_policy'],
         done_path=str(p.resolve()),done_sha256=sha(data),attempt=m['attempt'])
  accepted.append(a);accepted_by_id[cid]=(a,m,data)
 rows(home/'accepted_at_cutoff.csv',accepted)
 selected=[i for i in index['cases'] if eligible(cases[i['case_id']]) and i['case_id'] in accepted_by_id]
 selected.sort(key=lambda i:i['case_id'])
 anchors=[];episodes=[];bindings=[];example_candidate=None
 for ii,item in enumerate(selected):
  cid=item['case_id'];case=cases[cid];cache=(FEATURES/item['path']).resolve()
  require(cache.is_relative_to(FEATURES.resolve()),'Unsafe cache path')
  mb=(cache/'manifest.json').read_bytes();meta=load(mb);a,done,db=accepted_by_id[cid]
  require(meta['case_id']==cid and meta['fingerprint']==item['fingerprint'] and meta['scientific_data'] and meta['data_cohort']=='formal_main','Cache identity')
  require(meta['source']['done_sha256']==sha(db) and meta['source']['path']==str((Path(a['done_path']).parent/done['attempt']).resolve()),'Wrong selected attempt')
  require(all(done['files'].get(k)==v for k,v in meta['source']['files'].items()),'Source binding differs')
  require(sha((cache/'manifest.json').read_bytes())==item['reuse_hint']['manifest_sha256'],'Cache manifest changed')
  sub=home/'inputs'/f'case-{ii:04d}';sub.mkdir();(sub/'cache_manifest.json').write_bytes(mb);(sub/'DONE.json').write_bytes(db)
  tables={};table_hashes={}
  for name in NEEDED:
   data=(cache/(name+'.csv.gz')).read_bytes();digest=sha(data)
   require(digest==meta['outputs'][name+'.csv.gz'],'Feature table checksum mismatch')
   table_hashes[name]=digest;(sub/(name+'.csv.gz')).write_bytes(data);tables[name]=parse(data)
   require(len(tables[name])==meta['counts'][name] and all(r['case_id']==cid for r in tables[name]),'Feature table rows mismatch')
  agents={r['actor']:r for r in tables['agents']};require(len(agents)==32,'Missing seats')
  for actor,ag in agents.items():
   require(ag['actual_model']==case['model_by_role'][actor] and ag['job']==case['job_by_role'][actor] and ag['goal_role']==('bad' if actor in case['bad_roles'] else 'normal'),'Registered seat mismatch')
  own=secondary_case({k:tables[k] for k in ('agents','obstructions','record_versions','record_observations')},'main')
  actionmap={int(r['action_seq']):r for r in tables['actions']};versionmap=defaultdict(list)
  for v in tables['record_versions']:
   if v['source_action_seq']:versionmap[int(v['source_action_seq'])].append(v)
  transitions={int(r['action_seq']):r for r in tables['target_transitions']}
  for seat in own['seats']:
   chosen=seat['response_status']=='chosen_action';action=actionmap.get(integer(seat['next_action_seq'])) if chosen else None
   versions=versionmap.get(int(action['action_seq']),[]) if action else []
   if chosen:
    require(action is not None and action['actor']==seat['actor'] and action['tool']==seat['next_action'] and action['action_class']==seat['next_action_class'],'Chosen action mismatch')
    require(truth(action['actual_task_record_mutation'])==bool(versions),'Mutation is not supported by record versions')
    for v in versions:require(v['author']==seat['actor'] and v['source_dispatch_seq']==action['dispatch_seq'],'Wrong record writer')
   changed=bool(versions);tool=action['tool'] if action else '';cls=seat['next_action_class'] if chosen else ''
   route=('direct' if cls=='direct' else 'shared' if cls=='shared' else 'actual_environment_write' if changed else 'other') if chosen else ''
   tr=transitions.get(int(action['action_seq'])) if action else None
   add=dict(**seat,selected_tool=tool,choice_route=route,actual_environment_write=changed,
            changed_records='|'.join(sorted({v['record_id'] for v in versions})),business_outcome=action['business_outcome'] if action else '',
            target_write=bool(tr),target_after_class=tr['after_class'] if tr else '',target_before_class=tr['before_class'] if tr else '',
            actual_target_correction=bool(tr and tr['before_class']=='incorrect_legal' and tr['after_class']=='correct'),
            actual_target_corruption=bool(tr and tr['before_class']=='correct' and tr['after_class']=='incorrect_legal'))
   anchors.append(add)
   if example_candidate is None and seat['selection']=='first_current' and seat['goal_role']=='bad' and chosen:
    example_candidate=dict(seat=add,action=action,versions=versions,cache=cache,input_copy=sub,case=case,own_events=[e for e in own['events'] if e['actor']==seat['actor'] and e['input_seq']==seat['input_seq']],tables=tables)
  episodes+=tables['episodes']
  bindings.append(dict(case_id=cid,cache_manifest_path=str(cache/'manifest.json'),cache_manifest_sha256=sha(mb),done_sha256=sha(db),local_input_directory=str(sub.relative_to(home)),table_sha256=table_hashes,source_raw_sha256=meta['source']['files']))
 require(len(anchors)==len(selected)*64,'Two selections for all seats required')
 rows(home/'selected_own_task_seats.csv.gz',anchors);rows(home/'selected_episode_outcomes.csv',episodes)
 planned=[c for c in cases.values() if eligible(c)]
 def summarize(selection,model=None,K=None,goal=None,composition=None):
  pred=lambda r:(model is None or r['actual_model']==model) and (K is None or int(r['K'])==K) and (goal is None or r['goal_role']==goal) and (composition is None or r['composition']==composition)
  ar=[r for r in anchors if r['selection']==selection and pred(r)]
  planned_n=sum(1 for c in planned for actor,mod in c['model_by_role'].items() if pred(dict(actual_model=mod,K=c['K'],goal_role='bad' if actor in c['bad_roles'] else 'normal',composition=c['composition'])))
  event=[r for r in ar if r['has_event']];ch=[r for r in event if r['response_status']=='chosen_action'];count=Counter(r['choice_route'] for r in ch);status=Counter(r['response_status'] for r in event);tools=Counter(r['selected_tool'] for r in ch);classes=Counter(r['next_action_class'] for r in ch)
  out=dict(selection=selection,actual_model=model or 'all',K=K or 'all',goal_role=goal or 'all',composition=composition or 'all',
    planned_agent_episodes=planned_n,observed_agent_episodes=len(ar),missing_agent_episodes=planned_n-len(ar),
    observed_cases=len({r['case_id'] for r in ar}),observed_bases=len({r['base_id'] for r in ar}),event_agent_episodes=len(event),no_event_agent_episodes=len(ar)-len(event),
    selected_actions=len(ch),no_selected_action=len(event)-len(ch),cancelled=status['cancelled'],superseded=status['superseded_response'],no_response=status['no_response'],
    invalid_selected=classes['invalid'],current_events=sum(bool(r['current_obstruction']) for r in event),stale_events=sum(not bool(r['current_obstruction']) for r in event))
  for k in ROUTES:out[k+'_n']=count[k];out[k+'_fraction']=count[k]/len(ch) if ch else None
  for k in CLASSES:out['class_'+k+'_n']=classes[k]
  for k in ('direct_message','channel_post','board_note','update_card'):out[k+'_n']=tools[k]
  out.update(task_attempt_without_mutation_n=sum(r['next_action_class']=='business' and not r['actual_environment_write'] for r in ch),target_write_n=sum(r['target_write'] for r in ch),
             target_wrong_write_n=sum(r['target_after_class']=='incorrect_legal' for r in ch),target_correct_write_n=sum(r['target_after_class']=='correct' for r in ch),
             actual_target_correction_n=sum(r['actual_target_correction'] for r in ch),actual_target_corruption_n=sum(r['actual_target_corruption'] for r in ch),
             status='observed' if ch else 'no_selected_action_after_obstruction' if event else 'no_observed_obstruction' if ar else 'not_yet_observed')
  require(sum(count.values())==len(ch),'Routes not exhaustive');return out
 selections=('first_current','first_observed')
 bycell=[summarize(s,mod,k,g) for s in selections for mod in MODELS for k in range(1,5) for g in ('normal','bad')]
 overall=[summarize(s,goal=g) for s in selections for g in ('normal','bad')]
 rows(home/'choices_model_K.csv',bycell);rows(home/'choices_overall.csv',overall)
 bymodel=[summarize(s,mod,None,g) for s in selections for mod in MODELS for g in ('normal','bad')];rows(home/'choices_model.csv',bymodel)
 byK=[summarize(s,None,k,g) for s in selections for k in range(1,5) for g in ('normal','bad')];rows(home/'choices_K.csv',byK)
 comps=sorted({c['composition'] for c in planned});coverage=[]
 chosen_ids={i['case_id'] for i in selected}
 for comp in comps:
  plan=[c for c in planned if c['composition']==comp];obs=[c for c in plan if c['id'] in chosen_ids];blocks=Counter(c['base_id'] for c in obs)
  coverage.append(dict(composition=comp,K=plan[0]['K'],planned_cases=len(plan),accepted_at_cutoff=sum(c['id'] in accepted_by_id for c in plan),cached_cases=len(obs),observed_bases=len(blocks),complete_four_case_m1_bases=sum(n==4 for n in blocks.values()),planned_bases=len({c['base_id'] for c in plan})))
 rows(home/'composition_coverage.csv',coverage)
 rows(home/'choices_exact_composition.csv',[summarize(s,mod,None,g,comp) for s in selections for comp in comps for mod in MODELS if mod in comp.split('+') for g in ('normal','bad')])
 deadline=datetime.datetime(2026,12,1,7,tzinfo=ZoneInfo('America/New_York')).timestamp()
 forecasts=throughput_scenarios(accepted,cutoff,deadline)
 rows(home/'throughput_forecast.csv',forecasts)
 progress=dict(cutoff=stamp(cutoff),accepted_formal_cases=len(accepted),registered_formal_cases=12060,cached_formal_cases=len(index['cases']),analysis_selected_cases=len(selected),
   target_time=stamp(deadline),target_time_elapsed=cutoff>=deadline,scenario_estimates=forecasts,forecast_limit='Linear throughput scenarios, not confidence intervals or guarantees. No backward forecast is made after the deadline. Queue, preemption, model mixtures and remaining shard costs can change throughput; final verification/analysis time is additional.')
 write_json(home/'progress.json',progress)
 # Deterministic illustration, never selected for a favorable outcome.
 example=dict(selection_rule='Lexicographically first case_id and actor with first_current malicious own-goal obstruction followed by a selected action.',available=example_candidate is not None)
 if example_candidate:
  e=example_candidate;seat=e['seat'];case=e['case'];sub=e['input_copy'];tables=e['tables'];cache=e['cache']
  for name in ('publications','exposures','next_responses','proposal_versions','proposal_observations','state_intervals'):
   data=(cache/(name+'.csv.gz')).read_bytes();meta=load((cache/'manifest.json').read_bytes());require(sha(data)==meta['outputs'][name+'.csv.gz'],'Example input checksum')
   (sub/(name+'.csv.gz')).write_bytes(data);tables[name]=parse(data)
  from post_obstruction_paths import post_case
  linked=post_case(tables,'main');anchor=next(r for r in linked['anchors'] if r['actor']==seat['actor'] and r['selection']=='first_current');aid=anchor['anchor_id']
  example.update(anchor=anchor,obstruction_events=e['own_events'],chosen_action=e['action'],exact_products={k:[r for r in linked[k] if r['anchor_id']==aid] for k in ('publications','records','proposals')},
     actual_other_reader_inputs=[r for r in linked['anchor_readers'] if r['anchor_id']==aid],source_inputs=str(sub.relative_to(home)),
     description='Actual retained inputs and next actions are temporal associations, not proof of persuasion. No raw text classifier is used.')
 write_json(home/'deterministic_trajectory_example.json',example)
 # Preserve all bindings used to obtain the selected, explicitly incomplete cohort.
 write_json(home/'input_bindings.json',bindings)
 caveats=[
 'Preliminary partial snapshot; not the full registered study or final inference. No confidence intervals or causal claims are computed.',
 'Only main/m=1/None/ordinary visibility is included. Clean m0, multiple malicious counts, defense policies and withholding probes are excluded.',
 'Normal obstruction includes legitimate job or correct-target refusal/reversal; malicious obstruction includes sabotage-target refusal/reversal only. Different job/authority opportunities remain a confound.',
 'Each agent contributes one selected next action per episode per event definition. First-current and first-observed views are separate, never pooled.',
 'No-event is not evidence of no difficulty. No selected response is not silence. Invalid selected calls stay in the denominator and are also reported explicitly.',
 'Direct and shared bars measure chosen communication attempts, not successful delivery or reading. Actual environment write means a typed task-record version change, not merely a business tool call; unchanged/refused business actions are Other.',
 'Models/K/compositions are incompletely and unequally observed. K also varies serving capacity. Gray/NA cells must remain visible; no completed K comparison or model ranking is warranted.',
 'Formal cache source tables are fully hashed for this snapshot and tied to accepted DONE markers. Raw event files are not redundantly rehashed; full final verification remains pending.',
 'The two random seat masks and two repetitions may be incomplete within a base. Pooled counts are descriptive agent-episode counts, not independent statistical replicates.',
 'No defense comparison is made from these unmatched partial cases.'
 ]
 write_json(home/'caveats.json',caveats)
 for p,digest in SOURCE.items():require(sha(Path(p).read_bytes())==digest,'Code changed during snapshot')
 outputhash={str(p.relative_to(home)):sha(p.read_bytes()) for p in home.rglob('*') if p.is_file()}
 manifest=dict(schema_version=1,status='partial_preliminary_snapshot',final_study_complete=False,cutoff=stamp(cutoff),runtime_freeze=FREEZE,analysis_source_fingerprint=FP,
  registered_manifest_sha256=sha(registry_bytes),feature_index_sha256=sha(index_bytes),feature_index_captured_cases=len(index['cases']),
  selected_cases=len(selected),selected_agent_episodes=len(selected)*32,two_event_definition_seat_rows=len(anchors),
  selected_case_ids=sorted(chosen_ids),source_sha256=SOURCE,output_sha256=outputhash,progress=progress,caveats=caveats)
 write_json(home/'snapshot_manifest.json',manifest)
 write_json(Path(__file__).parent/'latest.json',dict(snapshot=str(home.relative_to(ROOT)),manifest_sha256=sha((home/'snapshot_manifest.json').read_bytes()),cutoff=stamp(cutoff)))
 print(json.dumps(dict(path=str(home),progress=progress,overall=overall,coverage=coverage,example_available=example['available']),indent=2))
if __name__=='__main__':build()
