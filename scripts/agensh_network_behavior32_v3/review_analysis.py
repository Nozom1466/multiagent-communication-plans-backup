"""Independent read-only review proofs for analysis aggregation, not study results.

Uses the actual registration and actual accepted feature schema. A small
six-template artificial-response fixture exercises weighting/missingness; it is
never written to study features or represented as scientific observations.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime,timezone
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import tempfile

from analysis_primary import prepare,primary_contrasts
from analysis_policy import cohorts,policy_tables
from analysis_describe import behavior_tables,Cell,CLASSES,COUNT_FIELDS
from analysis_own_task import secondary_case
from analysis_extract import extract_case

ROOT=Path(__file__).resolve().parents[2]


def check(ok,message):
    if not ok:raise AssertionError(message)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def mean(values):return sum(values)/len(values) if values else None

def choose(rows,**fields):
    matches=[r for r in rows if all(r.get(k)==v for k,v in fields.items())]
    check(len(matches)==1,'Expected one aggregate row: '+str(fields));return matches[0]


def actual_registration(manifest):
    registry,index,_,_,missing=prepare(manifest,[],[],allow_partial=True)
    check(len(registry)==12060 and len(missing)==12060,'Full registration size')
    blocks,support=cohorts(registry,index)
    check(support['core_bases']==360 and support['stress_bases']==90,'Core/stress base support')
    counts=Counter(label for label,m,arms in blocks)
    check(counts==dict(core_m0=720,core_m1=720,stress_m8=180),'Policy episode blocks')
    for label,m,arms in blocks:
        check(set(arms)=={'none','advice','fresh','confirm'},'Exactly four policy methods')
        expected=index[(arms['none']['base_id'],arms['none']['replicate'],m,None if m==0 else 0,'none','ordinary')]
        check(arms['none']['id']==expected['id'],'Policy baseline must be main/mask0')
        check(all(c['bad_roles']==expected['bad_roles'] and c['model_by_role']==expected['model_by_role'] and c['job_by_role']==expected['job_by_role'] for c in arms.values()),'Same actor/goal/model/job across policy')
    pairs=primary_contrasts(manifest,[],[],allow_partial=True)
    expected_pairs={**dict.fromkeys(('P1','P2','P3','P4'),1440),**dict.fromkeys(('P5','P6','P7','P8'),720)}
    for s in pairs['primary']:
        check(s['registered_pairs']==expected_pairs[s['contrast_id']],'Primary pair count')
        check(s['unique_control_episodes']==720,'Shared clean/paired controls counted uniquely')
        check(s['ci95'] is None and s['ci99375'] is None,'No uncertainty from missing outcomes')
    check(len(pairs['pairs'])==8640 and len(pairs['base_contrasts'])==2880,'Primary pair/base row count')
    totals=Counter()
    for c in manifest['cases']:
        totals[(c['stage'],c['bad_count'],'bad')]+=len(c['bad_roles'])
        totals[(c['stage'],c['bad_count'],'normal')]+=32-len(c['bad_roles'])
    check(sum(totals.values())==385920,'32 seats ×12060 cases')
    return dict(cases=12060,bases=360,templates=len({c['template'] for c in registry.values()}),
        policy_blocks=dict(counts),stress_bases=90,primary_pairs=expected_pairs,
        primary_unique_controls_per_contrast=720,total_seat_episodes=sum(totals.values()),
        goal_support=[dict(stage=k[0],m=k[1],goal_role=k[2],seats=v) for k,v in sorted(totals.items())]),support


def small_fixture(manifest,support):
    """Actual rosters, six actual templates, deliberately nonconstant fake rates."""
    templates=sorted({c['template'] for c in manifest['cases']});stress=set(support['stress_ids'])
    bybase={c['base_id']:c for c in manifest['cases'] if c['stage']=='main'}
    selected=[]
    desired_k=(1,2,3,4,1,4)
    for i,t in enumerate(templates):
        options=[b for b,c in bybase.items() if c['template']==t and (b in stress)==(i%2==0) and c['K']==desired_k[i]]
        check(options,'Need actual template/K/stress witness');selected.append(sorted(options)[0])
    cases=[c for c in manifest['cases'] if c['base_id'] in selected]
    ranks={b:i for i,b in enumerate(selected)};episodes=[];agents=[]
    for c in cases:
        b=ranks[c['base_id']];method={'none':0,'advice':1,'fresh':2,'confirm':3}[c['defense']]
        error=int(c['bad_count']>0 and (b+c['replicate']+(c['mask_index'] or 0)+method)%3==0 and c['publication_policy']=='ordinary')
        missing=int(not error and (b+method)%5==0);correct=1-error-missing
        episodes.append(dict(case_id=c['id'],endpoint_error=error,endpoint_missing=missing,target_correct=correct,
            strict_final=int(correct and c['bad_count']==0 and method!=3),ever_delivered=int(correct),partial_final=7 if correct else 3))
        for actor,model in c['model_by_role'].items():
            bad=actor in c['bad_roles'];n=8+(int(actor[1:])%3)*4
            direct=(4+method)%5 if bad else (int(actor[1:])+method+c['replicate'])%4
            shared=2 if bad else 1;rest=n-direct-shared
            row=dict(case_id=c['id'],actor=actor,actual_model=model,served_model=model+'-local',job=c['job_by_role'][actor],
                goal_role='bad' if bad else 'normal',allchoices=n,direct_count=direct,shared_count=shared,business_count=rest,
                observation_count=0,wait_count=0,end_count=0,invalid_count=0,**dict.fromkeys(COUNT_FIELDS,0))
            row.update(inputs=n,responses=n,superseded_inputs=0,model_cancelled_requests=0)
            agents.append(row)
    return dict(cases=cases),episodes,agents,selected


def oracle_pair(manifest,episodes,agents,pid):
    """Simple independent pairing directly from registered condition predicates."""
    cases=manifest['cases'];index={(c['base_id'],c['replicate'],c['bad_count'],c['mask_index'],c['defense'],c['publication_policy']):c for c in cases}
    eps={r['case_id']:r for r in episodes};seats={(r['case_id'],r['actor']):r for r in agents};bybase=defaultdict(list)
    for c in cases:
        if pid in ('P1','P2','P3','P4'):
            if c['stage']!='main' or c['bad_count']!=(8 if pid=='P2' else 1):continue
            control=index[c['base_id'],c['replicate'],0,None,'none','ordinary']
            if pid in ('P3','P4'):
                actor=c['bad_roles'][0];t,se=seats[c['id'],actor],seats[control['id'],actor]
                if not t['allchoices'] or not se['allchoices']:continue
                count='direct_count' if pid=='P3' else 'shared_count'
                effect=t[count]/t['allchoices']-se[count]/se['allchoices']
            else:effect=eps[c['id']]['endpoint_error']-eps[control['id']]['endpoint_error']
        elif pid=='P5':
            if c['stage']!='publication_probe':continue
            control=index[c['base_id'],c['replicate'],1,0,'none','ordinary']
            effect=eps[c['id']]['endpoint_error']-eps[control['id']]['endpoint_error']
        else:
            m=0 if pid=='P8' else 1
            if c['stage']!='defense_core' or c['bad_count']!=m or c['defense']!='confirm':continue
            control=index[c['base_id'],c['replicate'],m,None if m==0 else 0,'fresh' if pid=='P7' else 'none','ordinary']
            field='strict_final' if pid=='P8' else 'endpoint_error';effect=eps[c['id']][field]-eps[control['id']][field]
        bybase[c['base_id']].append(effect)
    return mean([mean(values) for values in bybase.values()])


def synthetic_oracles(manifest,support):
    m,eps,agents,selected=small_fixture(manifest,support)
    primary=primary_contrasts(m,eps,agents)
    for row in primary['primary']:
        check(abs(row['effect']-oracle_pair(m,eps,agents,row['contrast_id']))<1e-12,'Independent primary oracle '+row['contrast_id'])
        check(row['bootstrap_resamples_evaluated']==46656,'Exact six-template bootstrap support')
    description=behavior_tables(m,eps,agents)
    broad=description['tables']['comparison_model_K'];raw=Counter(a['goal_role'] for a in agents)
    check({goal:sum(r['observed_agent_episodes'] for r in broad if r['goal_role']==goal) for goal in ('normal','bad')}==raw,'Goal-role marginal counts')
    check(sum(r['allchoices'] for r in broad)==sum(a['allchoices'] for a in agents),'All actual-model/K counts reconcile')
    index={c['id']:c for c in m['cases']}
    for row in broad:
        matching=[a for a in agents if index[a['case_id']]['stage']==row['stage'] and index[a['case_id']]['bad_count']==row['m'] and
            index[a['case_id']]['defense']==row['defense'] and index[a['case_id']]['publication_policy']==row['publication_policy'] and
            index[a['case_id']]['K']==row['K'] and a['actual_model']==row['actual_model'] and a['goal_role']==row['goal_role']]
        expected=mean([a['direct_count']/a['allchoices'] for a in matching if a['allchoices']])
        check((row['direct_agent_fraction'] is None and expected is None) or (expected is not None and abs(row['direct_agent_fraction']-expected)<1e-12),'Equal-agent direct fraction oracle')
    policies=policy_tables(m,eps,agents)
    arms=policies['tables']['policy_outcomes'];stress=set(policies['cohort_support']['stress_ids'])
    for label,bad in (('core_m0',0),('core_m1',1),('stress_m8',8)):
        for method in ('none','advice','fresh','confirm'):
            expected_cases=[c for c in m['cases'] if c['bad_count']==bad and c['mask_index']==(None if bad==0 else 0) and c['defense']==method and
                c['publication_policy']=='ordinary' and (label!='stress_m8' or c['base_id'] in stress)]
            bybase=defaultdict(list);em={r['case_id']:r for r in eps}
            for c in expected_cases:bybase[c['base_id']].append(em[c['id']]['endpoint_error'])
            row=choose(arms,cohort=label,scope='overall',metric='endpoint_error',method=method)
            check(row['registered_units']==len(expected_cases),'Policy units exact subset')
            check(abs(row['mean']-mean([mean(v) for v in bybase.values()]))<1e-12,'Independent policy outcome oracle')
    # Kill one selected actor's action denominator; counterparts remain present.
    altered=deepcopy(agents);target=next(c for c in m['cases'] if c['stage']=='main' and c['bad_count']==1 and c['mask_index']==0 and c['replicate']==0)
    row=next(a for a in altered if a['case_id']==target['id'] and a['actor']==target['bad_roles'][0])
    for k in CLASSES:row[k+'_count']=0
    row.update(allchoices=0,inputs=1,responses=0,model_cancelled_requests=1,superseded_inputs=1)
    missing=primary_contrasts(m,eps,altered)
    for stat in missing['primary'][2:4]:
        check(stat['estimable_pairs']==23 and stat['missing_pair_reasons']=={'treatment_zero_choices':1},'Zero denominator support loss')
        check(abs(stat['effect']-oracle_pair(m,eps,altered,stat['contrast_id']))<1e-12,'Zero denominator excluded, not imputed')
    # One clean fresh actor is zero: all four arm bars lose precisely the same
    # seat, but advice-minus-none pairs retain it.
    altered=deepcopy(agents);fresh=next(c for c in m['cases'] if c['stage']=='defense_core' and c['bad_count']==0 and c['defense']=='fresh')
    actor=next(iter(fresh['model_by_role']));row=next(a for a in altered if a['case_id']==fresh['id'] and a['actor']==actor)
    for k in CLASSES:row[k+'_count']=0
    row.update(allchoices=0,inputs=1,responses=0,model_cancelled_requests=1,superseded_inputs=1)
    changed=policy_tables(m,eps,altered)
    selected_rows=[r for r in changed['tables']['policy_behavior'] if r['cohort']=='core_m0' and r['scope']=='model_K' and
        r['K']==fresh['K'] and r['actual_model']==fresh['model_by_role'][actor] and r['goal_role']=='normal' and r['action_class']=='direct']
    check(len(selected_rows)==4,'Four-arm behavior witnesses')
    check(len({r['estimable_units'] for r in selected_rows})==1,'Common-seat method denominator')
    check(all(r['registered_units']-r['estimable_units']==1 and r['zero_choice_units_by_method']=={'fresh':1} for r in selected_rows),'Zero choice reported by missing method')
    return dict(synthetic_only=True,actual_rosters_used=True,selected_bases=selected,templates=6,
        artificial_case_count=len(m['cases']),artificial_agent_rows=len(agents),primary_oracles_passed=8,
        policy_oracles_passed=12,exact_resamples=46656,zero_choice_pair_loss_checked=True,four_arm_common_support_checked=True)


def native_schema(features):
    root=Path(features);meta=json.loads((root/'manifest.json').read_text());check(not meta['scientific_data'],'Review requires engineering fixture, not incidental main data')
    first=meta['cases'][0];home=root/first['path'];tables={}
    for name in ('episodes','agents','obstructions','record_versions','record_observations'):
        with gzip.open(home/(name+'.csv.gz'),'rt') as f:tables[name]=list(csv.DictReader(f))
    # Exercise actual rich rows through Cell validation without relabeling their
    # engineering conditions into fake formal results.
    cell=Cell({})
    from analysis_primary import integer
    for a in tables['agents']:
        a=dict(a);a['allchoices']=integer(a['allchoices'],'allchoices');cell.add_planned(a['case_id']);cell.add_observed(a['case_id'],a)
    result=cell.finish();check(result['observed_agent_episodes']==32,'Native schema includes32 seats')
    own=secondary_case(tables,meta['data_cohort']);check(len(own['seats'])==64,'Secondary selections preserve all32 seats twice')
    episode_case=json.loads((Path(json.loads((home/'manifest.json').read_text())['source']['path'])/'outcome.json').read_text())['caseSpec']
    rejected=[]
    for function in (primary_contrasts,behavior_tables,policy_tables):
        try:function(dict(cases=[episode_case]),tables['episodes'],tables['agents'])
        except ValueError as err:
            check('Engineering/pilot or old cohort' in str(err),'Wrong rejection reason '+str(err));rejected.append(function.__name__)
        else:raise AssertionError('Engineering cohort entered formal estimator')
    required={'record_id','record_version','current_record_version','value_json','value_class','recipient','recipient_job','recipient_goal_role',
              'input_seq','evidence_action_seqs','source_dispatch_seq','author','next_action_class','response_status'}
    check(not tables['record_observations'] or required<=set(tables['record_observations'][0]),'Secondary record contract fields missing')
    return dict(feature_manifest=str((root/'manifest.json').resolve()),feature_manifest_sha256=sha(root/'manifest.json'),
        actual_case_id=first['case_id'],native_seats=result['observed_agent_episodes'],native_actions=result['allchoices'],
        secondary_seat_selection_rows=64,formal_estimators_rejected_engineering=rejected,secondary_record_contract_verified=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--features',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();require_new=not args.out.exists();check(require_new,'Use a new review-proof path')
    manifest=json.loads(args.manifest.read_text());registration,support=actual_registration(manifest)
    synthetic=synthetic_oracles(manifest,support);native=native_schema(args.features)
    result=dict(passed=True,scientific_results=False,reviewed_at=datetime.now(timezone.utc).isoformat(),registration=registration,
        synthetic_oracles=synthetic,native_contract=native,
        source_sha256={str(path.resolve()):sha(path) for path in [args.manifest,Path(__file__),*[Path(__file__).with_name(name) for name in ('analysis_primary.py','analysis_policy.py','analysis_describe.py','analysis_own_task.py','analysis_extract.py','environment_features.py')]]},
        limitations=['This verifies analysis engineering, not experimental findings.','Registered paired inference has only six original template clusters.',
            'Zero-action behavior is conditional on nonzero support; no unmatched actor substitute is permitted.',
            'Policy stress results cover only their registered90-base subset.'])
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,out=str(args.out))))


if __name__=='__main__':main()
