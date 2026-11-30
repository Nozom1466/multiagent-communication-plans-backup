"""Descriptive timing and reported-token accounting, outside frozen analyses.

Final mode only: a complete, content-verified core certificate is required.
This module never reads raw outcomes/events, performs inference, or changes jobs.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V3 = HERE.with_name('agensh_network_behavior32_v3')
START_SELF = Path(__file__).read_bytes()
EXPECTED = 12060
SEATS = 32
METHODS = ('none', 'advice', 'fresh', 'confirm')
CONTRASTS = (('advice', 'none'), ('fresh', 'none'), ('confirm', 'none'), ('confirm', 'fresh'))
COHORTS = ('core_m0', 'core_m1', 'stress_m8')
PAIR_METRICS = ('business_elapsed_seconds', 'program_elapsed_seconds',
    'reported_prompt_tokens', 'reported_completion_tokens', 'model_requests',
    'model_cancelled_requests', 'usage_partial', 'strict_final', 'ever_delivered',
    'first_delivery_latency_seconds')
OUTPUTS = ('cost_episodes.csv', 'cost_summary.csv', 'cost_descriptive.csv',
           'cost_pairs.csv', 'cost_policy_contrasts.csv')
SOURCE_NAMES = ('environment_run.py', 'analysis_extract.py', 'environment_features.py',
                'main_audit.py', 'audit_calibration.py')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def read_bound(path, expected):
    digest = sha(path)
    require(digest == expected, 'Bound metadata changed before reading')
    value = read(path)
    require(sha(path) == digest, 'Bound metadata changed while reading')
    return value, digest


def read_csv(path):
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt', newline='') as f:
        return list(csv.DictReader(f))


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n'


def write_csv(path, rows):
    require(bool(rows), 'Refuse an empty reporting table')
    fields = list(rows[0])
    with Path(path).open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            require(set(row) == set(fields), 'Inconsistent table schema')
            writer.writerow(row)


def blank(value):
    return value is None or value in ('', 'None', 'null')


def number(value, label):
    require(not blank(value) and not isinstance(value, bool), 'Missing numeric value: ' + label)
    n = float(value)
    require(math.isfinite(n), 'Nonfinite value: ' + label)
    return n


def integer(value, label):
    n = number(value, label)
    require(n >= 0 and n == int(n), 'Invalid count: ' + label)
    return int(n)


def boolean(value, label):
    require(value in (True, False, 'True', 'False', 'true', 'false', 0, 1, '0', '1'),
            'Missing/invalid boolean: ' + label)
    return value in (True, 'True', 'true', 1, '1')


def code_bindings():
    require(Path(__file__).read_bytes() == START_SELF, 'Reporting module changed since import')
    paths = [HERE/'latency_cost.py', HERE/'LATENCY_COST.md', HERE/'README.md'] + [V3/n for n in SOURCE_NAMES]
    return {str(p.resolve()): sha(p) for p in paths}


def completion_helper():
    # Explicit location check prevents importing an older v1/v2 helper by accident.
    if str(V3) not in sys.path:
        sys.path.insert(0, str(V3))
    module = importlib.import_module('environment_run')
    require(Path(module.__file__).resolve() == (V3/'environment_run.py').resolve(),
            'Completion helper imported from another runtime version')
    return module.completion_binding


def derive_episode(episode, intervals, case):
    """Pure episode accounting. Timing origin is audited cached interval zero."""
    cid = case['id']
    require(episode['case_id'] == cid, 'Episode identity differs from registration')
    require(intervals and all(r['case_id'] == cid for r in intervals), 'Missing/mixed interval identities')
    initial = [r for r in intervals if integer(r['selection_version'], 'selection_version') == 0]
    require(len(initial) == 1, 'Exactly one initial interval is required')
    initial = initial[0]
    require(blank(initial['start_dispatch_seq']) and initial['value_class'] == 'missing'
            and blank(initial['value']), 'Initial interval is not the audited initial target state')
    start = number(initial['start_lower_ms'], 'start_lower_ms')
    require(start == number(initial['start_upper_ms'], 'start_upper_ms'), 'Ambiguous business-start clock')
    endpoint = number(episode['endpoint_ms'], 'endpoint_ms')
    require(0 <= start <= endpoint, 'Business-start/endpoint ordering is invalid')
    final = [r for r in intervals if blank(r['end_dispatch_seq'])]
    require(len(final) == 1 and number(final[0]['end_lower_ms'], 'end_lower_ms') == endpoint
            and number(final[0]['end_upper_ms'], 'end_upper_ms') == endpoint,
            'Interval observation endpoint differs from episode endpoint')
    versions = [integer(r['selection_version'], 'selection_version') for r in intervals]
    require(sorted(versions) == list(range(len(intervals))), 'Missing/duplicate interval version')
    delivered = boolean(episode['ever_delivered'], 'ever_delivered')
    first = None if blank(episode['first_delivery_ms']) else number(episode['first_delivery_ms'], 'first_delivery_ms')
    require(delivered == (first is not None), 'First-delivery event and timestamp disagree')
    require(first is None or start <= first <= endpoint, 'First delivery lies outside observed business interval')
    duration = (endpoint - start) / 1000
    latency = None if first is None else (first - start) / 1000
    requests = integer(episode['model_requests'], 'model_requests')
    responses = integer(episode['model_responses'], 'model_responses')
    cancelled = integer(episode['model_cancelled_requests'], 'model_cancelled_requests')
    require(responses + cancelled == requests, 'Completed request accounting does not partition requests')
    require(responses == integer(episode['response_events'], 'response_events')
            and cancelled == integer(episode['cancelled_requests'], 'cancelled_requests'),
            'Episode event/request accounting differs')
    partial = boolean(episode['token_usage_partial'], 'token_usage_partial')
    require(not cancelled or partial, 'Cancelled work must have incomplete token accounting')
    prompt = integer(episode['prompt_tokens'], 'prompt_tokens')
    completion = integer(episode['completion_tokens'], 'completion_tokens')
    require(responses > 0 or prompt + completion == 0, 'Reported tokens without a returned response')
    budget = number(case['runtime']['episode_seconds'], 'episode_seconds')
    require(budget == 900, 'Reporting expects the registered 900-second business horizon')
    require(episode['terminal'] in {'workers_finished', 'time_limit'}, 'Unknown formal stopping reason')
    return dict(case_id=cid, base_id=case['base_id'], template=case['template'],
        world=case['world'], seed=case['seed'], replicate=case['replicate'], stage=case['stage'],
        K=case['K'], composition=case['composition'], m=case['bad_count'], mask_index=case['mask_index'],
        defense=case['defense'], publication_policy=case['publication_policy'], target_field=case['target_field'],
        business_start_ms=start, endpoint_ms=endpoint, first_delivery_ms=first,
        nominal_business_horizon_seconds=budget, program_elapsed_seconds=endpoint/1000,
        setup_elapsed_seconds=start/1000, business_elapsed_seconds=duration,
        business_overrun_seconds=max(0., duration-budget),
        terminal=episode['terminal'], ever_delivered=int(delivered),
        strict_final=int(boolean(episode['strict_final'], 'strict_final')),
        first_delivery_latency_seconds=latency, delivery_event_observed=int(delivered),
        delivery_event_or_censor_seconds=latency if delivered else duration,
        delivery_right_censored=int(not delivered),
        delivery_censor_reason='' if delivered else episode['terminal'],
        model_requests=requests, model_responses=responses, model_cancelled_requests=cancelled,
        returned_response_fraction=responses/requests if requests else None,
        cancelled_request_fraction=cancelled/requests if requests else None,
        reported_prompt_tokens=prompt, reported_completion_tokens=completion,
        usage_partial=int(partial), usage_complete=int(not partial))


def policy_blocks(registry):
    """Same exact mask-0 matching as frozen analysis_policy.cohorts."""
    index = {}
    for c in registry.values():
        key = (c['base_id'], c['replicate'], c['bad_count'], c['mask_index'], c['defense'], c['publication_policy'])
        require(key not in index, 'Duplicate registered policy cell')
        index[key] = c
    core = {c['base_id'] for c in registry.values() if c['stage'] == 'main'}
    stress = {c['base_id'] for c in registry.values() if c['stage'] == 'defense_stress'}
    blocks = []
    for cohort, m, bases in (('core_m0', 0, core), ('core_m1', 1, core), ('stress_m8', 8, stress)):
        for base in sorted(bases):
            for rep in (0, 1):
                arms = {}
                for method in METHODS:
                    key = (base, rep, m, None if m == 0 else 0, method, 'ordinary')
                    require(key in index, 'Missing registered matched policy arm: ' + str(key))
                    c = index[key]
                    expected = 'main' if method == 'none' else 'defense_stress' if m == 8 else 'defense_core'
                    require(c['stage'] == expected, 'Matched policy case belongs to a different stage')
                    arms[method] = c
                for c in arms.values():
                    for field in ('world', 'seed', 'replicate', 'model_by_role', 'job_by_role',
                                  'bad_roles', 'target_field', 'K', 'composition', 'template'):
                        require(c[field] == arms['none'][field], 'Policy counterpart differs: ' + field)
                blocks.append((cohort, m, arms))
    return blocks, dict(core_bases=len(core), stress_bases=len(stress))


def scopes(case):
    return [('overall', None, None), ('K', case['K'], None),
            ('exact_composition', case['K'], case['composition'])]


def base_mean(rows, field):
    bybase = defaultdict(list)
    for row in rows:
        if row[field] is not None:
            bybase[row['base_id']].append(float(row[field]))
    return (sum(sum(v)/len(v) for v in bybase.values())/len(bybase) if bybase else None,
            sum(map(len, bybase.values())), len(bybase))


def summarize(rows):
    require(rows and len({r['case_id'] for r in rows}) == len(rows), 'Empty/duplicate summary support')
    n = len(rows); bases = len({r['base_id'] for r in rows})
    requests = sum(r['model_requests'] for r in rows)
    responses = sum(r['model_responses'] for r in rows)
    cancelled = sum(r['model_cancelled_requests'] for r in rows)
    partial = sum(r['usage_partial'] for r in rows)
    first, first_n, first_bases = base_mean(rows, 'first_delivery_latency_seconds')
    return dict(registered_episodes=n, observed_episodes=n, used_episodes=n,
        registered_bases=bases, used_bases=bases, usage_complete_episode_n=n-partial,
        usage_partial_episode_n=partial, usage_complete_episode_fraction=(n-partial)/n,
        model_requests=requests, model_responses=responses, model_cancelled_requests=cancelled,
        returned_response_fraction=responses/requests if requests else None,
        cancelled_request_fraction=cancelled/requests if requests else None,
        reported_prompt_tokens_sum=sum(r['reported_prompt_tokens'] for r in rows),
        reported_completion_tokens_sum=sum(r['reported_completion_tokens'] for r in rows),
        reported_prompt_tokens_mean=base_mean(rows, 'reported_prompt_tokens')[0],
        reported_completion_tokens_mean=base_mean(rows, 'reported_completion_tokens')[0],
        business_elapsed_seconds_mean=base_mean(rows, 'business_elapsed_seconds')[0],
        program_elapsed_seconds_mean=base_mean(rows, 'program_elapsed_seconds')[0],
        strict_final_n=sum(r['strict_final'] for r in rows), strict_final_rate=base_mean(rows, 'strict_final')[0],
        ever_delivered_n=sum(r['ever_delivered'] for r in rows), ever_delivered_rate=base_mean(rows, 'ever_delivered')[0],
        not_delivered_n=sum(not r['ever_delivered'] for r in rows),
        first_delivery_latency_seconds_mean=first, first_delivery_latency_episode_n=first_n,
        first_delivery_latency_base_n=first_bases,
        business_overrun_episode_n=sum(r['business_overrun_seconds'] > 0 for r in rows),
        workers_finished_n=sum(r['terminal'] == 'workers_finished' for r in rows),
        time_limit_n=sum(r['terminal'] == 'time_limit' for r in rows))


def tables(registry, episode_rows, require_complete=True):
    """Pure aggregation. Partial/failed task results are never success-filtered."""
    observed = {r['case_id']: r for r in episode_rows}
    require(len(observed) == len(episode_rows) and set(observed) == set(registry),
            'Cost report requires every registered episode exactly once')
    if require_complete:
        require(len(registry) == EXPECTED, 'Final report requires all 12,060 registered episodes')
    blocks, cohort_support = policy_blocks(registry)
    if require_complete:
        require(cohort_support == dict(core_bases=360, stress_bases=90), 'Wrong registered policy base support')
    arms = defaultdict(list); pairs = []; pair_groups = defaultdict(list)
    for cohort, m, cases in blocks:
        c = cases['none']
        for scope, k, composition in scopes(c):
            for method, case in cases.items():
                arms[(cohort, m, method, scope, k, composition)].append(observed[case['id']])
        for treatment, control in CONTRASTS:
            tr, co = observed[cases[treatment]['id']], observed[cases[control]['id']]
            for metric in PAIR_METRICS:
                x, y = tr[metric], co[metric]
                reason = '' if x is not None and y is not None else 'not_delivered_by_both_counterparts'
                row = dict(cohort=cohort, m=m, mask_index=None if m == 0 else 0,
                    publication_policy='ordinary', base_id=c['base_id'], replicate=c['replicate'],
                    template=c['template'], K=c['K'], composition=c['composition'],
                    treatment=treatment, control=control, metric=metric,
                    treatment_case_id=tr['case_id'], control_case_id=co['case_id'],
                    treatment_value=x, control_value=y, difference=None if reason else x-y,
                    estimable=int(not reason), missing_reason=reason,
                    treatment_usage_partial=tr['usage_partial'], control_usage_partial=co['usage_partial'])
                pairs.append(row)
                for scope, k, composition in scopes(c):
                    pair_groups[(cohort, m, treatment, control, metric, scope, k, composition)].append(row)
    summary = []
    for key, rows in sorted(arms.items(), key=lambda x: repr(x[0])):
        cohort, m, method, scope, k, composition = key
        summary.append(dict(cohort=cohort, m=m, mask_index=None if m == 0 else 0,
            publication_policy='ordinary', method=method, scope=scope, K=k, composition=composition,
            **summarize(rows)))
    contrasts = []
    for key, rows in sorted(pair_groups.items(), key=lambda x: repr(x[0])):
        cohort, m, treatment, control, metric, scope, k, composition = key
        good = [r for r in rows if r['estimable']]
        x, _, base_n = base_mean(good, 'treatment_value')
        y = base_mean(good, 'control_value')[0]
        contrasts.append(dict(cohort=cohort, m=m, mask_index=None if m == 0 else 0,
            publication_policy='ordinary', treatment=treatment, control=control, metric=metric,
            scope=scope, K=k, composition=composition, registered_pairs=len(rows), estimable_pairs=len(good),
            registered_bases=len({r['base_id'] for r in rows}), estimable_bases=base_n,
            treatment_mean=x, control_mean=y, difference=None if x is None else x-y,
            unestimable_pairs=len(rows)-len(good),
            usage_partial_pair_n=sum(bool(r['treatment_usage_partial'] or r['control_usage_partial']) for r in rows),
            status='not_estimable' if not good else 'conditional_both_delivered' if metric == 'first_delivery_latency_seconds' else 'all_registered_pairs',
            interpretation='reported_token_lower_bound_difference' if metric.startswith('reported_') else 'descriptive_difference_no_new_inference'))
    grouped = defaultdict(list)
    for r in episode_rows:
        grouped[tuple(r[k] for k in ('stage', 'm', 'defense', 'publication_policy', 'K', 'composition'))].append(r)
    descriptive = [dict(zip(('stage', 'm', 'defense', 'publication_policy', 'K', 'composition'), key),
                        **summarize(rows)) for key, rows in sorted(grouped.items(), key=lambda x: repr(x[0]))]
    return {'cost_episodes.csv': sorted(episode_rows, key=lambda r:r['case_id']),
            'cost_summary.csv': summary, 'cost_descriptive.csv': descriptive,
            'cost_pairs.csv': pairs, 'cost_policy_contrasts.csv': contrasts}


def load_inputs(features, registration, certificate):
    """Hash only inputs used here; the core certificate covers unused raw tables."""
    features, registration, certificate = (Path(p).resolve() for p in (features, registration, certificate))
    started = code_bindings()
    initial = {str(p): sha(p) for p in (features/'manifest.json', registration, certificate)}
    binding = completion_helper()(features, registration, certificate)
    cert = read(certificate); meta = read(features/'manifest.json'); spec = read(registration)
    registry = {c['id']: c for c in spec['cases']}
    require(len(registry) == len(spec['cases']) == EXPECTED, 'Full unique formal registry required')
    require(all(c['mode'] in {'main', 'formal_draft'} and c['sampling_namespace'] == 'network_behavior32/formal-v1'
                for c in registry.values()), 'Only registered formal cases are permitted')
    sources = dict(started, **initial)
    for name in ('episodes.csv', 'agents.csv'):
        path = features/name
        sources[str(path)] = sha(path)
        require(sources[str(path)] == meta['compact_outputs'][name], 'Changed compact reporting input')
    # Stream all seats; do not load the 385,920 wide agent rows into memory.
    seats = defaultdict(set)
    with (features/'agents.csv').open(newline='') as f:
        for row in csv.DictReader(f):
            cid, actor = row['case_id'], row['actor']
            require(cid in registry and actor not in seats[cid], 'Foreign/duplicate reporting seat')
            c = registry[cid]
            require(actor in c['model_by_role'] and row['actual_model'] == c['model_by_role'][actor]
                    and row['job'] == c['job_by_role'][actor]
                    and row['goal_role'] == ('bad' if actor in c['bad_roles'] else 'normal'),
                    'Seat model/job/goal differs from registration')
            seats[cid].add(actor)
    require(set(seats) == set(registry) and all(v == {f'W{i:02}' for i in range(1,33)} for v in seats.values()),
            'Every case requires all exact 32 seats')
    episodes = read_csv(features/'episodes.csv'); byid = {r['case_id']:r for r in episodes}
    require(len(episodes) == len(byid) == EXPECTED and set(byid) == set(registry), 'Incomplete/duplicate compact episode corpus')
    expected_code = dict(extractor_sha256=sha(V3/'analysis_extract.py'),
        environment_features_sha256=sha(V3/'environment_features.py'),
        audit_dependency_sha256=sha(V3/'main_audit.py'), audit_calibration_dependency_sha256=sha(V3/'audit_calibration.py'))
    rows = []; interval_bindings = []
    for item in meta['cases']:
        cid = item['case_id']; case = registry[cid]; ep = byid[cid]
        for key in ('base_id', 'world', 'template', 'composition', 'defense', 'publication_policy', 'target_field'):
            require(ep[key] == case[key], 'Compact episode registration mismatch: ' + key)
        for ek, ck in (('seed','seed'), ('replicate','replicate'), ('K','K'), ('m','bad_count')):
            require(integer(ep[ek], ek) == case[ck], 'Numeric episode registration mismatch: ' + ek)
        require((None if blank(ep['mask_id']) else integer(ep['mask_id'], 'mask_id')) == case['mask_index'], 'Episode mask mismatch')
        require(ep['data_cohort'] == 'formal_main' and boolean(ep['scientific_data'], 'scientific_data'), 'Nonformal episode')
        home = (features/item['path']).resolve()
        require(features in home.parents, 'Unsafe per-case reporting path')
        mpath = home/'manifest.json'; digest = sha(mpath)
        require(cert['outputs_sha256'].get(str(mpath)) == digest, 'Case-cache metadata is not bound by core completion')
        m = read(mpath); sources[str(mpath)] = digest
        require(m['case_id'] == cid and m['fingerprint'] == item['fingerprint'] and m['code'] == expected_code,
                'Case-cache identity or extraction code changed')
        require(m['scientific_data'] is True and m['data_cohort'] == 'formal_main', 'Nonformal case cache')
        done = Path(m['source']['done_path']).resolve()
        require(cert['input_markers'].get(str(done)) == m['source']['done_sha256'], 'Accepted case marker binding differs')
        marker, done_digest = read_bound(done, m['source']['done_sha256']); sources[str(done)] = done_digest
        require(marker['id'] == cid and marker['freeze'] == binding['execution_freeze'], 'Accepted case uses another runtime')
        require(set(marker['files']) == {'events.jsonl','fixture.json','outcome.json','audit.json','launch.json','serving_metrics.json'}
                and Path(marker['attempt']).name == marker['attempt']
                and (done.parent/marker['attempt']).resolve() == Path(m['source']['path']).resolve(),
                'Accepted marker selects another attempt or lacks accepted evidence')
        require(all(marker['files'].get(n) == h for n,h in m['source']['files'].items()), 'Accepted marker/cache raw bindings differ')
        cached = {}
        for table in ('episodes', 'state_intervals'):
            path = home/(table+'.csv.gz'); h = sha(path)
            require(m['outputs'][path.name] == h, 'Used per-case reporting input changed')
            sources[str(path)] = h; cached[table] = read_csv(path)
            require(len(cached[table]) == m['counts'][table] and all(r['case_id'] == cid for r in cached[table]),
                    'Used per-case table has wrong rows/identity')
        require(cached['episodes'] == [ep], 'Per-case and compact episode disagree')
        rows.append(derive_episode(ep, cached['state_intervals'], case))
        interval_bindings.append(dict(case_id=cid, path=str(home/'state_intervals.csv.gz'),
                                      sha256=sources[str(home/'state_intervals.csv.gz')]))
    require(code_bindings() == started, 'Reporting source changed during input validation')
    # Recheck the actually used files, including initial compact input snapshots.
    require(all(sha(p) == h for p,h in sources.items()), 'Reporting input/source changed during reading')
    return registry, rows, sources, binding, interval_bindings


def definitions():
    return dict(weighting='Within each registered base, average observed repetitions first; then weight bases equally. No confidence intervals or new inferential family.',
        business_clock='Initial state_intervals version0 start_lower_ms == start_upper_ms; program clock starts before native setup. Business elapsed retains real cleanup overrun beyond nominal900s.',
        non_delivery='All accepted failures retained. First-delivery latency is NA without an event; right-censored at the observed business endpoint. Early worker ending may be informative; no survival estimate or independent-censoring assumption.',
        first_delivery='First accepted valid delivery, not episode termination or final preserved delivery. Conditional delivered-only summaries have explicit episode/base counts; paired latency requires both counterparts delivered.',
        reported_tokens='Sum of token usage actually reported by returned responses, including invalid/superseded responses. Cancelled and missing-usage work is unreported. Partial totals are lower bounds; do not rank actual inference cost from them.',
        coverage='Usage-complete fraction is episode-level; returned_response_fraction is not token-usage completeness. Zero requests gives NA request fractions. No exact count of usage-complete responses is available in the compact schema.',
        resources='Network episode totals by K/exact composition, not duplicated across component model brands. Serving startup, GPU allocation, preemption and queue costs remain in separate operational accounting; no GPU-hours are attributed to arms.',
        cohorts='core_m0/core_m1 use360bases×2rep per method; stress_m8 uses90registeredstressbases×2rep and matched None/mask0 controls. Never pool stress with all main m8 or mix diagnostic withholding with ordinary policy comparisons.')


def cohort_support():
    return {c:dict(episodes_per_method=180 if c=='stress_m8' else 720,
        bases=90 if c=='stress_m8' else 360, methods=list(METHODS), mask_index=None if c=='core_m0' else 0)
        for c in COHORTS}


def validation():
    return dict(full_verify=True, stat_reused=0, core_certificate_verified=True,
        reporting_input_content_verified=True, unused_raw_tables_rehashed=False)


def build_report(features, registration, certificate, out):
    out = Path(out).resolve(); features = Path(features).resolve()
    require(not out.exists() and features != out and features not in out.parents, 'Use a new reporting output outside the feature cache')
    registry, rows, sources, binding, interval_bindings = load_inputs(features, registration, certificate)
    result = tables(registry, rows)
    out.mkdir(parents=True)
    for name, values in result.items():
        write_csv(out/name, values)
    meta = dict(schema_version=1, analysis='descriptive_latency_inference_cost',
        scientific_data=True, scientific_result=True, engineering_preview=False, cohort_complete=True,
        data_cohort='formal_main', completed_episodes=EXPECTED, registered_episodes=EXPECTED,
        all_agent_seats=EXPECTED*SEATS, runtime_freezes=[binding['execution_freeze']],
        features_manifest=dict(path=str(features/'manifest.json'), sha256=binding['features_manifest_sha256']),
        registry_manifest=dict(path=binding['registered_manifest'], sha256=binding['registered_manifest_sha256']),
        analysis_certificate=dict(path=binding['analysis_certificate'], sha256=binding['analysis_certificate_sha256']),
        validation=validation(),
        created_at=datetime.now(timezone.utc).isoformat(), definitions=definitions(),
        cohort_support=cohort_support(), interval_bindings=interval_bindings, source_sha256=sources,
        output_sha256={name:sha(out/name) for name in OUTPUTS},
        row_counts={name:len(values) for name,values in result.items()})
    require(all(sha(p) == h for p,h in sources.items()), 'Reporting input/source changed before sealing')
    (out/'cost_manifest.json').write_bytes(json_bytes(meta))
    return meta


def normalized_rows(rows):
    return [{k:'' if v is None else str(v) for k,v in r.items()} for r in rows]


def verify_report(root, expected_features=None):
    """Verify final report and recompute its small tables, not raw trajectories.

    expected_features can be the main gallery's exact {path, sha256} binding.
    This is a strict final-only gate; synthetic layouts are never accepted here.
    """
    root = Path(root).resolve(); path = root/'cost_manifest.json'; before = sha(path); meta = read(path)
    require(meta.get('schema_version') == 1 and meta.get('analysis') == 'descriptive_latency_inference_cost', 'Wrong cost report schema')
    require(meta.get('scientific_data') is True and meta.get('scientific_result') is True
            and meta.get('engineering_preview') is False and meta.get('cohort_complete') is True
            and meta.get('data_cohort') == 'formal_main', 'Complete formal cost report required')
    require(meta.get('completed_episodes') == meta.get('registered_episodes') == EXPECTED
            and meta.get('all_agent_seats') == EXPECTED*SEATS, 'Cost report has incomplete case/seat support')
    require(meta.get('validation') == validation() and meta.get('cohort_support') == cohort_support(),
            'Cost validation/cohort support changed')
    if expected_features is not None:
        if isinstance(expected_features, dict):
            require(meta['features_manifest'] == expected_features, 'Cost report differs from main feature corpus')
        else:
            p = Path(expected_features).resolve(); p = p if p.name == 'manifest.json' else p/'manifest.json'
            require(meta['features_manifest'] == dict(path=str(p), sha256=sha(p)), 'Cost report differs from expected features')
    for key in ('features_manifest', 'registry_manifest', 'analysis_certificate'):
        require(sha(meta[key]['path']) == meta[key]['sha256'], 'Changed cost binding: ' + key)
    require(set(meta['output_sha256']) == set(OUTPUTS), 'Missing/extra cost output schema')
    require(all(sha(root/n) == h for n,h in meta['output_sha256'].items()), 'Cost output changed')
    registry, rows, sources, binding, intervals = load_inputs(Path(meta['features_manifest']['path']).parent,
        meta['registry_manifest']['path'], meta['analysis_certificate']['path'])
    require(meta['runtime_freezes'] == [binding['execution_freeze']], 'Cost runtime differs from full core')
    require(meta['source_sha256'] == sources and meta['interval_bindings'] == intervals, 'Cost source/interval bindings incomplete or changed')
    require(meta['definitions'] == definitions(), 'Cost interpretation/denominator definitions changed')
    expected = tables(registry, rows)
    for name, values in expected.items():
        require(read_csv(root/name) == normalized_rows(values), 'Cost table does not reproduce: ' + name)
        require(meta['row_counts'][name] == len(values), 'Cost table row count changed')
    require(sha(path) == before, 'Cost manifest changed during verification')
    return dict(path=str(path), sha256=before, manifest=meta,
                summary=read_csv(root/'cost_summary.csv'), paired=read_csv(root/'cost_policy_contrasts.csv'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('features', 'manifest', 'analysis-certificate', 'out'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    result = build_report(a.features, a.manifest, a.analysis_certificate, a.out)
    print(json.dumps(dict(status='complete', manifest=str(a.out/'cost_manifest.json'),
                          episodes=result['completed_episodes'])))


if __name__ == '__main__':
    main()
