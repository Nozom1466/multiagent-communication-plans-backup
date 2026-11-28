"""Forecast four-GPU service demand from real pilot timings, independently of queue delay."""
import json
import math
from statistics import mean


def read(path):
    return json.loads(path.read_text())


def forecast(stages):
    rows = {}
    for name, inputs in stages.items():
        run_seconds = inputs['boot_seconds'] + 12 * mean(inputs['measured_seconds'])
        shards = inputs['shards']
        rows[name] = dict(
            episodes=12 * shards, shards=shards,
            pilot_episode_seconds=[round(v, 3) for v in inputs['measured_seconds']],
            boot_seconds=round(inputs['boot_seconds'], 3),
            estimated_gpu_hours=round(shards * 4 * run_seconds / 3600, 4),
            serial_wall_hours=round(shards * run_seconds / 3600, 4),
            six_slot_wall_hours=round(math.ceil(shards / 6) * run_seconds / 3600, 4),
        )
    totals = {metric:round(sum(v[metric] for v in rows.values()), 4)
              for metric in ('estimated_gpu_hours', 'serial_wall_hours', 'six_slot_wall_hours')}
    return dict(by_stage=rows, total=totals)


def calibration(out, certificate):
    manifest = read(out/'manifest.json')
    stages = {name:dict(boot_seconds=0, measured_seconds=[],
                        shards=len({c['shard'] for c in manifest['cases'] if c['stage'] == name}))
              for name in ('pure', 'mixed')}
    boot = []
    for case in manifest['pilot_cases']:
        home = out/'pilot'/case['id']
        marker = read(home/'DONE.json')
        trial = home/marker['attempt']
        launch = read(trial/'launch.json')
        ready = read(out/'logs'/launch['physical']/'ready.json')
        boot.append(ready['ready'] - ready['start'])
        row = stages['pure' if len(case['models']) == 1 else 'mixed']
        row['measured_seconds'].append(read(trial/'outcome.json')['elapsed'])
    if len(certificate['selected']) != 4 or any(len(row['measured_seconds']) != 2 for row in stages.values()):
        raise ValueError('Resource estimate requires the four certified pilots')
    for inputs in stages.values():
        inputs['boot_seconds'] = max(boot)
    return forecast(stages)


def usage(accounting):
    data = read(accounting)
    return dict(at=data.get('time') or data['at'], accepted=data['complete'],
                gpu_hours={k:round(v, 4) for k,v in data['gpu_hours'].items()},
                total_gpu_hours=round(sum(data['gpu_hours'].values()), 4))


def estimate(out, certificate=None):
    baseline = out.parent/'native32'
    result = dict(
        fixed_allocation=dict(nodes=1, gpu='4 NVIDIA L40S', cpu=16, memory_gib=160,
                              account='cx', partition='preempt', qos='preempt_qos',
                              array_concurrency=6, user_qos_gpu_limit=24, study_budget_ceiling=None),
        eligibility_snapshot=dict(at='2026-11-25T00:19:00-05:00', entitled_partition_nodes_with_l40s=51,
            nodes_with_entire_requested_bundle_free_at_snapshot=0,
            source='BABEL sacctmgr show assoc/qos and scontrol show partition/nodes',
            other_partitions='general lacks normal QoS; aisdm, msp and swl_general lack account QoS. '
                             'brisket has A6000 and flame-earlybirds has H100. preempt_cpu_qos permits zero GPUs.'),
        cooperative_measured_usage=usage(baseline/'accounting.json'),
        cooperative_pilot_forecast_for_360_formal=forecast(read(baseline/'allocation_plan.json')),
        review_measured_usage=usage(out/'accounting.json'),
        review_pilot_forecast_for_360_formal=None,
        refresh='The scheduler refreshes once the four review pilots pass the independent stage certificate. '
                'For each stage use the two native outcome.elapsed values and the maximum measured service warm-up time. '
                'Per shard estimate is one warm-up plus 12 mean pilot durations; four GPUs share that allocation.',
        wall_time='Pure and mixed stages run sequentially. The six-slot estimate assumes no queue, no losses and six '
                  'available four-GPU allocations; the serial estimate assumes one. Queue wait, reboots after preemption, '
                  'pilot duration and audit time are excluded from these formal-work forecasts. Future queue delay is unknown.',
        sampling='The four pilots cover two worlds using Qwen-only and four-family mixtures. Estimates extrapolate '
                 'to other model/seed configurations; Slurm measured usage includes awarded time for interrupted attempts.',
    )
    if certificate is not None:
        result['review_pilot_forecast_for_360_formal']=calibration(out,certificate)
        result['review_certified_at']=certificate['time']
    return result
