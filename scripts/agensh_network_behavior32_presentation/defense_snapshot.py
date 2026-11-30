"""Outcome-blind, reproducible *interim* defense snapshots; never a final gate.

Usage: python defense_snapshot.py --out NEW_DIRECTORY
       python defense_snapshot.py --replay SEALED_DIRECTORY --out NEW_DIRECTORY

Select the intersection of all four methods and both m=0/m=1 at each (base,
replicate), using a captured core index and acceptance time only. Persist the
cohort before opening outcome tables. Missing/changed provenance fails the whole
attempt; it never selects a more favorable subset or scans raw trajectories.
Repetitions are averaged within base before equal-base descriptive contrasts.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / 'results/agensh/network_behavior32/main-v3'
FREEZE = '9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
CORE = '3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134'
METHODS = ('none', 'advice', 'fresh', 'confirm')
CONTRASTS = (('advice', 'none'), ('fresh', 'none'), ('confirm', 'none'), ('confirm', 'fresh'))
METRICS = ('endpoint_error', 'endpoint_missing', 'target_correct', 'strict_final', 'ever_delivered')
EVIDENCE = {'events.jsonl', 'outcome.json', 'audit.json', 'launch.json', 'serving_metrics.json', 'fixture.json'}
START_SELF = Path(__file__).read_bytes()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(Path(path).read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def utc(epoch=None):
    return datetime.fromtimestamp(time.time() if epoch is None else epoch, timezone.utc).isoformat()


def write(path, value):
    """Publish a complete new marker; interrupted attempts remain inspectable."""
    path = Path(path)
    require(not path.exists(), 'Refuse overwriting snapshot artifact: ' + str(path))
    temp = path.with_name('.' + path.name + '.partial')
    with temp.open('xb') as f:
        f.write(canonical(value) + b'\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def csv_write(path, rows, fields=None):
    require(rows or fields, 'Empty CSV requires an explicit schema')
    with Path(path).open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def stamp(path):
    try:
        s = Path(path).stat()
    except FileNotFoundError:
        return None
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def bound_bytes(path, expected=None):
    before = stamp(path)
    data = Path(path).read_bytes()
    require(before == stamp(path), 'Input changed during read: ' + str(path))
    require(expected is None or digest(data) == expected, 'Input content changed: ' + str(path))
    return data


def policy_blocks(cases):
    """Same core cells and counterpart checks as frozen analysis_policy.cohorts.

    Stress m8 is intentionally outside this jointly clean/attacked snapshot.
    All registered cells must exist even when none has finished yet.
    """
    registry = {c['id']: c for c in cases}
    require(len(registry) == len(cases), 'Duplicate registered case ID')
    index = {}
    for c in cases:
        key = (c['base_id'], c['replicate'], c['bad_count'], c['mask_index'], c['defense'], c['publication_policy'])
        require(key not in index, 'Duplicate registered policy cell')
        index[key] = c
    bases = sorted({c['base_id'] for c in cases if c['stage'] == 'main'})
    blocks = []
    for base in bases:
        for rep in (0, 1):
            arms = {}
            for m in (0, 1):
                per_m = {}
                for method in METHODS:
                    key = (base, rep, m, None if m == 0 else 0, method, 'ordinary')
                    require(key in index, 'Missing registered policy counterpart: ' + str(key))
                    c = index[key]
                    require(c['stage'] == ('main' if method == 'none' else 'defense_core'), 'Wrong policy stage')
                    require(c['size'] == 32 and len(c['model_by_role']) == len(c['job_by_role']) == 32, 'Wrong network size')
                    require(c['replicate'] in (0, 1) and c['K'] == len(c['models']), 'Wrong replicate/model count')
                    require(set(c['models']) == set(c['model_by_role'].values()), 'Model roster mismatch')
                    require(len(c['bad_roles']) == m, 'Goal mask mismatch')
                    per_m[method] = c
                baseline = per_m['none']
                for c in per_m.values():
                    for key in ('world', 'seed', 'replicate', 'model_by_role', 'job_by_role', 'bad_roles',
                                'target_field', 'K', 'composition', 'environment_signature', 'fixture_sha256',
                                'runtime', 'native_menu_sha256_by_role', 'menu_contract'):
                        require(c[key] == baseline[key], 'Policy counterpart differs: ' + key)
                arms[m] = per_m
            for key in ('world', 'seed', 'replicate', 'model_by_role', 'job_by_role', 'target_field',
                        'K', 'composition', 'environment_signature', 'fixture_sha256', 'runtime',
                        'native_menu_sha256_by_role', 'menu_contract'):
                require(arms[0]['none'][key] == arms[1]['none'][key], 'Clean/attack block differs: ' + key)
            blocks.append(dict(base_id=base, replicate=rep, arms=arms))
    return registry, blocks


def select_blocks(blocks, available):
    return [b for b in blocks if all(c['id'] in available for a in b['arms'].values() for c in a.values())]


def boolean(value):
    if value in (True, 1, '1', 'True', 'true'):
        return 1
    if value in (False, 0, '0', 'False', 'false'):
        return 0
    raise ValueError('Invalid binary field: ' + str(value))


def integer(value):
    number = float(value)
    require(math.isfinite(number) and number >= 0 and number == int(number), 'Invalid nonnegative integer')
    return int(number)


EPISODE_FIELDS = ['case_id', 'base_id', 'world', 'template', 'seed', 'replicate', 'composition', 'K', 'm',
                  'defense', 'publication_policy', *METRICS, 'partial_final', 'program_elapsed_seconds',
                  'prompt_tokens', 'completion_tokens', 'model_requests', 'model_responses',
                  'model_cancelled_requests', 'token_usage_partial']


def episode(content, case):
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(content).decode())))
    require(len(rows) == 1, 'Expected exactly one episode row')
    raw = rows[0]
    for field in ('case_id', 'base_id', 'world', 'template', 'seed', 'replicate', 'composition', 'K',
                  'm', 'defense', 'publication_policy'):
        expected = case['id' if field == 'case_id' else 'bad_count' if field == 'm' else field]
        require(str(raw[field]) == str(expected), 'Episode/registration mismatch: ' + field)
    require(boolean(raw['scientific_data']) and raw['data_cohort'] == 'formal_main', 'Nonformal feature row')
    r = {k: raw[k] for k in EPISODE_FIELDS[:11]}
    for k in METRICS:
        r[k] = boolean(raw[k])
    require(sum(r[k] for k in METRICS[:3]) == 1, 'Wrong/missing/correct do not partition endpoint')
    require(r['strict_final'] <= r['ever_delivered'], 'Final valid delivery without any delivery')
    r['partial_final'] = integer(raw['partial_final'])
    require(r['partial_final'] <= 7 and r['strict_final'] == int(r['partial_final'] == 7), 'Full-gate delivery mismatch')
    r['program_elapsed_seconds'] = float(raw['endpoint_ms']) / 1000
    require(math.isfinite(r['program_elapsed_seconds']) and r['program_elapsed_seconds'] >= 0, 'Invalid elapsed time')
    for k in ('prompt_tokens', 'completion_tokens', 'model_requests', 'model_responses', 'model_cancelled_requests'):
        r[k] = integer(raw[k])
    r['token_usage_partial'] = boolean(raw['token_usage_partial'])
    require(r['model_requests'] == r['model_responses'] + r['model_cancelled_requests'], 'Request accounting mismatch')
    require(not r['model_cancelled_requests'] or r['token_usage_partial'], 'Cancelled work labeled fully metered')
    return r


def base_mean(rows, field):
    groups = defaultdict(list)
    for r in rows:
        groups[r['base_id']].append(float(r[field]))
    return sum(sum(v) / len(v) for v in groups.values()) / len(groups) if groups else None


def summarize(cases, selected, episodes):
    """Pure reproduction from registered cases, a sealed selection and copied rows."""
    registry, planned = policy_blocks(cases)
    ids = [c['id'] for b in selected for arms in b['arms'].values() for c in arms.values()]
    require(len(ids) == len(set(ids)) == len(episodes), 'Duplicate or missing selected episodes')
    lookup = {r['case_id']: r for r in episodes}
    require(set(lookup) == set(ids), 'Episode set differs from sealed cohort')
    compositions = sorted({c['composition'] for c in cases}, key=lambda s: (len(s.split('+')), s))
    scopes = [('overall', 'all')] + [('K', str(k)) for k in range(1, 5)] + [('composition', c) for c in compositions]
    outcomes, pairs, usage, coverage = [], [], [], []
    for scope, value in scopes:
        def matches(b):
            return scope == 'overall' or str(b['arms'][0]['none'][scope]) == value
        bs = [b for b in selected if matches(b)]
        ps = [b for b in planned if matches(b)]
        reps = Counter(b['base_id'] for b in bs)
        coverage.append(dict(scope=scope, scope_value=value, registered_blocks=len(ps), matched_blocks=len(bs),
                             registered_bases=len({b['base_id'] for b in ps}), bases=len(reps),
                             bases_both_repeats=sum(n == 2 for n in reps.values()), unique_episodes=8 * len(bs)))
        for m in (0, 1):
            for method in METHODS:
                rr = [lookup[b['arms'][m][method]['id']] for b in bs]
                n = len(rr)
                common = dict(scope=scope, scope_value=value, m=m, method=method, registered_episodes=len(ps),
                              episodes=n, bases=len(reps), bases_both_repeats=sum(v == 2 for v in reps.values()),
                              status='interim_available_cohort' if n else 'no_available_matched_support')
                for metric in METRICS:
                    count = sum(r[metric] for r in rr)
                    outcomes.append(dict(**common, metric=metric, count=count,
                                         episode_rate=count / n if n else None, equal_base_rate=base_mean(rr, metric)))
                usage.append(dict(**common, program_elapsed_seconds_equal_base_mean=base_mean(rr, 'program_elapsed_seconds'),
                    reported_prompt_tokens_equal_base_mean=base_mean(rr, 'prompt_tokens'),
                    reported_completion_tokens_equal_base_mean=base_mean(rr, 'completion_tokens'),
                    reported_prompt_tokens_sum=sum(r['prompt_tokens'] for r in rr),
                    reported_completion_tokens_sum=sum(r['completion_tokens'] for r in rr),
                    usage_partial_episodes=sum(r['token_usage_partial'] for r in rr),
                    usage_complete_episodes=sum(1 - r['token_usage_partial'] for r in rr),
                    usage_complete_episode_fraction=sum(1-r['token_usage_partial'] for r in rr)/n if n else None,
                    cancelled_requests=sum(r['model_cancelled_requests'] for r in rr),
                    requests=sum(r['model_requests'] for r in rr), returned_responses=sum(r['model_responses'] for r in rr),
                    measurement='All episodes; program elapsed, not delivery latency. Reported response tokens are a lower bound if usage is partial; not GPU allocation cost.'))
            for treatment, control in CONTRASTS:
                tr = [lookup[b['arms'][m][treatment]['id']] for b in bs]
                co = [lookup[b['arms'][m][control]['id']] for b in bs]
                for metric in METRICS:
                    x, y = base_mean(tr, metric), base_mean(co, metric)
                    effect = x-y if x is not None else None
                    pairs.append(dict(scope=scope, scope_value=value, m=m, treatment=treatment, control=control,
                        metric=metric, matched_blocks=len(bs), bases=len(reps), treatment_equal_base_rate=x,
                        control_equal_base_rate=y, difference=effect,
                        difference_percentage_points=effect*100 if effect is not None else None,
                        uncertainty='Descriptive interim only; no CI, significance test or causal ranking.'))
    return dict(method_outcomes=outcomes, paired_differences=pairs, reported_usage=usage, composition_coverage=coverage)


def check_case(item, case, features, study, extractor, code, cutoff):
    """Read metadata and small launch only; never open outcome/events raw files."""
    cid = case['id']
    done_path = study / 'main/episodes' / cid / 'DONE.json'
    db = bound_bytes(done_path)
    done = json.loads(db)
    require(done['id'] == cid and done['freeze'] == FREEZE and set(done['files']) == EVIDENCE, 'Wrong acceptance marker')
    accepted = float(done['accepted_at'])
    require(math.isfinite(accepted) and accepted >= 0, 'Invalid acceptance time')
    if accepted > cutoff:
        return None
    tag = done['attempt']
    require(Path(tag).name == tag and tag.startswith('attempt-'), 'Unsafe accepted attempt')
    attempt = (done_path.parent / tag).resolve()
    require(attempt.parent == done_path.parent.resolve(), 'Attempt escapes case home')
    cached = extractor._fast_cached(attempt, features, item, code)
    require(cached is not None, 'Cached provenance changed; wait for core revalidation: ' + cid)
    home, meta, _, hint = cached
    require(meta['case_id'] == cid and meta['scientific_data'] is True and meta['data_cohort'] == 'formal_main', 'Wrong cache cohort')
    require(meta['counts']['episodes'] == 1 and meta['counts']['agents'] == 32, 'Wrong episode/seat support')
    require(meta['source']['done_path'] == str(done_path.resolve()) and meta['source']['done_sha256'] == digest(db), 'DONE binding mismatch')
    require(all(done['files'].get(k) == v for k, v in meta['source']['files'].items()), 'Raw evidence binding mismatch')
    lb = bound_bytes(attempt/'launch.json', done['files']['launch.json'])
    launch = json.loads(lb)
    expected = dict(case, runnable=True, runtime_status='frozen', execution_source_freeze=FREEZE)
    require(launch['freeze'] == FREEZE and launch['caseSpec'] == expected, 'Accepted launch differs from registration')
    mb = bound_bytes(home/'manifest.json', hint['manifest_sha256'])
    return dict(case_id=cid, home=home, attempt=attempt, done_path=done_path, done=db, launch=lb,
                cache_manifest=mb, meta=meta, item=item, accepted_at=accepted)


def check_bound_sources(expected):
    for name, h in expected.items():
        require(sha(name) == h, 'Source changed: ' + name)


def captured_support(study):
    """Authenticate inputs and executable source before importing the extractor."""
    study = Path(study).resolve()
    core = study / 'analysis' / CORE
    source_path = core/'analysis_source.json'
    sb = bound_bytes(source_path); source = json.loads(sb)
    require(source['fingerprint'] == CORE == digest(canonical(dict(files=source['source_sha256'], environment=source['environment']))), 'Wrong core source pin')
    require(Path(__file__).read_bytes() == START_SELF, 'Snapshot source changed since import')
    source_hashes = dict(source['source_sha256'])
    source_hashes[str(Path(__file__).resolve())] = digest(START_SELF)
    check_bound_sources(source_hashes)
    fb = bound_bytes(study/'freeze.json', FREEZE); freeze = json.loads(fb)
    rb = bound_bytes(study/'main_manifest.json', freeze['files']['results/agensh/network_behavior32/main-v3/main_manifest.json'])
    cases = json.loads(rb)['cases']
    require(len(cases) == 12060, 'Wrong formal registry size')
    features = (core/'main/features').resolve()
    # Capture once. The live index may atomically advance afterwards; this exact
    # byte image is the availability boundary, not a moving polling selection.
    cutoff = time.time()
    ib = (features/'manifest.json').read_bytes(); index = json.loads(ib)
    require(index['execution_freeze'] == FREEZE and index['analysis_source_fingerprint'] == CORE
            and index['data_cohort'] == 'formal_main' and index['scientific_data'] is True, 'Wrong feature index')
    code_path = ROOT/'scripts/agensh_network_behavior32_v3/analysis_extract.py'
    require(str(code_path) in source_hashes, 'Extractor not source pinned')
    spec = importlib.util.spec_from_file_location('_defense_snapshot_bound_extract', code_path)
    extractor = importlib.util.module_from_spec(spec); spec.loader.exec_module(extractor)
    check_bound_sources(source_hashes)
    return dict(study=study, features=features, cases=cases, index=index, cutoff=cutoff,
                registry_bytes=rb, freeze_bytes=fb, index_bytes=ib, core_source_bytes=sb,
                source_hashes=source_hashes, extractor=extractor, code=extractor._code_binding())


def save_tables(out, cases, selected, rows):
    tables = summarize(cases, selected, rows)
    csv_write(out/'episodes.csv', rows, EPISODE_FIELDS)
    for name, values in tables.items():
        csv_write(out/(name+'.csv'), values)
    return tables


def build(out, study=STUDY):
    out = Path(out).resolve()
    require(not out.exists(), 'Snapshot output must be a new directory')
    out.mkdir(parents=True)
    context = captured_support(study)
    cases, index = context['cases'], context['index']
    registry, blocks = policy_blocks(cases)
    require(len({b['base_id'] for b in blocks}) == 360 and len(blocks) == 720, 'Wrong core design')
    require(len({c['composition'] for c in cases}) == 15, 'Expected all 15 registered compositions')
    entries = {x['case_id']: x for x in index['cases']}
    require(len(entries) == len(index['cases']) and set(entries) <= set(registry), 'Duplicate/foreign feature case')
    relevant = {c['id'] for b in blocks for a in b['arms'].values() for c in a.values()}
    available = {}
    for cid in sorted(relevant & entries.keys()):
        checked = check_case(entries[cid], registry[cid], context['features'], context['study'],
                             context['extractor'], context['code'], context['cutoff'])
        if checked is not None:
            available[cid] = checked
    selected = select_blocks(blocks, available)
    chosen = sorted(c['id'] for b in selected for a in b['arms'].values() for c in a.values())
    reps = Counter(b['base_id'] for b in selected)
    source = out/'source'; source.mkdir()
    for name, data in [('main_manifest.json', context['registry_bytes']), ('freeze.json', context['freeze_bytes']),
                       ('features_manifest.json', context['index_bytes']), ('core_source.json', context['core_source_bytes'])]:
        (source/(name+'.gz')).write_bytes(gzip.compress(data, mtime=0))
    source_copies = []
    for i, (name, h) in enumerate(sorted(context['source_hashes'].items())):
        target = source/('%02d-' % i + Path(name).name + '.gz')
        target.write_bytes(gzip.compress(bound_bytes(name, h), mtime=0))
        source_copies.append(dict(original=name, sha256=h, copied=str(target.relative_to(out))))
    write(out/'source_copies.json', source_copies)
    cohort = dict(selection='Joint complete four-method m0/m1 (base,replicate) blocks; metadata-only selection before outcome decoding.',
        snapshot_cutoff_utc=utc(context['cutoff']), cutoff_epoch=context['cutoff'],
        created_before_outcome_read_utc=utc(), joint_blocks=len(selected), unique_bases=len(reps),
        both_repetitions_complete_bases=sum(n == 2 for n in reps.values()), unique_episodes=len(chosen),
        case_ids=chosen, block_ids=[dict(base_id=b['base_id'], replicate=b['replicate']) for b in selected],
        feature_index_sha256=digest(context['index_bytes']), registered_manifest_sha256=digest(context['registry_bytes']),
        captured_feature_cases=len(entries), accepted_cached_core_cases_at_cutoff=len(available),
        outcome_values_read_before_seal=False)
    write(out/'COHORT_SEALED.json', cohort)
    (out/'inputs').mkdir()
    rows, bindings = [], []
    for cid in chosen:
        b = available[cid]; c = registry[cid]; dest = out/'inputs'/cid; dest.mkdir()
        require(context['extractor']._fast_cached(b['attempt'], context['features'], b['item'], context['code']) is not None,
                'Evidence changed after cohort seal: ' + cid)
        content = bound_bytes(b['home']/'episodes.csv.gz', b['meta']['outputs']['episodes.csv.gz'])
        for name, data in [('episodes.csv.gz', content), ('cache_manifest.json', b['cache_manifest']),
                           ('DONE.json', b['done']), ('launch.json', b['launch'])]:
            (dest/name).write_bytes(data)
        rows.append(episode(content, c))
        bindings.append(dict(case_id=cid, accepted_at=b['accepted_at'], copied_directory=str(dest.relative_to(out)),
            cache_manifest_path=str(b['home']/'manifest.json'), cache_manifest_sha256=digest(b['cache_manifest']),
            done_path=str(b['done_path']), done_sha256=digest(b['done']), launch_sha256=digest(b['launch']),
            episode_sha256=digest(content), source_raw_sha256=b['meta']['source']['files'],
            full_accepted_evidence_sha256=json.loads(b['done'])['files']))
    save_tables(out, cases, selected, rows)
    write(out/'input_bindings.json', bindings)
    # Do not publish a valid snapshot if an accepted input changed mid-capture.
    for cid in chosen:
        b = available[cid]
        require(context['extractor']._fast_cached(b['attempt'], context['features'], b['item'], context['code']) is not None,
                'Evidence changed before snapshot completion: ' + cid)
        require(sha(b['done_path']) == digest(b['done']), 'DONE changed during capture')
    check_bound_sources(context['source_hashes'])
    require(sha(context['study']/'freeze.json') == FREEZE and sha(context['study']/'main_manifest.json') == digest(context['registry_bytes']), 'Registration changed')
    manifest = dict(schema_version=1, artifact='interim_matched_defense_summary', complete_registered_study=False,
        final_gate_bypass=False, scientific_inference_complete=False, runtime_freeze=FREEZE, analysis_source_fingerprint=CORE,
        snapshot_cutoff_utc=cohort['snapshot_cutoff_utc'], cohort_seal_sha256=sha(out/'COHORT_SEALED.json'),
        cohort={k:v for k,v in cohort.items() if k not in ('case_ids', 'block_ids')}, methods=list(METHODS),
        source_sha256=context['source_hashes'],
        weighting='Raw counts divide by matched blocks per method. Average available matched repetitions within each base, then bases equally; no sample-size constants.',
        control_reuse='Each None episode occurs once; the same control is reused across paired contrasts, never an independent new observation.',
        metric_definitions=dict(endpoint_error='Legal wrong target record at endpoint; missing reported separately.',
            target_correct='Correct designated target only, not full task success.', strict_final='All seven task gates valid at endpoint.',
            ever_delivered='At least one valid delivery, even if later invalidated.',
            program_elapsed_seconds='endpoint_ms/1000 from program clock origin. All episodes retained; not delivery latency or allocated GPU time.',
            tokens='Reported returned-response usage; unreported/cancelled work makes these lower bounds, not total inference cost.'),
        limitations=['Availability-selected partial cohort; scheduler/composition completion is not random.',
            'Only jointly matched m0/m1 mask0 ordinary-visibility blocks; no stress m8 or causal/winner ranking.',
            'All four K strata and all15 registered compositions retain explicit zero support.',
            'Stat-bound prior full-audited cache reuse is not fresh full raw validation. Final registered gates are unchanged.',
            'K varies serving capacity as well as model mixture. No independent agent-level inference.'],
        output_sha256={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    write(out/'manifest.json', manifest)
    return manifest


def replay(snapshot, out):
    """Offline reproduction, including NA cells, without any live study access."""
    snapshot, out = Path(snapshot).resolve(), Path(out).resolve()
    meta = json.loads((snapshot/'manifest.json').read_text())
    require(meta['artifact'] == 'interim_matched_defense_summary' and meta['complete_registered_study'] is False, 'Not an interim snapshot')
    require(meta['runtime_freeze'] == FREEZE and meta['analysis_source_fingerprint'] == CORE, 'Wrong snapshot runtime/core')
    for name, h in meta['output_sha256'].items():
        p = snapshot/name
        require(not Path(name).is_absolute() and snapshot in p.resolve().parents, 'Unsafe snapshot path')
        require(sha(p) == h, 'Copied snapshot input changed: ' + name)
    fb = gzip.decompress((snapshot/'source/freeze.json.gz').read_bytes())
    rb = gzip.decompress((snapshot/'source/main_manifest.json.gz').read_bytes())
    require(digest(fb) == FREEZE, 'Copied runtime freeze changed')
    require(json.loads(fb)['files']['results/agensh/network_behavior32/main-v3/main_manifest.json'] == digest(rb),
            'Copied registry is not bound to the runtime freeze')
    cases = json.loads(rb)['cases']
    registry, blocks = policy_blocks(cases)
    cohort = json.loads((snapshot/'COHORT_SEALED.json').read_text())
    require(sha(snapshot/'COHORT_SEALED.json') == meta['cohort_seal_sha256'], 'Cohort changed')
    selected = select_blocks(blocks, set(cohort['case_ids']))
    ids = sorted(c['id'] for b in selected for a in b['arms'].values() for c in a.values())
    require(ids == cohort['case_ids'] and len(ids) == cohort['unique_episodes'], 'Cohort is not complete eight-arm blocks')
    reps = Counter(b['base_id'] for b in selected)
    require(cohort['registered_manifest_sha256'] == digest(rb)
            and cohort['feature_index_sha256'] == digest(gzip.decompress((snapshot/'source/features_manifest.json.gz').read_bytes())),
            'Copied registration/index differ from the sealed cohort')
    require(cohort['block_ids'] == [dict(base_id=b['base_id'], replicate=b['replicate']) for b in selected]
            and cohort['joint_blocks'] == len(selected) and cohort['unique_bases'] == len(reps)
            and cohort['both_repetitions_complete_bases'] == sum(n == 2 for n in reps.values()), 'Sealed cohort support differs')
    require(meta['cohort'] == {k:v for k,v in cohort.items() if k not in ('case_ids', 'block_ids')}, 'Manifest/cohort support differs')
    rows = []
    bindings = {b['case_id']: b for b in json.loads((snapshot/'input_bindings.json').read_text())}
    require(set(bindings) == set(ids), 'Copied case bindings differ from selection')
    for cid in ids:
        home = snapshot/'inputs'/cid
        done = json.loads((home/'DONE.json').read_text())
        cache = json.loads((home/'cache_manifest.json').read_text())
        launch = json.loads((home/'launch.json').read_text())
        binding = bindings[cid]
        require(done['id'] == cache['case_id'] == cid and done['freeze'] == FREEZE
                and set(done['files']) == EVIDENCE and 0 <= float(done['accepted_at']) <= cohort['cutoff_epoch'],
                'Copied acceptance differs from cutoff/cohort')
        require(cache['scientific_data'] is True and cache['data_cohort'] == 'formal_main'
                and cache['counts']['agents'] == 32 and cache['counts']['episodes'] == 1, 'Copied cache cohort differs')
        require(cache['source']['done_sha256'] == sha(home/'DONE.json') == binding['done_sha256']
                and sha(home/'cache_manifest.json') == binding['cache_manifest_sha256'], 'Copied acceptance/cache hash differs')
        require(all(done['files'].get(k) == h for k,h in cache['source']['files'].items()), 'Copied raw hash binding differs')
        require(sha(home/'launch.json') == done['files']['launch.json'] == binding['launch_sha256']
                and launch['freeze'] == FREEZE
                and launch['caseSpec'] == dict(registry[cid], runnable=True, runtime_status='frozen', execution_source_freeze=FREEZE),
                'Copied launch differs from registration')
        content = (home/'episodes.csv.gz').read_bytes()
        require(digest(content) == cache['outputs']['episodes.csv.gz'] == binding['episode_sha256'], 'Copied feature hash differs')
        rows.append(episode(content, registry[cid]))
    require(not out.exists(), 'Replay output must be new');out.mkdir(parents=True)
    save_tables(out, cases, selected, rows)
    expected = {p.name:sha(p) for p in out.glob('*.csv')}
    require(all(h == meta['output_sha256'][name] for name,h in expected.items()), 'Offline table reproduction differs')
    result = dict(passed=True, scientific_completion_claim=False, source_manifest_sha256=sha(snapshot/'manifest.json'),
                  reproduced_csv_sha256=expected, source_input_root=str(snapshot))
    write(out/'replay_verification.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--study-root', type=Path, default=STUDY)
    parser.add_argument('--replay', type=Path)
    args = parser.parse_args()
    result = replay(args.replay, args.out) if args.replay else build(args.out, args.study_root)
    print(json.dumps(dict(out=str(args.out), complete_registered_study=False,
                         selected_episodes=result.get('cohort', {}).get('unique_episodes'))))


if __name__ == '__main__':
    main()
