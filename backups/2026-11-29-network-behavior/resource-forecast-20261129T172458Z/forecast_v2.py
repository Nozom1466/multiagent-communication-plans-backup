"""Reproducible planning extrapolation from the fixed accepted-pilot snapshot.
No scheduler calls, inference, raw trajectory scans, or scientific outcome filters.
"""
from pathlib import Path
from collections import defaultdict,Counter
import hashlib,json,math,statistics

FORECAST_DIR=Path(__file__).resolve().parent
SNAPSHOT=FORECAST_DIR/'pilot_snapshot.json'
ROOT=Path('/home/tianshim/capstone/multiagent-communication-plans-backup')
STUDY=ROOT/'results/agensh/network_behavior32/main-v2'
MODELS=('qwen','phi','granite','smol')
POLICIES=('none','advice','fresh','confirm')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write_new(path,data):
    with Path(path).open('x') as f:json.dump(data,f,indent=2,allow_nan=False);f.write('\n')
def dist(values):
    values=list(values)
    assert values
    return dict(n=len(values),minimum=min(values),mean=statistics.mean(values),median=statistics.median(values),maximum=max(values))
def add(target,prefix,values):
    for k,v in values.items():target[prefix+k]+=v

snap=json.loads(SNAPSHOT.read_text())
for name in ('main_manifest.json','allocation_plan.json'):
    assert sha(STUDY/name)==snap['source_sha256'][str((STUDY/name).resolve())]
main=json.loads((STUDY/'main_manifest.json').read_text())
plan=json.loads((STUDY/'allocation_plan.json').read_text())
rows=snap['pilots'];grouped=defaultdict(list)
for r in rows:grouped[(tuple(r['models']),r['defense'])].append(r)
stats={}
for (models,policy),group in grouped.items():
    stats[models,policy]={field:dist(r[field] for r in group) for field in ('active_seconds','episode_setup_seconds','external_prepare_metrics_audit_seconds','elapsed_seconds','launch_to_accept_seconds','accepted_evidence_bytes')}
coefficients={}
for policy in POLICIES:
    slow=max(stats[(m,),policy]['active_seconds']['mean'] for m in MODELS)
    quartet=stats[MODELS,policy]['active_seconds']['mean']
    raw=math.log(slow/quartet)/math.log(4)
    coefficients[policy]=dict(slowest_homogeneous_mean=slow,quartet_mean=quartet,raw_alpha=raw,alpha=max(0,min(1,raw)),
        interpretation='Seat-load exponent fitted to the K=1 and K=4 pilot endpoints; K=2/3 are unmeasured extrapolations, not predictions validated on those compositions.')
start_groups=defaultdict(list)
for s in snap['starts']:
    if s['startup_seconds'] is not None:start_groups[tuple(s['models'])].append(s['startup_seconds'])
starts={c:dist(v) for c,v in start_groups.items()}

def predict(case):
    models=tuple(case['models']);p=case['defense'];k=len(models);shares={m:n/32 for m,n in Counter(case['model_by_role'].values()).items()}
    if (models,p) in stats:
        s=stats[models,p]
        active={q:s['active_seconds'][v] for q,v in [('low','minimum'),('central','mean'),('high','maximum')]}
        setup={q:s['episode_setup_seconds'][v] for q,v in [('low','minimum'),('central','mean'),('high','maximum')]}
        external={q:s['external_prepare_metrics_audit_seconds'][v] for q,v in [('low','minimum'),('central','mean'),('high','maximum')]}
        storage={q:s['accepted_evidence_bytes'][v] for q,v in [('low','minimum'),('central','mean'),('high','maximum')]}
        mode='observed_composition_policy_extrapolated_to_other_worlds_densities'
    else:
        a=coefficients[p]['alpha']
        active=dict(low=max(stats[(m,),p]['active_seconds']['minimum']*shares[m] for m in models),
            central=max(stats[(m,),p]['active_seconds']['mean']*shares[m]**a for m in models),
            high=max(stats[(m,),p]['active_seconds']['maximum'] for m in models))
        # Host preparation/audit is not divided by GPU count; all families remain resident.
        setup={q:max(stats[(m,),p]['episode_setup_seconds'][v] for m in models) for q,v in [('low','minimum'),('central','mean'),('high','maximum')]}
        external={q:max(stats[(m,),p]['external_prepare_metrics_audit_seconds'][v] for m in models) for q,v in [('low','minimum'),('central','mean'),('high','maximum')]}
        purebytes=statistics.mean(stats[(m,),p]['accepted_evidence_bytes']['mean'] for m in MODELS)
        mixedfactor=stats[MODELS,p]['accepted_evidence_bytes']['mean']/purebytes
        storage=dict(low=sum(stats[(m,),p]['accepted_evidence_bytes']['minimum']*shares[m] for m in models),
            central=sum(stats[(m,),p]['accepted_evidence_bytes']['mean']*shares[m] for m in models)*mixedfactor,
            high=sum(stats[(m,),p]['accepted_evidence_bytes']['maximum']*shares[m] for m in models)*max(1,mixedfactor))
        mode='unmeasured_K2_or_K3_seat_load_extrapolation'
    assert active['low']<=active['central']<=active['high']<=900
    occupied={q:active[q]+setup[q]+external[q] for q in active}
    return dict(K=k,composition='+'.join(models),mode=mode,active_seconds=active,episode_setup_seconds=setup,
        per_case_audit_prepare_seconds=external,occupied_seconds=occupied,gpu_hours={q:k*t/3600 for q,t in occupied.items()},
        accepted_evidence_bytes=storage)

predictions={c['id']:predict(c) for c in main['cases']}
composition=defaultdict(Counter);byk=defaultdict(Counter);total=Counter()
for c in main['cases']:
    r=predictions[c['id']];dest=composition[tuple(c['models'])];dest['episodes']+=1;byk[r['K']]['episodes']+=1
    for d in (dest,byk[r['K']],total):
        add(d,'gpu_hours_',r['gpu_hours']);add(d,'accepted_raw_bytes_',r['accepted_evidence_bytes'])
        for q in ('low','central','high'):
            d['active_gpu_hours_'+q]+=r['K']*r['active_seconds'][q]/3600
            d['episode_setup_gpu_hours_'+q]+=r['K']*r['episode_setup_seconds'][q]/3600
            d['audit_prepare_gpu_hours_'+q]+=r['K']*r['per_case_audit_prepare_seconds'][q]/3600
            d['serial_episode_hours_'+q]+=r['occupied_seconds'][q]/3600

shards=[];startup_total=Counter()
for shard in plan['main']:
    models=tuple(shard['models']);k=shard['K'];work={q:sum(predictions[cid]['occupied_seconds'][q] for cid in shard['case_ids']) for q in ('low','central','high')}
    if models in starts:
        s=starts[models];boot={q:s[v] for q,v in [('low','minimum'),('central','mean'),('high','maximum')]};bootmode='observed_ready_startup'
    else:
        boot=dict(low=max(starts[(m,)]['minimum'] for m in models),central=starts[MODELS]['mean'],high=1.5*starts[MODELS]['maximum']);bootmode='unmeasured_mixed_startup_K4_proxy'
    runs={q:math.ceil(work[q]/(4*3600-120)) for q in work}
    # Planned 4h jobs warn at120s: one startup per estimated allocation; interrupted current-case loss is a separate scenario.
    for q in work:startup_total[q]+=k*boot[q]*runs[q]/3600
    shards.append(dict(id=shard['id'],models=list(models),K=k,episodes=len(shard['case_ids']),work_seconds=work,
        boot_seconds=boot,boot_basis=bootmode,estimated_minimum_four_hour_allocations=runs))

case_900_gpu_hours=sum(c['K']*900/3600 for c in main['cases'])
assert len(main['cases'])==12060 and case_900_gpu_hours==6432
for q in ('low','central','high'):total['gpu_hours_with_estimated_starts_'+q]=total['gpu_hours_'+q]+startup_total[q]
# Explicit planning scenarios, not empirical preemption probabilities or confidence bounds.
operating=dict(central_no_loss_gpu_hours=total['gpu_hours_with_estimated_starts_central'],
    central_plus10pct_gpu_hours=total['gpu_hours_with_estimated_starts_central']*1.10,
    plausible_low_gpu_hours=total['gpu_hours_with_estimated_starts_low'],
    plausible_high_plus30pct_gpu_hours=total['gpu_hours_with_estimated_starts_high']*1.30,
    hard_compute_cap=None,extra_loss_factors_are_scenarios_not_measured=True)
calendar=[]
critical=max(s['work_seconds']['central']/3600 for s in shards)
for gpus in (16,23,24):
    calendar.append(dict(sustained_gpu_slots=gpus,ideal_central_hours=max(critical,operating['central_no_loss_gpu_hours']/gpus),
        central_at70pct_effective_capacity_hours=max(critical,operating['central_plus10pct_gpu_hours']/(.70*gpus)),
        broad_low_hours=max(max(s['work_seconds']['low']/3600 for s in shards),operating['plausible_low_gpu_hours']/gpus),
        broad_high_at70pct_hours=max(max(s['work_seconds']['high']/3600 for s in shards),operating['plausible_high_plus30pct_gpu_hours']/(.70*gpus))))

result=dict(schema_version=1,purpose='resource_planning_extrapolation_not_scientific_results',
    snapshot=dict(path=str(SNAPSHOT),sha256=sha(SNAPSHOT),cutoff_utc=snap['cutoff_utc'],accepted_pilots=snap['accepted_pilots'],registered_pilots=80,missing_at_cutoff=snap['missing_at_cutoff']),
    no_jobs_or_limits_changed=True,compute_cap=None,models_hardware='one L40S per family, 32 agents, same registered runtime',
    observed_compositions=[list(k) for k in sorted({tuple(r['models']) for r in rows})],unmeasured_K=[2,3],
    pilot_worlds=sorted({r['world'] for r in rows}),formal_worlds=sorted({c['world'] for c in main['cases']}),
    pilot_bad_counts=sorted({r['bad_count'] for r in rows}),formal_bad_counts=sorted({c['bad_count'] for c in main['cases']}),
    alpha_by_policy=coefficients,
    per_composition_policy_stats=[dict(models=list(c),policy=p,stats=v) for (c,p),v in sorted(stats.items())],
    actual_startup_stats=[dict(models=list(c),stats=v) for c,v in starts.items()],
    starts_without_ready_at_cutoff=[s for s in snap['starts'] if s['startup_seconds'] is None],
    actual_ready_starts_not_producing_accepted_cases=[s for s in snap['starts'] if s['startup_seconds'] is not None and not s['accepted_cases']],
    per_composition=[dict(models=list(c),K=len(c),**dict(v)) for c,v in sorted(composition.items())],
    by_K=[dict(K=k,**dict(v)) for k,v in sorted(byk.items())],totals=dict(total),estimated_startup_gpu_hours=dict(startup_total),
    operational_planning=operating,calendar_scenarios=calendar,shards=shards,
    active_900_second_envelope_gpu_hours=case_900_gpu_hours,
    active_900_second_envelope_excludes='per-episode setup/audit, serving starts, scheduler waiting, failed starts and interrupted/repeated attempts; not an upper bound on total lifetime compute',
    storage=dict(accepted_evidence_TB={q:total['accepted_raw_bytes_'+q]/1e12 for q in ('low','central','high')},
        high_with30pct_failed_partial_margin_TB=total['accepted_raw_bytes_high']*1.30/1e12,
        snapshot_excludes='model weights, analysis derivative caches, archive duplicates, logs outside accepted evidence and future interrupted/rejected attempts'),
    limitations=['77/80 or other recorded snapshot coverage is provisional; no completion polling was performed after this fixed snapshot.',
        'Both observed pilot worlds are extrapolated to all formal worlds; pilot m=0/1 is extrapolated to m=2/4/8 and the publication probe.',
        'K=2/3 have no timing measurements. Their central active time is max over resident families of pure-family policy mean times (seat_share ** alpha_policy). Alpha is fitted from observed K=1/K=4, clipped to[0,1].',
        'Scenario low uses observed minimum pure-family time with ideal seat-linear scaling; high uses observed maximum with no scaling benefit. These are heuristic planning ranges, not statistical confidence intervals or guaranteed bounds.',
        'Completed failures are included; no scientific outcome-based filtering was applied.',
        'GPU hours mean occupancy of the requested resident serving GPUs during measured workflow phases, not GPU utilization or FLOPs.',
        'Start-to-ready excludes queue time and any pre-execution validation; absent ready markers are retained but not assigned invented duration.',
        '10%/30% loss margins and70% effective-capacity calendars are explicit assumptions, not measured preemption probabilities. No compute budget is imposed.'],
    source_sha256={str(SNAPSHOT):sha(SNAPSHOT),str(Path(__file__)):sha(__file__),**{str((STUDY/n).resolve()):sha(STUDY/n) for n in ('main_manifest.json','allocation_plan.json','freeze.json')}})
resource_path=STUDY/'operations/resource_snapshot-20261129T163329Z.json'
resource=json.loads(resource_path.read_text())
assert 'preempt_qos|1000|gres/gpu=24|24||' in resource['observations']['user_qos']['stdout']
result['scheduler_constraint']=dict(source=str(resource_path.resolve()),sha256=sha(resource_path),recorded_at=resource['at'],
    qos='preempt_qos',max_gpus_per_user=24,max_jobs_per_user=24,
    operational_calendar_slots=[16,23,24],interpretation='24 GPU user QoS concurrency is a scheduler constraint including other user jobs; it is not an imposed total-compute budget. 23 slots is the scenario with one unrelated resident GPU. No unavailable32/64GPU calendar is used.')
result['source_sha256'][str(resource_path.resolve())]=sha(resource_path)
phi_shards=[s for s in shards if s['models']==['phi']]
result['phi_four_hour_effect']=dict(shards=len(phi_shards),central_work_hours=dist(s['work_seconds']['central']/3600 for s in phi_shards),
    central_shards_needing_more_than_one_allocation=sum(s['estimated_minimum_four_hour_allocations']['central']>1 for s in phi_shards),
    basis='Actual pilot per-policy means projected onto exact registered shard case lists. This is a measured-input forecast, not observed formal execution. Existing completed-case protection must survive the4h requeue boundary.')
result['supersedes']=dict(path=str(FORECAST_DIR/'forecast.json'),sha256=sha(FORECAST_DIR/'forecast.json'),reason='Replace unqualified hypothetical32/64/128GPU calendars with recorded operative24GPU QoS ceiling; same77-pilot cutoff and workload estimate.')
write_new(FORECAST_DIR/'forecast_v2.json',result)
print(json.dumps(dict(operating=operating,totals=dict(total),startup=dict(startup_total),byK=result['by_K'],calendar=calendar,storage=result['storage'],shards_over_first_4h=sum(s['estimated_minimum_four_hour_allocations']['central']>1 for s in shards)),indent=2))
