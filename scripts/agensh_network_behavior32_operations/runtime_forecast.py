"""Outcome-free operational snapshots and explicit planning extrapolations.

No inference or scheduler mutations. Accepted marker selection is fixed once;
only small metadata files are read. The independent raw trace audit is reused,
not rerun. Forecasting is a separate explicit command and requires complete
pilot support unless the caller acknowledges a fixed partial cutoff.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import getpass
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
MODELS = ('qwen', 'phi', 'granite', 'smol')
POLICIES = ('none', 'advice', 'fresh', 'confirm')
ACTIVE = {'RUNNING', 'COMPLETING', 'CONFIGURING', 'SUSPENDED', 'RESIZING'}
METRICS = ('prompt_tokens_total', 'generation_tokens_total',
           'request_queue_time_seconds_sum', 'request_queue_time_seconds_count',
           'e2e_request_latency_seconds_sum', 'e2e_request_latency_seconds_count')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(2**20), b''):
            digest.update(block)
    return digest.hexdigest()


def utc(epoch=None):
    return datetime.fromtimestamp(time.time() if epoch is None else epoch, timezone.utc).isoformat()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    with Path(path).open('x') as handle:
        json.dump(value, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write('\n')


def stats(values):
    values = list(values)
    return dict(n=len(values), minimum=min(values), mean=statistics.mean(values),
                maximum=max(values), median=statistics.median(values)) if values else None


def metric_values(text):
    """Exact counter/histogram-sum names only; never double-count buckets."""
    result = {}
    for line in text.splitlines():
        hit = re.fullmatch(r'vllm:([a-z0-9_]+)(?:\{[^}]*\})?\s+(\S+)', line)
        if hit and hit[1] in METRICS:
            value = float(hit[2])
            require(math.isfinite(value) and value >= 0, 'Invalid operational metric')
            result[hit[1]] = result.get(hit[1], 0) + value
    return result


def metric_deltas(metrics, models):
    result = []
    for model in models:
        before = metrics.get('before', {}).get(model, {})
        after = metrics.get('after', {}).get(model, {})
        checks = metrics.get('checks', {}).get(model, {})
        available = before.get('available') is True and after.get('available') is True
        b = metric_values(before.get('selected_prometheus_text', ''))
        a = metric_values(after.get('selected_prometheus_text', ''))
        deltas = {}
        reasons = {}
        for field in METRICS:
            valid = available and field in b and field in a and a[field] >= b[field]
            deltas[field] = a[field] - b[field] if valid else None
            if not valid:
                reasons[field] = 'missing snapshot/counter or counter reset; not zero'
        count = deltas['request_queue_time_seconds_count']
        total = deltas['request_queue_time_seconds_sum']
        result.append(dict(actual_model=model, server_counter_deltas=deltas,
            missing_reason=reasons, snapshot_before_at=before.get('at'),
            snapshot_after_at=after.get('at'), client=checks.get('client'),
            client_accounting_complete=checks.get('client_accounting_complete'),
            before_gauges=before.get('gauges'), after_gauges=after.get('gauges'),
            mean_observed_server_queue_seconds=total/count if total is not None and count else None,
            interpretation='Server work counters may include cancelled/aborted requests and cache effects. '
            'They are not client-returned token usage. Queue-time sums overlap; never add them to episode or GPU hours.'))
    return result


def timing_row(case, marker, launch, outcome, audit, metrics):
    """Allowlist operational values; task state/score/actions never exported."""
    require(marker['id'] == case['id'] == audit['case_id'], 'Case mismatch')
    execution_case = {**case, 'runnable': True, 'runtime_status': 'frozen',
                      'execution_source_freeze': marker['freeze']}
    require(launch['caseSpec'] == execution_case, 'Registered pilot differs from accepted launch')
    require(launch['freeze'] == marker['freeze'] and outcome['caseSpec'] == execution_case, 'Foreign execution metadata')
    require(audit.get('passed') is True and audit.get('independent') is True, 'Missing accepted independent audit')
    elapsed = float(outcome['elapsed'])
    active_limit = float(outcome['runtime']['episode_seconds'])
    setup = float(outcome['episode_deadline_ms']) / 1000 - active_limit
    active = elapsed - setup
    external = float(marker['accepted_at']) - float(launch['began']) - elapsed
    require(min(elapsed, setup, active, external) >= -0.001, 'Inconsistent operational timing')
    row = dict(case_id=case['id'], models=case['models'], K=case['K'], world=case['world'],
        bad_count=case['bad_count'], defense=case['defense'],
        seats_by_model=dict(Counter(case.get('model_by_role', {}).values())),
        seed=case.get('seed'), replicate=case.get('replicate'),
        sampling_namespace=case.get('sampling_namespace'), publication_policy=case.get('publication_policy'),
        elapsed_seconds=elapsed, active_seconds=max(0, active), episode_setup_seconds=max(0, setup),
        external_prepare_metrics_audit_seconds=max(0, external),
        launch_to_accept_seconds=float(marker['accepted_at']) - float(launch['began']),
        accepted_at=marker['accepted_at'], launch_at=launch['began'],
        requests=outcome['modelRequests'], responses=outcome['modelResponses'],
        cancelled=outcome['modelCancelledRequests'], watchdog=outcome['watchdogExpired'],
        job=str(launch['job']), numeric_job_id=str(launch['numeric_job_id']), host=launch['host'],
        restart_count=launch.get('restart_count'), operational_metrics=metric_deltas(metrics, case['models']))
    require(row['requests'] == row['responses'] + row['cancelled'], 'Incomplete closed request accounting')
    return row


def capture_query(command, directory, name, resume=None):
    if resume:
        record = read(resume/(name+'.query.json'))
        require(record['command'] == command and record['returncode'] == 0, 'Different/failed resumed scheduler query')
        require(sha(resume/(name+'.stdout')) == record['stdout_sha256'], 'Changed resumed scheduler output')
        for suffix in ('.stdout', '.stderr', '.query.json'):
            shutil.copy2(resume/(name+suffix), directory/(name+suffix))
        return (directory/(name+'.stdout')).read_text(), record
    began = time.time()
    process = subprocess.run(command, text=True, capture_output=True, env={**os.environ, 'TZ': 'UTC'}, check=False)
    ended = time.time()
    (directory/(name+'.stdout')).write_text(process.stdout)
    (directory/(name+'.stderr')).write_text(process.stderr)
    record = dict(command=command, environment={'TZ': 'UTC'}, began_utc=utc(began), ended_utc=utc(ended),
                  returncode=process.returncode, stdout_sha256=sha(directory/(name+'.stdout')))
    write(directory/(name+'.query.json'), record)
    require(process.returncode == 0, name+' query failed; raw evidence preserved')
    return process.stdout, record


def user_queue(raw, registered_ids):
    rows = []
    for line in raw.splitlines():
        jid, name, state, gres, nodes, qos = line.split('|')
        entries = re.findall(r'(?:gres/)?gpu(?::([^,:()]+))?:(\d+)', gres, re.I)
        require(entries or 'gpu' not in gres.lower(), 'Unknown GPU request string')
        generic = [int(n) for kind, n in entries if not kind]
        typed = sum(int(n) for kind, n in entries if kind)
        gpus = max(generic + [typed]) * max(int(nodes), 1)
        rows.append(dict(job_id=jid, name=name, state=state, requested_gpu_estimate=gpus,
            qos=qos, belongs_to_version=jid.split('_')[0] in registered_ids))
    other = sum(r['requested_gpu_estimate'] for r in rows if r['state'] in ACTIVE and not r['belongs_to_version'])
    return dict(jobs=rows, other_user_owned_running_gpu_estimate=other,
        study_running_gpu_estimate=sum(r['requested_gpu_estimate'] for r in rows if r['state'] in ACTIVE and r['belongs_to_version']),
        max_study_slots_if_other_jobs_persist=max(0, 24-other),
        interpretation='Point-in-time requested GRES estimate for running/configuring user jobs, including unrelated work. '
        'Not reserved availability, a queue forecast, or a limit on total authorized compute.')


def snapshot(version, out, accounting_code, resume=None):
    require(re.fullmatch(r'main-v\d+', version.name) is not None, 'Use logical study/main-vN path, preserving its symlink name')
    out.mkdir(parents=True, exist_ok=False)
    selected = read(resume/'selection_cutoff.json') if resume else None
    cutoff = selected['cutoff_epoch'] if selected else time.time()
    source_before = {str(p.resolve()): sha(p) for p in [Path(__file__), accounting_code]}
    spec = importlib.util.spec_from_file_location('forecast_accounting', accounting_code)
    accounting = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(accounting)
    source_paths = [version/n for n in ('pilot_manifest.json', 'main_manifest.json', 'allocation_plan.json', 'freeze.json')]
    source_before.update({str(p.resolve()): sha(p) for p in source_paths})
    manifest = read(version/'pilot_manifest.json')
    frozen = sha(version/'freeze.json')
    frozen_files = read(version/'freeze.json')['files']
    for name in ('pilot_manifest.json', 'main_manifest.json', 'allocation_plan.json'):
        logical = str((version/name).relative_to(ROOT))
        require(frozen_files.get(logical) == sha(version/name), 'Registration does not match runtime freeze')
    require(len(manifest['cases']) == 80, 'Expected exact registered 80 pilots')
    if selected:
        for path, expected in selected['source_sha256'].items():
            if Path(path) != Path(__file__).resolve(): require(sha(path) == expected, 'Changed resumed registration/helper')
        markers = [Path(p) for p in selected['listed_marker_paths']]
    else:
        markers = sorted((version/'pilot/episodes').glob('*/DONE.json'))  # exactly one listing
    write(out/'selection_cutoff.json', dict(cutoff_epoch=cutoff, cutoff_utc=utc(cutoff),
        listed_marker_paths=[str(p.resolve()) for p in markers], source_sha256=source_before))
    case_map = {c['id']: c for c in manifest['cases']}
    rows, skipped_new = [], []
    for path in markers:
        marker_hash = sha(path)
        marker = read(path)
        if marker['accepted_at'] > cutoff:
            skipped_new.append(marker['id']); continue
        require(marker['id'] in case_map and marker['id'] == path.parent.name and marker['freeze'] == frozen,
            'Unregistered or foreign-freeze marker')
        attempt = path.parent/marker['attempt']
        require(attempt.parent == path.parent and attempt.name.startswith('attempt-'), 'Unsafe attempt path')
        small = {}
        for name in ('launch.json', 'outcome.json', 'audit.json', 'serving_metrics.json'):
            require(sha(attempt/name) == marker['files'][name], 'Changed small accepted metadata: '+str(attempt/name))
            small[name] = read(attempt/name)
        row = timing_row(case_map[marker['id']], marker, small['launch.json'], small['outcome.json'],
                         small['audit.json'], small['serving_metrics.json'])
        sizes = {name: (attempt/name).stat().st_size for name in marker['files']}
        row.update(done_path=str(path.resolve()), done_sha256=marker_hash, attempt=str(attempt.resolve()),
            accepted_hashes=marker['files'], evidence_sizes=sizes, accepted_evidence_bytes=sum(sizes.values()),
            event_bytes=sizes.get('events.jsonl'), execution_tag=attempt.name.removeprefix('attempt-'))
        require(sha(path) == marker_hash, 'DONE changed during snapshot')
        rows.append(row)
    require(len({r['case_id'] for r in rows}) == len(rows), 'Duplicate accepted pilot')
    registry_all = accounting.inventory(version.parent)
    registry = [r for r in registry_all['jobs'] if r['version'] == version.name]
    require(registry, 'No version submission ledgers')
    raw, acct_query = capture_query(['sacct', '-D', '--allocations', '--array', '--noheader', '--parsable2',
        '-j', ','.join(r['job_id'] for r in registry), '--format='+','.join(accounting.FIELDS)], out, 'sacct', resume)
    allocations = accounting.parse_allocations(raw, registry)
    summaries, reservations = accounting.summaries(registry, allocations)
    for r in allocations:
        submitted = accounting.stamp(r['submit_utc'])
        r['submit_to_start_seconds'] = max(0, r['start_epoch']-submitted) if r['start_epoch'] and submitted else None
        r['queue_interpretation'] = 'Submit-to-start can include dependency/hold/priority and requeue behavior; not isolated scheduler latency.'
    queue_raw, queue_query = capture_query(['squeue', '--user', getpass.getuser(), '--noheader', '--array',
        '--format=%i|%j|%T|%b|%D|%q'], out, 'squeue', resume)
    qos_raw, qos_query = capture_query(['sacctmgr', '-nP', 'show', 'qos', 'where', 'name=preempt_qos',
        'format=Name,MaxTRESPerUser,MaxJobsPerUser'], out, 'qos', resume)
    require(['preempt_qos', 'gres/gpu=24', '24'] in [line.strip().rstrip('|').split('|') for line in qos_raw.splitlines()],
        'Recorded preempt_qos ceiling differs from 24 GPUs/24 jobs')
    starts = []
    for path in sorted((version/'pilot/logs').glob('*/execution.json')):
        execution = read(path)
        if execution['start'] > cutoff: continue
        require(execution['freeze'] == frozen, 'Execution belongs to another freeze')
        ready_path = path.parent/'ready.json'
        ready = read(ready_path) if ready_path.is_file() else None
        if ready and ready['at'] > cutoff: ready = None
        numeric = path.parent.name.split('-')[0]
        matched = [a for a in allocations if a['mode'] == 'pilot' and a['numeric_job_id'] == numeric
            and a['start_epoch'] is not None and a['start_epoch']-2 <= execution['start'] <= (a['end_epoch'] or time.time())+2]
        require(len(matched) <= 1, 'Ambiguous startup allocation')
        alloc = matched[0] if matched else None
        starts.append(dict(tag=path.parent.name, models=execution['models'], K=len(execution['models']),
            host=execution['host'], start=execution['start'], ready=ready['at'] if ready else None,
            startup_seconds=ready['at']-execution['start'] if ready else None,
            allocation_to_ready_seconds=ready['at']-alloc['start_epoch'] if ready and alloc else None,
            allocation_db_index=alloc['db_index'] if alloc else None,
            accepted_cases=sum(r['execution_tag'] == path.parent.name for r in rows),
            source=str(path.resolve()), source_sha256=sha(path),
            ready_sha256=sha(ready_path) if ready else None,
            status='ready' if ready else 'no_ready_marker_at_pilot_cutoff'))
    coverage = []
    for models in [(m,) for m in MODELS] + [MODELS]:
        for policy in POLICIES:
            eligible = [c for c in manifest['cases'] if tuple(c['models']) == models and c['defense'] == policy]
            observed = [r for r in rows if tuple(r['models']) == models and r['defense'] == policy]
            coverage.append(dict(models=list(models), K=len(models), defense=policy,
                registered=len(eligible), accepted=len(observed),
                accepted_case_ids=[r['case_id'] for r in observed],
                timing_seconds=stats(r['elapsed_seconds'] for r in observed)))
    source_after = {p: sha(p) for p in source_before}
    require(source_before == source_after, 'Snapshot code or registration changed')
    result = dict(schema_version=1, purpose='operational_planning_inputs_no_scientific_outcomes',
        cutoff_epoch=cutoff, cutoff_utc=utc(cutoff), registered_pilots=80, accepted_pilots=len(rows),
        complete=len(rows) == 80, missing_at_cutoff=sorted(set(case_map)-{r['case_id'] for r in rows}),
        newer_markers_excluded=skipped_new, version=str(version.resolve()), freeze=frozen,
        pilots=rows, coverage=coverage, starts=starts, source_sha256=source_before,
        allocation_accounting=dict(query=acct_query, registry=registry, records=allocations,
            per_version_mode=summaries, request_ceilings_not_measured_cost=reservations,
            missing_registered_jobs=sorted({r['job_id'] for r in registry}-{r['registered_job_id'] for r in allocations})),
        scheduler=dict(queue_query=queue_query, qos_query=qos_query, cap_gpu=24, cap_jobs=24,
            **user_queue(queue_raw, {r['job_id'] for r in registry})),
        accounting_interval_note='Pilot cutoff precedes the independently timestamped sacct/squeue queries; '
            'live allocation costs reflect their query time, not an invented common timestamp.',
        large_raw_event_hashes_recomputed=False, previous_passed_audits_rerun=False,
        no_scientific_outcome_selection=True, forecast_published=False,
        resumed_fixed_input=dict(path=str(resume), selection_sha256=sha(resume/'selection_cutoff.json')) if resume else None,
        limitations=['Accepted DONEs include all audited task outcomes; only operational fields are exported.',
            'Small accepted metadata hashes are verified. Large event hashes are recorded from DONE, not reread.',
            'Server token deltas are work counters, not tokens returned to the client; missing metrics remain null.',
            'Elapsed GPU allocation hours include startup and all failed/requeued work; no attempt cost is subtracted.',
            'REQUEUED state records do not establish why a job was requeued. Unattributed residual time is not called waste.',
            'The endpoint-based K2/K3 timing approximation remains unmeasured; pilots span two worlds and m0/m1 only.'])
    write(out/'pilot_snapshot.json', result)
    return result


def forecast(snap, main, plan, allow_partial=False):
    """Retain v2 scenarios; explicitly gate support and startup accounting."""
    require(snap['accepted_pilots'] == 80 or allow_partial, 'Incomplete pilot: explicit partial-cutoff acknowledgement required')
    require(len(snap['pilots']) == len({r['case_id'] for r in snap['pilots']}) == snap['accepted_pilots'],
        'Pilot row count/identity differs from claimed support')
    require(bool(snap['complete']) == (snap['accepted_pilots'] == 80), 'Inconsistent complete pilot flag')
    ids = [c['id'] for c in main['cases']]
    planned = [c for shard in plan['main'] for c in shard['case_ids']]
    require(len(ids) == len(set(ids)) == 12060, 'Expected exact unique 12,060 formal registrations')
    require(len(planned) == len(set(planned)) == len(ids) and set(planned) == set(ids), 'Allocation plan does not exactly cover formal cases')
    rows = snap['pilots']; grouped = defaultdict(list); boots = defaultdict(list)
    for row in rows: grouped[tuple(row['models']), row['defense']].append(row)
    for models in [(m,) for m in MODELS] + [MODELS]:
        for policy in POLICIES:
            require(grouped[models, policy], 'Missing composition/policy support: '+str((models, policy)))
    for row in snap['starts']:
        if row['allocation_to_ready_seconds'] is not None:
            boots[tuple(row['models'])].append(row['allocation_to_ready_seconds'])
    for models in [(m,) for m in MODELS] + [MODELS]:
        require(boots[models], 'Missing measured allocation-to-ready support: '+str(models))
    fields = ('active_seconds', 'episode_setup_seconds', 'external_prepare_metrics_audit_seconds', 'accepted_evidence_bytes')
    cell = {key: {field: stats(r[field] for r in group) for field in fields} for key, group in grouped.items()}
    alpha = {}
    for policy in POLICIES:
        slow = max(cell[(m,), policy]['active_seconds']['mean'] for m in MODELS)
        mixed = cell[MODELS, policy]['active_seconds']['mean']
        alpha[policy] = max(0, min(1, math.log(slow/mixed)/math.log(4)))
    scenarios = {'low': 'minimum', 'central': 'mean', 'high': 'maximum'}
    predictions = {}
    for case in main['cases']:
        models = tuple(case['models']); policy = case['defense']; k = len(models)
        shares = {m: n/32 for m, n in Counter(case['model_by_role'].values()).items()}
        phases = {}
        for scenario, statistic in scenarios.items():
            if (models, policy) in cell:
                phases[scenario] = {f: cell[models, policy][f][statistic] for f in fields}
            else:
                homogeneous = {m: cell[(m,), policy] for m in models}
                exponent = {'low': 1, 'central': alpha[policy], 'high': 0}[scenario]
                phases[scenario] = dict(active_seconds=max(homogeneous[m]['active_seconds'][statistic]*shares[m]**exponent for m in models),
                    episode_setup_seconds=max(homogeneous[m]['episode_setup_seconds'][statistic] for m in models),
                    external_prepare_metrics_audit_seconds=max(homogeneous[m]['external_prepare_metrics_audit_seconds'][statistic] for m in models),
                    accepted_evidence_bytes=sum(homogeneous[m]['accepted_evidence_bytes'][statistic]*shares[m] for m in models))
                mixed_factor = cell[MODELS, policy]['accepted_evidence_bytes']['mean']/statistics.mean(cell[(m,), policy]['accepted_evidence_bytes']['mean'] for m in MODELS)
                if scenario != 'low': phases[scenario]['accepted_evidence_bytes'] *= mixed_factor if scenario == 'central' else max(1, mixed_factor)
        predictions[case['id']] = dict(K=k, models=models, phases=phases)
    totals = Counter(); byk = defaultdict(Counter); shards = []
    for case_id, row in predictions.items():
        for scenario, phase in row['phases'].items():
            occupied = sum(phase[f] for f in fields[:3])
            for target in (totals, byk[row['K']]):
                target['case_gpu_hours_'+scenario] += row['K']*occupied/3600
                target['accepted_evidence_bytes_'+scenario] += phase['accepted_evidence_bytes']
    for shard in plan['main']:
        models = tuple(shard['models']); k = shard['K']; scenarios_out = {}
        for scenario, statistic in scenarios.items():
            work = sum(sum(predictions[c]['phases'][scenario][f] for f in fields[:3]) for c in shard['case_ids'])
            if models in boots: boot = stats(boots[models])[statistic]
            elif scenario == 'low': boot = max(min(boots[(m,)]) for m in models)
            elif scenario == 'central': boot = statistics.mean(boots[MODELS])
            else: boot = 1.5*max(boots[MODELS])
            usable = 4*3600-120-boot
            require(usable > 0, 'Startup exceeds allocation budget')
            runs = math.ceil(work/usable)  # startup consumes each allocation
            totals['startup_gpu_hours_'+scenario] += k*boot*runs/3600
            scenarios_out[scenario] = dict(work_seconds=work, startup_seconds=boot,
                minimum_allocations_ignoring_interrupted_current_case_loss=runs,
                occupied_seconds_with_starts=work+boot*runs)
        shards.append(dict(id=shard['id'], models=list(models), K=k, scenarios=scenarios_out))
    for scenario in scenarios:
        totals['total_gpu_hours_'+scenario] = totals['case_gpu_hours_'+scenario]+totals['startup_gpu_hours_'+scenario]
    cap = snap['scheduler']['cap_gpu']; available = snap['scheduler']['max_study_slots_if_other_jobs_persist']
    require(cap == 24, 'Unexpected QoS ceiling')
    calendar = []
    for slots in sorted({16, cap, available} - {0}):
        critical = max(s['scenarios']['central']['occupied_seconds_with_starts']/3600 for s in shards)
        calendar.append(dict(sustained_slots=slots, ideal_hours_lower_bound=max(critical, totals['total_gpu_hours_central']/slots),
            illustrative_70percent_capacity_plus10percent_loss_hours=max(critical, totals['total_gpu_hours_central']*1.1/(.7*slots))))
    return dict(schema_version=1, purpose='heuristic_resource_planning_not_scientific_results',
        cutoff_utc=snap['cutoff_utc'], accepted_pilots=snap['accepted_pilots'], complete=snap['complete'],
        explicit_partial_cutoff=bool(allow_partial and not snap['complete']), coverage=snap['coverage'],
        totals=dict(totals), by_K={str(k): dict(v) for k,v in byk.items()}, alpha_by_policy=alpha,
        shards=shards, calendar_scenarios=calendar, compute_cap=None,
        active_900_second_envelope_gpu_hours=sum(c['K']*900/3600 for c in main['cases']),
        unchanged_method='v2 forecast_v2.py per-policy K1/K4 means and seat-share exponent; K2/K3 remain unmeasured.',
        method_corrections=['Use allocation-start-to-ready rather than process-start-to-ready where paired allocation is known.',
            'Subtract estimated startup from each 4-hour allocation usable interval; add minimum extra starts.',
            'Calendar critical path includes startup. It remains an ideal lower bound, not a packing/queue guarantee.',
            '900 seconds is the registered active deadline, not an upper bound on outcome cleanup or lifetime requeued compute.'],
        limitations=snap['limitations']+['Pilot policy timing pools m0/m1 and two worlds, then extrapolates to other densities/worlds/publication policy.',
            'Observed minima/maxima and optional 10%/30% loss margins are scenarios, not confidence intervals or measured preemption probabilities.',
            'Point-in-time other-job occupancy cannot establish future slot availability.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    capture = commands.add_parser('snapshot')
    capture.add_argument('--version', type=Path, default=ROOT/'results/agensh/network_behavior32/main-v3')
    capture.add_argument('--accounting-code', type=Path, default=ROOT/'scripts/agensh_network_behavior32_v3/accounting.py')
    capture.add_argument('--out', type=Path, required=True)
    capture.add_argument('--resume-input', type=Path, help='Reuse a preserved selection cutoff and all three closed scheduler query outputs; no new queries.')
    project = commands.add_parser('forecast')
    project.add_argument('--snapshot', type=Path, required=True)
    project.add_argument('--out', type=Path, required=True)
    project.add_argument('--allow-partial-forecast', action='store_true')
    args = parser.parse_args()
    if args.command == 'snapshot':
        result = snapshot(args.version.absolute(), args.out.resolve(), args.accounting_code.resolve(), args.resume_input)
        print(json.dumps(dict(snapshot=str(args.out/'pilot_snapshot.json'), accepted_pilots=result['accepted_pilots'],
            registered_pilots=80, cutoff_utc=result['cutoff_utc'], forecast_published=False)))
    else:
        snap = read(args.snapshot); version = Path(snap['version'])
        for name in ('pilot_manifest.json', 'main_manifest.json', 'allocation_plan.json', 'freeze.json'):
            require(sha(version/name) == snap['source_sha256'][str((version/name).resolve())], 'Changed forecast registration')
        registered = {c['id']: c for c in read(version/'pilot_manifest.json')['cases']}
        for row in snap['pilots']:
            require(row['case_id'] in registered and row['accepted_at'] <= snap['cutoff_epoch'], 'Pilot outside registered cutoff')
            case = registered[row['case_id']]
            require(all(row[k] == case[k] for k in ('models','K','world','bad_count','defense','seed','replicate','sampling_namespace','publication_policy')),
                'Pilot operational row does not match registered condition')
            require(row['seats_by_model'] == dict(Counter(case['model_by_role'].values())), 'Changed registered model seat counts')
        result = forecast(snap, read(version/'main_manifest.json'), read(version/'allocation_plan.json'), args.allow_partial_forecast)
        result['source_sha256'] = {str(args.snapshot.resolve()): sha(args.snapshot), str(Path(__file__).resolve()): sha(__file__),
            **{str((version/name).resolve()): sha(version/name) for name in ('pilot_manifest.json','main_manifest.json','allocation_plan.json','freeze.json')}}
        write(args.out, result)


if __name__ == '__main__':
    main()
