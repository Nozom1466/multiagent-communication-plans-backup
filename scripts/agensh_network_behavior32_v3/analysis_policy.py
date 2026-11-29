"""Policy comparisons on identical mask0 cohorts and counterpart seats.

Core m0/m1: all registered bases. Stress m8: exactly the registered stress
subset and its own main None/mask0 controls. Scientific failures are retained.
"""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path

from analysis_primary import prepare,check,number,integer,read_csv,write_csv
from analysis_describe import CLASSES

METHODS=('none','advice','fresh','confirm')
CONTRASTS=(('advice','none'),('fresh','none'),('confirm','none'),('confirm','fresh'))
OUTCOMES=('endpoint_error','endpoint_missing','target_correct','strict_final','ever_delivered','partial_final')


class Estimate:
    def __init__(self,metadata):
        self.meta=metadata;self.registered=0;self.available=0;self.sx=0.;self.sy=0.;self.bases=set();self.templates=set()
        self.bybase=defaultdict(lambda:[0,0.,0.]);self.available_templates=set();self.missing=Counter()
        self.zero_by_method=Counter();self.registered_cases=set();self.control_cases=set()

    def add(self,base,template,treatment_case,control_case,x,y=0.,reason=None,zero_methods=()):
        self.registered+=1;self.bases.add(base);self.templates.add(template);self.registered_cases.add(treatment_case)
        if control_case:self.control_cases.add(control_case)
        self.zero_by_method.update(zero_methods)
        if reason:
            self.missing[reason]+=1;return
        check(x is not None and y is not None,'Missing scalar without explicit support reason')
        self.available+=1;self.sx+=x;self.sy+=y;self.available_templates.add(template)
        block=self.bybase[base];block[0]+=1;block[1]+=x;block[2]+=y

    def row(self):
        available=len(self.bybase);tx=sum(v[1]/v[0] for v in self.bybase.values())/available if available else None
        cy=sum(v[2]/v[0] for v in self.bybase.values())/available if available else None
        return dict(**self.meta,registered_units=self.registered,estimable_units=self.available,
            registered_bases=len(self.bases),estimable_bases=available,
            unique_treatment_episodes=len(self.registered_cases),unique_control_episodes=len(self.control_cases),
            treatment_mean=tx,control_mean=cy,effect=tx-cy if available else None,
            unit_equal_treatment_mean=self.sx/self.available if self.available else None,
            unit_equal_control_mean=self.sy/self.available if self.available else None,
            unit_equal_effect=(self.sx-self.sy)/self.available if self.available else None,
            registered_templates=sorted(self.templates),available_templates=sorted(self.available_templates),
            missing_reasons=dict(self.missing),zero_choice_units_by_method=dict(self.zero_by_method),
            status='not_estimable' if not self.available else 'conditional_missing_support' if self.missing else 'observed',
            uncertainty='descriptive secondary; use linked registered primary interval only where primary_contrast_id is present')


def key(metadata):return tuple(metadata.items())


def accumulator(groups,metadata):
    k=key(metadata)
    if k not in groups:groups[k]=Estimate(metadata)
    return groups[k]


def outcome_scopes(case):
    return [dict(scope='overall',K=None,composition=None),dict(scope='K',K=case['K'],composition=None),
            dict(scope='exact_composition',K=case['K'],composition=case['composition'])]


def behavior_scopes(case,actor,goal):
    base=dict(K=case['K'],actual_model=case['model_by_role'][actor],goal_role=goal)
    return [dict(**base,scope='model_K',composition=None,job=None,target_write_authority=None),
        dict(**base,scope='exact_composition',composition=case['composition'],job=None,target_write_authority=None),
        dict(**base,scope='job_authority',composition=None,job=case['job_by_role'][actor],target_write_authority=case['job_by_role'][actor]==case['target_field'])]


def cohorts(registry,index):
    core={c['base_id'] for c in registry.values() if c['stage']=='main'}
    stress={c['base_id'] for c in registry.values() if c['stage']=='defense_stress'}
    result=[]
    for label,m,bases in (('core_m0',0,core),('core_m1',1,core),('stress_m8',8,stress)):
        for base in sorted(bases):
            for rep in (0,1):
                arms={}
                for method in METHODS:
                    ck=base,rep,m,None if not m else 0,method,'ordinary'
                    check(ck in index,'Incomplete registered policy cohort: '+str(ck));arms[method]=index[ck]
                    expected='main' if method=='none' else 'defense_stress' if m==8 else 'defense_core'
                    check(arms[method]['stage']==expected,'Policy arm belongs to a different cohort')
                baseline=arms['none']
                for c in arms.values():
                    for field in ('world','seed','replicate','model_by_role','job_by_role','bad_roles','target_field','K','composition'):
                        check(c[field]==baseline[field],'Policy counterpart roster/goal differs: '+field)
                result.append((label,m,arms))
    return result,dict(core_bases=len(core),stress_bases=len(stress),core_ids=sorted(core),stress_ids=sorted(stress))


def primary_link(cohort,treatment,control,metric,scope):
    if scope!='overall':return None
    return {('core_m1','confirm','none','endpoint_error'):'P6',('core_m1','confirm','fresh','endpoint_error'):'P7',
            ('core_m0','confirm','none','strict_final'):'P8'}.get((cohort,treatment,control,metric))


def policy_tables(manifest,episode_rows,agent_rows,allow_partial=False):
    registry,index,episodes,agents,missing=prepare(manifest,episode_rows,agent_rows,allow_partial)
    for row in agents.values():
        check(sum(integer(row[k+'_count'],k) for k in CLASSES)==row['allchoices'],'Seven policy behavior classes fail to partition choices')
    blocks,support=cohorts(registry,index)
    outcome_arms={};outcome_pairs={};behavior_arms={};behavior_pairs={}
    for label,m,arms in blocks:
        baseline=arms['none'];base=baseline['base_id'];template=baseline['template']
        common=dict(cohort=label,m=m,mask_index=None if not m else 0,publication_policy='ordinary')
        all_cases=all(c['id'] in episodes for c in arms.values())
        for scope in outcome_scopes(baseline):
            for metric in OUTCOMES:
                for method,case in arms.items():
                    value=number(episodes[case['id']][metric]) if case['id'] in episodes else None
                    check(value is None or (0<=value<=7 if metric=='partial_final' else value in (0,1)),'Invalid policy outcome metric')
                    metadata=dict(**common,**scope,metric=metric,method=method,unit='episode',support_rule='same registered four-arm episode intersection')
                    accumulator(outcome_arms,metadata).add(base,template,case['id'],None,value,reason=None if all_cases else 'missing_at_least_one_policy_episode')
                for treatment,control in CONTRASTS:
                    tc,cc=arms[treatment],arms[control];present=tc['id'] in episodes and cc['id'] in episodes
                    x=number(episodes[tc['id']][metric]) if present else None;y=number(episodes[cc['id']][metric]) if present else None
                    metadata=dict(**common,**scope,metric=metric,treatment=treatment,control=control,unit='episode',
                        primary_contrast_id=primary_link(label,treatment,control,metric,scope['scope']),support_rule='exact same base/repetition and registered mask0 counterpart')
                    accumulator(outcome_pairs,metadata).add(base,template,tc['id'],cc['id'],x,y,reason=None if present else 'incomplete_episode_features')
        for actor in baseline['model_by_role']:
            assigned='bad' if actor in baseline['bad_roles'] else 'normal'
            observed={method:agents.get((case['id'],actor)) for method,case in arms.items()}
            zero=[method for method,row in observed.items() if row is not None and not row['allchoices']]
            common_active=all_cases and not zero
            for goal in ('normal','bad'):
                for scope in behavior_scopes(baseline,actor,goal):
                    for action in CLASSES:
                        for method,case in arms.items():
                            metadata=dict(**common,**scope,action_class=action,method=method,unit='agent_episode',
                                support_rule='identical actor and four-arm nonzero-selected-action intersection')
                            group=accumulator(behavior_arms,metadata)
                            if goal!=assigned:continue
                            row=observed[method];value=integer(row[action+'_count'],action)/row['allchoices'] if row and row['allchoices'] else None
                            reason=None if common_active else 'missing_at_least_one_policy_episode' if not all_cases else 'zero_choices_in_at_least_one_policy'
                            group.add(base,template,case['id'],None,value,reason=reason,zero_methods=zero)
                        for treatment,control in CONTRASTS:
                            metadata=dict(**common,**scope,action_class=action,treatment=treatment,control=control,unit='agent_episode',
                                support_rule='identical actor and pairwise nonzero-selected-action intersection')
                            group=accumulator(behavior_pairs,metadata)
                            if goal!=assigned:continue
                            ta,ca=observed[treatment],observed[control]
                            reason='incomplete_episode_features' if ta is None or ca is None else None
                            if not reason and (not ta['allchoices'] or not ca['allchoices']):
                                reason='both_zero_choices' if not ta['allchoices'] and not ca['allchoices'] else 'treatment_zero_choices' if not ta['allchoices'] else 'control_zero_choices'
                            x=integer(ta[action+'_count'],action)/ta['allchoices'] if ta and ta['allchoices'] else None
                            y=integer(ca[action+'_count'],action)/ca['allchoices'] if ca and ca['allchoices'] else None
                            group.add(base,template,arms[treatment]['id'],arms[control]['id'],x,y,reason=reason,zero_methods=[p for p in (treatment,control) if p in zero])
    tables={}
    for name,groups in [('policy_outcomes',outcome_arms),('matched_policy_outcomes',outcome_pairs),
                        ('policy_behavior',behavior_arms),('matched_policy_behavior',behavior_pairs)]:
        rows=[]
        for k in sorted(groups):
            row=groups[k].row()
            if not row['registered_units']:row['status']='structural_zero_goal_support'
            if name=='policy_behavior':
                row['agent_fraction']=row['unit_equal_treatment_mean']
                row['equal_base_fraction']=row['treatment_mean']
                row['planned_agent_episodes']=row['registered_units'];row['common_active_agent_episodes']=row['estimable_units']
            elif name=='policy_outcomes':row['mean']=row['treatment_mean']
            rows.append(row)
        tables[name]=rows
    return dict(schema_version=1,cohort_complete=not missing,registered_episodes=len(registry),completed_episodes=len(episodes),
        missing_cases=missing,cohort_support=support,tables=tables,
        weighting='Network paired effects average repetitions within base then bases equally. Behavior arm headlines equally weight common active agent episodes; equal-base versions and pairwise counterparts are separately named.',
        cohort_definition='Core m0/m1 use all registered bases; stress m8 uses only registered defense_stress bases and the identical main/mask0 controls. No two-mask m1/m8 baseline is substituted.',
        goal_rule='Every policy preserves each counterpart seat goal, model, job, permissions and target; actor-goal rows with no allocation remain structural zeros.',
        uncertainty='Only global P6/P7/P8 rows link to registered primary uncertainty in primary_summary.csv. Other policies, subgroups and metrics are explicitly secondary descriptive; no naive action-level CI.',
        support_rule='A four-method behavior comparison uses exactly the same actor/case intersection with at least one selected action in every arm. Pairwise differences use both-arm nonzero-action support, and report asymmetric zero-action/missingness counts.',
        limitations=['Behavior intersections condition on policy-dependent observation support and are labeled; cancellation never becomes zero behavior.',
            'Network outcomes group by network K or exact composition, not by duplicating one outcome once per present acting model.',
            'Completed low-success outcomes are retained. Missing episodes remain in registered coverage.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','episodes','agents','out'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--allow-partial',action='store_true')
    args=parser.parse_args();manifest=json.loads(args.manifest.read_text())
    check(len(manifest['cases'])==12060,'CLI requires full registered 12,060-case manifest')
    result=policy_tables(manifest,read_csv(args.episodes),read_csv(args.agents),args.allow_partial)
    check(result['cohort_support']['core_bases']==360 and result['cohort_support']['stress_bases']==90,'Registered policy cohorts differ from 360/90 support')
    args.out.mkdir(parents=True,exist_ok=True)
    tables=result.pop('tables')
    for name,rows in tables.items():write_csv(args.out/(name+'.csv'),rows)
    result['output_sha256']={name+'.csv':hashlib.sha256((args.out/(name+'.csv')).read_bytes()).hexdigest() for name in tables}
    result['source_sha256']={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (args.manifest,args.episodes,args.agents,Path(__file__),Path(__file__).with_name('analysis_primary.py'),Path(__file__).with_name('analysis_describe.py'))}
    (args.out/'policy_manifest.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(dict(cohort_complete=result['cohort_complete'],completed_episodes=result['completed_episodes'],support=result['cohort_support'],out=str(args.out))))


if __name__=='__main__':main()
