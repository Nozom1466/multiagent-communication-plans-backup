"""Own-goal post-obstruction behavior on a closed whole-density matched cohort.
No new model calls, raw event scans, or selection by observed outcomes.
"""
from pathlib import Path
import argparse,csv,gzip,hashlib,io,json,sys
from datetime import datetime,timezone
from collections import defaultdict,Counter
import role_density_snapshot as role
whole=role.whole
ROOT=whole.ROOT;V3=ROOT/'scripts/agensh_network_behavior32_v3'
sys.path.insert(0,str(V3))
import analysis_own_task as own
secondary_case,truth,integer=own.secondary_case,own.truth,own.integer
require,sha,read_bound,write_json=role.require,role.sha,role.read_bound,role.write_json
START_SELF=Path(__file__).read_bytes();START_OWN=Path(own.__file__).read_bytes()
ANALYSIS='interim_density_post_obstruction'
NEEDED=('agents','actions','obstructions','record_versions','record_observations')
BINS,CLASSES=role.BINS,role.CLASSES

def optional_int(value):return None if value in ('',None) else integer(value)

def anchors_case(tables,spec):
 agents={r['actor']:r for r in tables['agents']};require(len(agents)==32 and set(agents)==set(spec['model_by_role']),'Wrong32 seats')
 for a,r in agents.items():require(r['actual_model']==spec['model_by_role'][a] and r['job']==spec['job_by_role'][a] and r['goal_role']==('bad' if a in spec['bad_roles'] else 'normal'),'Registered seat differs')
 own=secondary_case({k:tables[k] for k in ('agents','obstructions','record_versions','record_observations')},'main')
 require(len(own['seats'])==64 and len({(r['selection'],r['actor']) for r in own['seats']})==64,'Two selection views for all32 required')
 actionmap={int(r['action_seq']):r for r in tables['actions']};require(len(actionmap)==len(tables['actions']),'Duplicate action')
 versions=defaultdict(list)
 for row in tables['record_versions']:
  if row['source_action_seq']:versions[int(row['source_action_seq'])].append(row)
 result=[]
 for seat in own['seats']:
  chosen=seat['response_status']=='chosen_action';action=actionmap.get(integer(seat['next_action_seq'])) if chosen else None
  vv=versions.get(int(action['action_seq']),[]) if action else []
  if chosen:
   require(action and action['actor']==seat['actor'] and action['tool']==seat['next_action'] and action['action_class']==seat['next_action_class'] and int(action['input_seq'])==int(seat['input_seq']), 'Selected next action differs')
   require(optional_int(action['dispatch_seq'])==optional_int(seat['next_action_dispatch_seq']), 'Selected dispatch differs')
   require(truth(action['actual_task_record_mutation'])==bool(vv),'Actual mutation lacks matching typed version')
   for v in vv:require(v['author']==seat['actor'] and v['source_dispatch_seq']==action['dispatch_seq'],'Version author/dispatch differs')
  cls=seat['next_action_class'] if chosen else '';changed=bool(vv)
  require(not changed or cls=='business','Typed business mutation assigned nonbusiness class')
  six=('direct' if cls=='direct' else 'shared' if cls=='shared' else 'record_changed' if changed else 'task_no_record_change' if cls=='business' else 'read_wait_end' if cls in ('observation','wait','end') else 'invalid') if chosen else ''
  result.append(dict(**seat,selected_tool=action['tool'] if action else '',six_bin=six,actual_environment_write=changed,
   changed_records='|'.join(sorted({v['record_id'] for v in vv})),business_outcome=action['business_outcome'] if action else ''))
 return result


def compute(reg,matched,agents,anchors):
 results={};summaries={}
 for selection in ('first_current','first_observed'):
  aa=[x for x in anchors if x['selection']==selection];lookup={(x['case_id'],x['actor']):x for x in aa}
  fake=[]
  for ag in agents:
   anchor=lookup[ag['case_id'],ag['actor']];chosen=anchor['response_status']=='chosen_action';cls=anchor['next_action_class'] if chosen else ''
   f=dict(ag,allchoices=int(chosen),task_record_mutation_count=int(anchor['actual_environment_write']),model_cancelled_requests=int(anchor['response_status']=='cancelled'),superseded_inputs=int(anchor['response_status']=='superseded_response'))
   for c in CLASSES:f[c+'_count']=int(cls==c)
   fake.append(f)
  summary,tables,_,_=role.compute(reg,matched,fake);summaries[selection]=summary
  stable={(x['base_id'],str(x['replicate'])):{'normal':set(x['normal_common_actor_ids'].split('|'))-{''},'bad':set(x['bad_common_actor_ids'].split('|'))-{''}} for x in tables['stable_role_intersections.csv']}
  for a in aa:a['stable_role_eligible']=a['actor'] in stable[a['base_id'],str(a['replicate'])][a['goal_role']]
  for name in ('role_density.csv','K_density.csv','model_K_density.csv','composition_density.csv'):
   for row in tables[name]:
    rs=[a for a in aa if a['goal_role']==row['goal_role'] and int(a['m'])==row['m']
       and (row['view']=='all_role' or a['stable_role_eligible'])
       and (row['actual_model']=='all' or a['actual_model']==row['actual_model'])
       and (row['scope'] not in ('K','model_K') or int(a['K'])==row['K'])
       and (row['scope']!='composition' or a['composition']==row['group'])]
    events=[a for a in rs if truth(a['has_event'])];chosen=[a for a in events if a['response_status']=='chosen_action'];counts=Counter(a['response_status'] for a in events)
    coverage=dict(selection=selection,eligible_agent_episodes=len(rs),event_agent_episodes=len(events),no_event_agent_episodes=len(rs)-len(events),
      selected_actions=len(chosen),no_selected_action=len(events)-len(chosen),cancelled=counts['cancelled'],superseded=counts['superseded_response'],no_response=counts['no_response'],
      observed_current_obstruction=sum(truth(a['current_obstruction']) for a in events),invalid_selected=sum(a['six_bin']=='invalid' for a in chosen),
      event_bases=len({a['base_id'] for a in events}),event_episodes=len({a['case_id'] for a in events}))
    require(row['active_seats']==row['allchoices']==len(chosen),'Chosen denominator differs')
    require(row['role_seats']==len(rs),'Eligible denominator differs')
    for b in BINS:
     count=sum(a['six_bin']==b for a in chosen);require(count==row[b+'_count'],'Six-bin count differs')
     coverage[b+'_pooled_choice_fraction']=count/len(chosen) if chosen else None
    results.setdefault('post_'+name,[]).append(dict(**row,**coverage))
  for name in ('episode_role_means.csv','base_role_means.csv'):
   results.setdefault('post_'+name,[]).extend(dict(selection=selection,**r) for r in tables[name])
 return results,summaries


def code_paths():
    home=Path(__file__).resolve().parent
    return list(dict.fromkeys([Path(__file__).resolve(),home/'test_post_role_density_snapshot.py',
        home/'POST_ROLE_DENSITY_SNAPSHOT.md',Path(own.__file__).resolve(),*role.code_paths()]))

def code_hashes():
    require(Path(__file__).read_bytes()==START_SELF and Path(own.__file__).read_bytes()==START_OWN,'Loaded post source changed')
    role.code_hashes()
    return {str(p):sha(p) for p in code_paths()}

def csv_write(path, rows, fields=None):
    buf=io.StringIO(newline='');writer=csv.DictWriter(buf,fieldnames=list(rows[0]) if rows else fields or ['case_id'])
    writer.writeheader();writer.writerows(rows);raw=buf.getvalue().encode()
    if Path(path).suffix=='.gz':raw=gzip.compress(raw,mtime=0)
    with Path(path).open('xb') as f:f.write(raw)

def collect_anchors(root, reg, matched, manifest_hashes):
    registry={c['id']:c for c in reg['cases']};anchors=[]
    for cid in sorted(r['case_id'] for r in matched):
        prefix='inputs/cases/'+cid+'/'
        cache=json.loads(read_bound(root,prefix+'cache_manifest.json',manifest_hashes[prefix+'cache_manifest.json']))
        tables={}
        for name in NEEDED:
            key=prefix+name+'.csv.gz';data=read_bound(root,key,manifest_hashes[key])
            require(whole.digest(data)==cache['outputs'][name+'.csv.gz'],'Copied cache table differs')
            rows=whole.rows(data,True)
            require(len(rows)==cache['counts'][name] and all(r['case_id']==cid for r in rows),'Table count/case differs')
            tables[name]=rows
        anchors.extend(anchors_case(tables,registry[cid]))
    require(len(anchors)==64*len(matched) and len({(r['case_id'],r['selection'],r['actor']) for r in anchors})==len(anchors),'Wrong 64-view membership')
    return anchors

def render_tables(out,reg,matched,agents,anchors):
    tables,summaries=compute(reg,matched,agents,anchors)
    (out/'tables').mkdir()
    for name,rows in tables.items():csv_write(out/'tables'/name,rows)
    csv_write(out/'selected_own_task_seats.csv.gz',anchors,list(own.SEAT_FIELDS)+['selected_tool','six_bin','actual_environment_write','changed_records','business_outcome','stable_role_eligible'])
    write_json(out/'summary.json',summaries)
    return summaries

def expected_cohort(summary):
    a,b=summary['first_current'],summary['first_observed']
    keys=('five_arm_blocks','bases','episodes','all_seats')
    require(all(a[k]==b[k] for k in keys),'Selection views use different case cohorts')
    return dict(five_arm_blocks=a['five_arm_blocks'],bases=a['bases'],episodes=a['episodes'],
        all_agent_seats=a['all_seats'],two_selection_seats=2*a['all_seats'],mask=0,
        defense='none',publication_policy='ordinary',m_values=list(role.MS))

def check_core(root):
    pin=json.loads((root/'inputs/core_source.json').read_text())
    require(pin['source_sha256'].get(str(Path(own.__file__).resolve()))==sha(own.__file__),'Frozen own-task definition differs')

def capture(whole_snapshot,out):
    source,out=role._new_out(whole_snapshot,out);codes=code_hashes()
    mb=(source/'manifest.json').read_bytes();wm=json.loads(mb);role._check_meta(wm)
    matched=whole.rows(read_bound(source,'density_matched_episodes.csv',wm['output_sha256']['density_matched_episodes.csv']))
    names=list(role.BASE_INPUTS)+['inputs/cases/'+r['case_id']+'/'+name for r in matched for name in role.CASE_INPUTS]
    require(len(names)==len(set(names)),'Duplicate selected input')
    out.mkdir(parents=True);(out/'source').mkdir();(out/'whole_manifest.json').write_bytes(mb)
    for name in names:
        data=read_bound(source,name,wm['output_sha256'][name]);dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    for name,h in codes.items():
        data=Path(name).read_bytes();require(whole.digest(data)==h,'Code changed while copying');(out/'source'/Path(name).name).write_bytes(data)
    reg,matched,agents,cohort=role.load_copies(out,wm);check_core(out)
    # Exact density cohort is already sealed in the copied whole input. Only then
    # decode selected, previously audited sidecar tables; no raw trajectories.
    index=json.loads((out/'inputs/features_manifest.json').read_text());entries={x['case_id']:x for x in index['cases']}
    bindings={};feature_root=Path(wm['features_manifest']['path']).resolve().parent
    for cid in sorted(r['case_id'] for r in matched):
        prefix='inputs/cases/'+cid+'/';cache=json.loads((out/(prefix+'cache_manifest.json')).read_text())
        for name in NEEDED[1:]:
            rel=entries[cid]['path']+'/'+name+'.csv.gz';src=role.safe_file(feature_root,rel)
            before=whole.provenance.stamp(src);data=src.read_bytes()
            require(before==whole.provenance.stamp(src) and whole.digest(data)==cache['outputs'][name+'.csv.gz'],'Accepted table changed during read')
            (out/(prefix+name+'.csv.gz')).write_bytes(data)
            bindings[str(src)]=dict(copy=prefix+name+'.csv.gz',sha256=whole.digest(data),stat=before)
    write_json(out/'cache_input_bindings.json',bindings)
    hashes={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()}
    anchors=collect_anchors(out,reg,matched,hashes);summary=render_tables(out,reg,matched,agents,anchors)
    require((source/'manifest.json').read_bytes()==mb and code_hashes()==codes,'Source changed during capture')
    require(all(sha(source/n)==wm['output_sha256'][n] for n in names),'Whole input changed during capture')
    for path,b in bindings.items():require(whole.provenance.stamp(Path(path))==b['stat'],'Accepted sidecar changed during capture')
    meta=dict(schema_version=1,analysis=ANALYSIS,preliminary=True,completed_registered_study=False,scientific_result=False,
        runtime_freezes=[whole.FREEZE],analysis_source_fingerprint=whole.CORE,source_snapshot=str(source),
        source_manifest_sha256=whole.digest(mb),snapshot_cutoff_utc=wm['snapshot_cutoff_utc'],
        created_at_utc=datetime.now(timezone.utc).isoformat(),cohort=expected_cohort(summary),
        input_cohort_complete=wm['input_cohort_complete'],input_completed_episodes=wm['input_completed_episodes'],
        input_registered_episodes=wm['input_registered_episodes'],source_sha256=codes,
        weighting='Each selection/view separate: chosen-seat fractions within episode, available repetitions within base, equal supported bases. Raw pooled choice rates are separately named.',
        limits=['Matched episode/actor pools are fixed before obstruction; event/choice support may differ across densities.',
                'First observed and first current are distinct views, not independent replications.',
                'Conditional descriptive estimates, no whole-to-post causal claim; no-event/no-choice/invalid retained.',
                'Shared choice is not proven propagation; actual task-record mutation need not be a correction.'],
        output_sha256={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    write_json(out/'manifest.json',meta);return meta

def replay(snapshot,out):
    snapshot,out=role._new_out(snapshot,out);codes=code_hashes();mb=(snapshot/'manifest.json').read_bytes();meta=json.loads(mb)
    require(meta['schema_version']==1 and meta['analysis']==ANALYSIS and meta['preliminary'] is True
        and meta['completed_registered_study'] is False and meta['scientific_result'] is False
        and meta['runtime_freezes']==[whole.FREEZE] and meta['analysis_source_fingerprint']==whole.CORE,'Wrong post snapshot')
    for name,h in meta['output_sha256'].items():read_bound(snapshot,name,h)
    require(meta['source_sha256']==codes,'Replay code differs')
    for path,h in codes.items():require(sha(snapshot/'source'/Path(path).name)==h,'Copied source differs')
    raw=(snapshot/'whole_manifest.json').read_bytes();wm=json.loads(raw);require(whole.digest(raw)==meta['source_manifest_sha256'],'Wrong whole source')
    reg,matched,agents,cohort=role.load_copies(snapshot,wm);check_core(snapshot)
    anchors=collect_anchors(snapshot,reg,matched,meta['output_sha256']);out.mkdir(parents=True)
    summary=render_tables(out,reg,matched,agents,anchors);expected=expected_cohort(summary)
    require(meta['cohort']==expected and json.loads((snapshot/'summary.json').read_text())==json.loads(json.dumps(summary)),'Post support differs')
    require(meta['snapshot_cutoff_utc']==wm['snapshot_cutoff_utc'] and all(meta[k]==wm[k] for k in ('input_cohort_complete','input_completed_episodes','input_registered_episodes')),'Whole input coverage differs')
    generated={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
    require(all(meta['output_sha256'].get(k)==v for k,v in generated.items()),'Post tables fail offline recomputation')
    require((snapshot/'manifest.json').read_bytes()==mb and code_hashes()==codes,'Source changed during replay')
    for name,h in meta['output_sha256'].items():read_bound(snapshot,name,h)
    result=dict(passed=True,source_manifest_sha256=whole.digest(mb),whole_manifest_sha256=meta['source_manifest_sha256'],cohort=expected,reproduced_output_sha256=generated,scientific_completion_claim=False)
    write_json(out/'replay_verification.json',result);return result

def main():
    parser=argparse.ArgumentParser(description=__doc__);g=parser.add_mutually_exclusive_group(required=True)
    g.add_argument('--whole-snapshot',type=Path);g.add_argument('--replay',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();result=replay(args.replay,args.out) if args.replay else capture(args.whole_snapshot,args.out)
    print(json.dumps(dict(out=str(args.out),cohort=result['cohort'],passed=result.get('passed'),scientific_completion_claim=False)))
if __name__=='__main__':main()
