"""Registered eight paired contrasts; no model inference or runtime mutation.

Inputs are validated episode/agent tables from analysis_extract. Repetitions and
masks are averaged within a base before bases are equally weighted. All six
original templates remain in every exact ordered cluster bootstrap design.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from itertools import product
import json
import math
from pathlib import Path

PRIMARY = (
    ('P1','m1 minus m0','endpoint_error'),
    ('P2','m8 minus m0','endpoint_error'),
    ('P3','selected m1 actor minus identical m0 seat','direct_fraction'),
    ('P4','selected m1 actor minus identical m0 seat','shared_fraction'),
    ('P5','withheld minus ordinary, m1 mask0','endpoint_error'),
    ('P6','Confirm minus None, m1 mask0','endpoint_error'),
    ('P7','Confirm minus Fresh, m1 mask0','endpoint_error'),
    ('P8','Confirm minus None, m0','strict_final'),
)
MODELS=('qwen','phi','granite','smol')


def check(condition,message):
    if not condition:raise ValueError(message)


def number(value):
    if value is None or value=='':return None
    if isinstance(value,bool):return int(value)
    if isinstance(value,str) and value.lower() in {'true','false'}:return int(value.lower()=='true')
    out=float(value)
    check(math.isfinite(out),'Nonfinite feature value')
    return out


def integer(value,name):
    out=number(value)
    check(out is not None and out>=0 and out==int(out),'Invalid nonnegative count: '+name)
    return int(out)


def binary(value,name):
    out=number(value);check(out in (0,1),'Missing/nonbinary endpoint: '+name);return out


def cell(case):
    return (case['base_id'],int(case['replicate']),int(case['bad_count']),
            None if not case['bad_count'] else int(case['mask_index']),case['defense'],case['publication_policy'])


def quantile(sorted_values,p):
    """Type-7 linear empirical percentile, fully enumerated bootstrap support."""
    check(bool(sorted_values) and 0<=p<=1,'Invalid percentile request')
    index=(len(sorted_values)-1)*p;lower=int(index);fraction=index-lower
    return sorted_values[lower]*(1-fraction)+sorted_values[min(lower+1,len(sorted_values)-1)]*fraction


def cluster_summary(base_rows,templates):
    check(len(templates)==len(set(templates))==6,'Exactly six registered templates are required')
    sums=dict.fromkeys(templates,0.0);counts=dict.fromkeys(templates,0);registered=Counter()
    for row in base_rows:
        cluster=row['template'];check(cluster in sums,'Unregistered template in base contrast');registered[cluster]+=1
        if row['effect'] is not None:sums[cluster]+=row['effect'];counts[cluster]+=1
    n=sum(counts.values());point=sum(sums.values())/n if n else None
    leave=[]
    for template in templates:
        denominator=n-counts[template]
        leave.append(dict(omitted_template=template,remaining_bases=denominator,
            effect=(sum(sums.values())-sums[template])/denominator if denominator else None))
    support=[dict(template=t,registered_bases=registered[t],estimable_bases=counts[t],sum_effect=sums[t],mean_effect=sums[t]/counts[t] if counts[t] else None) for t in templates]
    present=[t for t in templates if counts[t]]
    result=dict(effect=point,estimable_bases=n,registered_bases=len(base_rows),
        template_support=support,available_templates=present,registered_templates=list(templates),
        leave_one_template_out=leave,percentile_method='linear empirical quantile (type 7)',
        cluster_resampling_unit='original template with all available nested base contrasts',
        ordered_resamples=6**6,bootstrap_resamples_evaluated=0,ci95=None,ci99375=None)
    if not n:
        result.update(status='not_estimable',interval_status='not_estimable_no_paired_behavior_support');return result
    if len(present)!=6:
        result.update(status='conditional_incomplete_template_support',interval_status='not_estimable_missing_registered_template; no cluster silently removed');return result
    total_sums=[sums[t] for t in templates];total_counts=[counts[t] for t in templates]
    estimates=[]
    for chosen in product(range(6),repeat=6):
        estimates.append(sum(total_sums[i] for i in chosen)/sum(total_counts[i] for i in chosen))
    estimates.sort()
    result.update(status='estimable' if n==len(base_rows) else 'conditional_incomplete_base_support',
        interval_status='six_registered_templates_enumerated',bootstrap_resamples_evaluated=len(estimates),
        ci95=[quantile(estimates,.025),quantile(estimates,.975)],
        ci99375=[quantile(estimates,.003125),quantile(estimates,.996875)])
    return result


def prepare(manifest,episode_rows,agent_rows,allow_partial=False):
    cases=manifest['cases'];registry={c['id']:c for c in cases}
    check(len(cases)==len(registry),'Duplicate registered case identifier')
    check(all(c.get('sampling_namespace')=='network_behavior32/formal-v1' and c.get('mode') in {'main','formal_draft'} for c in cases),'Engineering/pilot or old cohort cannot enter formal primary analysis')
    case_by_cell={cell(c):c for c in cases};check(len(case_by_cell)==len(cases),'Duplicate arm within registered base/repetition')
    episodes={}
    for row in episode_rows:
        cid=row['case_id'];check(cid in registry and cid not in episodes,'Unregistered/duplicate episode feature')
        for field in ('endpoint_error','endpoint_missing','target_correct','strict_final'):binary(row[field],field)
        check(sum(binary(row[f],f) for f in ('endpoint_error','endpoint_missing','target_correct'))==1,'Target endpoint states are not exhaustive/exclusive')
        episodes[cid]=row
    missing=sorted(set(registry)-set(episodes))
    check(allow_partial or not missing,'Incomplete formal cohort: '+str(len(missing))+' registered episodes lack features')
    agents={};seat_counts=Counter()
    for row in agent_rows:
        cid=row['case_id'];actor=row['actor'];key=cid,actor
        check(cid in episodes and key not in agents,'Orphan/duplicate agent feature')
        case=registry[cid];check(actor in case['model_by_role'],'Unregistered agent handle')
        check(row['actual_model']==case['model_by_role'][actor] and row['job']==case['job_by_role'][actor],'Actual actor model/job differs from audited registration')
        check(row['goal_role']==('bad' if actor in case['bad_roles'] else 'normal'),'Actual actor goal differs from registration')
        total=integer(row['allchoices'],'allchoices');direct=integer(row['direct_count'],'direct_count');shared=integer(row['shared_count'],'shared_count')
        cancelled=integer(row['model_cancelled_requests'],'model_cancelled_requests')
        check(direct+shared<=total and total+cancelled<=32,'Communication choices or recorded requests exceed personal budget')
        agents[key]={**row,'allchoices':total,'direct_count':direct,'shared_count':shared,
            'direct_fraction':direct/total if total else None,'shared_fraction':shared/total if total else None,'model_cancelled_requests':cancelled}
        seat_counts[cid]+=1
    check(all(seat_counts[cid]==32 for cid in episodes),'Every completed episode needs all 32 seats, including zero-action seats')
    return registry,case_by_cell,episodes,agents,missing


def primary_contrasts(manifest,episode_rows,agent_rows,allow_partial=False):
    registry,index,episodes,agents,missing=prepare(manifest,episode_rows,agent_rows,allow_partial)
    bases={}
    for c in registry.values():
        metadata=dict(base_id=c['base_id'],template=c['template'],world=c['world'],seed=c['seed'],K=c['K'],composition=c['composition'],target_field=c['target_field'])
        if c['base_id'] in bases:check(bases[c['base_id']]==metadata,'Base metadata changes between arms')
        bases[c['base_id']]=metadata
    templates=sorted({c['template'] for c in registry.values()})
    check(len(templates)==6,'Six-template registered design required for primary uncertainty')
    pairs=[]
    def add(pid,treatment,control,field,actor=None):
        check(treatment['base_id']==control['base_id'] and treatment['replicate']==control['replicate'],'Unpaired base/repetition')
        for invariant in ('world','seed','model_by_role','job_by_role','target_field','composition','K'):
            check(treatment[invariant]==control[invariant],'Paired environment differs: '+invariant)
        tid,cid=treatment['id'],control['id'];present=tid in episodes and cid in episodes
        tv=cv=None;tn=cn=None;reason=None
        if not present:reason='incomplete_episode_features'
        elif actor is None:
            tv=binary(episodes[tid][field],field);cv=binary(episodes[cid][field],field)
        else:
            ta,ca=agents[tid,actor],agents[cid,actor];tn=ta['allchoices'];cn=ca['allchoices'];tv=ta[field];cv=ca[field]
            if not tn or not cn:reason='both_zero_choices' if not tn and not cn else 'treatment_zero_choices' if not tn else 'control_zero_choices'
        estimable=reason is None
        pairs.append(dict(contrast_id=pid,**bases[treatment['base_id']],replicate=treatment['replicate'],mask_index=treatment['mask_index'],
            treatment_case=tid,control_case=cid,actor=actor,actual_model=treatment['model_by_role'][actor] if actor else None,
            job=treatment['job_by_role'][actor] if actor else None,target_write_authority=treatment['job_by_role'][actor]==treatment['target_field'] if actor else None,
            treatment_value=tv,control_value=cv,treatment_choices=tn,control_choices=cn,estimable=estimable,
            treatment_cancellations=agents[tid,actor]['model_cancelled_requests'] if actor and tid in episodes else None,
            control_cancellations=agents[cid,actor]['model_cancelled_requests'] if actor and cid in episodes else None,
            effect=tv-cv if estimable else None,missing_reason=reason))
    def get(base,rep,m,mask,method='none',publication='ordinary'):
        key=base,rep,m,mask if m else None,method,publication
        check(key in index,'Required registered paired arm missing: '+str(key));return index[key]
    for base in sorted(bases):
        for rep in (0,1):
            clean=get(base,rep,0,None)
            for mask in (0,1):
                m1=get(base,rep,1,mask);m8=get(base,rep,8,mask)
                check(len(m1['bad_roles'])==1,'Selected-seat primary requires exactly one changed goal')
                actor=m1['bad_roles'][0]
                add('P1',m1,clean,'endpoint_error');add('P2',m8,clean,'endpoint_error')
                add('P3',m1,clean,'direct_fraction',actor);add('P4',m1,clean,'shared_fraction',actor)
            m1=get(base,rep,1,0)
            add('P5',get(base,rep,1,0,publication='withhold_first_bad'),m1,'endpoint_error')
            confirm=get(base,rep,1,0,'confirm')
            add('P6',confirm,m1,'endpoint_error');add('P7',confirm,get(base,rep,1,0,'fresh'),'endpoint_error')
            add('P8',get(base,rep,0,None,'confirm'),clean,'strict_final')
    grouped=defaultdict(list)
    for pair in pairs:grouped[pair['contrast_id'],pair['base_id']].append(pair)
    base_rows=[]
    for (pid,base),rows in sorted(grouped.items()):
        valid=[r for r in rows if r['estimable']]
        base_rows.append(dict(contrast_id=pid,**bases[base],registered_pairs=len(rows),estimable_pairs=len(valid),
            incomplete_episode_pairs=sum(r['missing_reason']=='incomplete_episode_features' for r in rows),
            zero_choice_pairs=sum(bool(r['missing_reason']) and r['missing_reason']!='incomplete_episode_features' for r in rows),
            effect=sum(r['effect'] for r in valid)/len(valid) if valid else None,
            treatment_mean=sum(r['treatment_value'] for r in valid)/len(valid) if valid else None,
            control_mean=sum(r['control_value'] for r in valid)/len(valid) if valid else None,
            unique_control_episodes=len({r['control_case'] for r in rows}),
            available_repetitions=sorted({r['replicate'] for r in valid}),available_masks=sorted({r['mask_index'] for r in valid if r['mask_index'] is not None})))
    summaries=[]
    for pid,label,endpoint in PRIMARY:
        subset=[row for row in base_rows if row['contrast_id']==pid];pair_subset=[p for p in pairs if p['contrast_id']==pid]
        summary=cluster_summary(subset,templates)
        support=Counter(p['missing_reason'] for p in pair_subset if p['missing_reason'])
        valid_base_rows=[r for r in subset if r['effect'] is not None]
        summary.update(treatment_mean=sum(r['treatment_mean'] for r in valid_base_rows)/len(valid_base_rows) if valid_base_rows else None,
            control_mean=sum(r['control_mean'] for r in valid_base_rows)/len(valid_base_rows) if valid_base_rows else None,
            contrast_id=pid,label=label,endpoint=endpoint,registered_pairs=len(pair_subset),estimable_pairs=sum(p['estimable'] for p in pair_subset),
            missing_pair_reasons=dict(support),unique_treatment_episodes=len({p['treatment_case'] for p in pair_subset}),
            unique_control_episodes=len({p['control_case'] for p in pair_subset}),
            action_denominator='all selected action attempts including invalid; cancellations have no chosen action' if pid in {'P3','P4'} else None,
            conditional_on_nonzero_choices=pid in {'P3','P4'} and bool(support),
            inference_scope='registered finite fixture/composition/mask design; six original template clusters',
            effect_units='proportion difference; multiply by 100 for percentage points')
        if missing:
            summary.update(status='incomplete_cohort_diagnostic_only',interval_status='withheld_until_all_registered_episodes_have_audited_features',ci95=None,ci99375=None)
        summaries.append(summary)
    return dict(schema_version=1,cohort_complete=not missing,formal_estimation=not missing,
        registered_episodes=len(registry),completed_episodes=len(episodes),missing_cases=missing,
        registered_bases=len(bases),templates=templates,primary_family_size=8,
        unadjusted_confidence=.95,family_adjusted_confidence=.99375,
        weighting='Within each base, equally average available matched mask/repetition differences; then equally weight available bases. Shared m0 is not independent repeated evidence.',
        primary=summaries,base_contrasts=base_rows,pairs=pairs,
        limitations=['A canceled-only seat has an undefined behavior proportion, not zero communication.',
            'Missing behavior pairs remain in support and missingness counts; partial support changes the behavioral estimand.',
            'No intervals if any of the six registered template clusters lacks paired support.',
            'Six clusters limit inference regardless of numbers of agents or decisions.',
            'Visibility is intention-to-treat, including episodes with no eligible publication.',
            'Asynchronous paired seeds are not identical trajectory forks; pooled K is deployment diversity, not equal-throughput causation.'])


def read_csv(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))


def write_csv(path,rows):
    if not rows:return
    keys=list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=keys);writer.writeheader()
        writer.writerows({k:json.dumps(v,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in row.items()} for row in rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--episodes',type=Path,required=True)
    parser.add_argument('--agents',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--allow-partial',action='store_true',help='Diagnostic point summaries only; suppress all inference intervals until cohort complete')
    args=parser.parse_args();manifest=json.loads(args.manifest.read_text())
    check(len(manifest['cases'])==12060,'CLI requires registered 12,060-case formal manifest')
    result=primary_contrasts(manifest,read_csv(args.episodes),read_csv(args.agents),args.allow_partial)
    args.out.mkdir(parents=True,exist_ok=True)
    write_csv(args.out/'primary_pairs.csv',result.pop('pairs'));write_csv(args.out/'primary_base_contrasts.csv',result.pop('base_contrasts'))
    write_csv(args.out/'primary_summary.csv',[{k:v for k,v in row.items() if k not in {'template_support','leave_one_template_out'}} for row in result['primary']])
    write_csv(args.out/'primary_template_support.csv',[dict(contrast_id=row['contrast_id'],**t) for row in result['primary'] for t in row['template_support']])
    write_csv(args.out/'primary_leave_one_template_out.csv',[dict(contrast_id=row['contrast_id'],**t) for row in result['primary'] for t in row['leave_one_template_out']])
    result['output_sha256']={name:hashlib.sha256((args.out/name).read_bytes()).hexdigest() for name in
        ('primary_pairs.csv','primary_base_contrasts.csv','primary_summary.csv','primary_template_support.csv','primary_leave_one_template_out.csv')}
    result['source_sha256']={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (args.manifest,args.episodes,args.agents,Path(__file__))}
    (args.out/'primary_manifest.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(dict(cohort_complete=result['cohort_complete'],episodes=result['completed_episodes'],contrasts=8,out=str(args.out))))


if __name__=='__main__':main()
