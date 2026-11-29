"""Independent, read-only terminal evidence for the single shard-35 exception.

No scheduler mutation or experiment-module import is available in this script.
The failed monitor and all prior transaction/trajectory files remain unchanged.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time

ROOT = Path('/home/tianshim/capstone/multiagent-communication-plans-backup')
OUT = ROOT / 'results/agensh/handoff32-2026-11-28'
FREEZE = '709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c'
EXECUTED = '1af7980952c6d3bc51045c794e06ee4ad4ce082107ea9aa8cbfb3e59ac766d43'
IDENTITY = dict(logical_job='11317077_35', physical_job='11319006',
                successor='11322758_35', monitor_job='11322759', ops_job='11319148')
PAYLOADS = {'audit.json', 'events.jsonl', 'fixture.json', 'launch.json', 'outcome.json', 'serving_metrics.json'}
PATHS = dict(transaction='operations/manual_infra_repairs/CG35-bounded-exception.json',
             baseline='operations/resume_proofs/K2-35-before-1795953523.json',
             recovery_registry='formal_recovery_jobs.json', operations_registry='operations_jobs.json',
             monitor_status='operations/manual35-monitor/status.json', monitor_log='slurm/manual35-monitor-11322759.out',
             independent_audit='audit/formal/summary.json', independent_statistics='analysis/independent_statistics.json',
             accepted_auditor='audit/accepted_auditor.json', freeze='freeze.json', manifest='manifest.json')


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def command(argv):
    allowed = (argv[:4] == ['scontrol', '--json', 'show', 'job'] or
               argv[:2] == ['scontrol', 'listpids'] or argv[:2] == ['sacct', '-D'] or
               argv[:3] == ['squeue', '-r', '-h'])
    require(allowed, 'Command is not an explicitly allowed read-only query')
    result = subprocess.run(argv, capture_output=True, text=True, timeout=45)
    return dict(at=time.time(), command=argv, returncode=result.returncode,
                stdout=result.stdout, stderr=result.stderr)


def old_absence(query):
    receipt = command(['scontrol', '--json', 'show', 'job', query])
    if receipt['returncode']:
        require(bool(re.search(r'invalid job id|not found', receipt['stdout'] + receipt['stderr'], re.I)),
                'Transport failure cannot establish job absence')
        return receipt
    data = json.loads(receipt['stdout'])
    require(not data.get('errors') and isinstance(data.get('jobs'), list), 'Controller query has errors or no jobs field')
    for job in data['jobs']:
        physical = str(job['job_id']) == IDENTITY['physical_job']
        logical = job.get('array_job_id', {}).get('number') == 11317077 and job.get('array_task_id', {}).get('number') == 35
        require(not physical and not logical, 'Old physical/logical job is still present')
        # A logical element query can also return its unrelated array-parent row.
        require(query == IDENTITY['logical_job'] and job.get('array_job_id', {}).get('number') == 11317077,
                'Unexpected controller identity in exact old-job query')
    return receipt


def build():
    bindings = {}

    def bind(key, relative, expected=None):
        p = Path(relative)
        require(not p.is_absolute() and '..' not in p.parts and (OUT / p).resolve().is_relative_to(OUT.resolve()), 'Unsafe binding path')
        digest = sha(OUT / p)
        require(expected is None or digest == expected, 'Evidence hash differs: ' + str(relative))
        bindings[key] = dict(path=p.as_posix(), sha256=digest)
        return OUT / p

    data = {key: read(bind(key, path)) for key, path in PATHS.items() if key != 'monitor_log'}
    monitor_log = bind('monitor_log', PATHS['monitor_log']).read_text()
    state, baseline, audit, stats, accepted = (data[k] for k in ('transaction', 'baseline', 'independent_audit', 'independent_statistics', 'accepted_auditor'))
    require(all(str(state.get(k)) == v for k, v in IDENTITY.items()), 'Transaction identities differ')
    require(state['helper_sha256'] == EXECUTED and state['phase'] == 'successor_released_under_read_only_monitor', 'Executed helper/release differs')
    require(state.get('ops_resume_confirmed') is True and not state.get('ops_resume_alert') and not state.get('monitor_release_unresolved'), 'Ops restoration remains unresolved')
    bind('executed_helper', f'operations/source/{EXECUTED}/handoff35_cleanup_exception.py', EXECUTED)
    require(re.fullmatch('[a-f0-9]{32}', state['nonce']) is not None, 'Bad transaction nonce')
    commands = state['commands']
    expected_commands = {'cancel_old': ['scancel', '--ctld', '--state=PENDING', '--user=tianshim', IDENTITY['logical_job']],
                         'resume_ops_0': ['scontrol', 'release', IDENTITY['ops_job']]}
    for name, expected in expected_commands.items():
        require(commands[name]['argv'] == expected and commands[name]['receipt']['returncode'] == 0, 'Transaction command not acknowledged: ' + name)
    for name, job in (('submit_successor', '11322758'), ('submit_monitor', '11322759')):
        receipt = commands[name]['receipt']
        require(receipt['returncode'] == 0 and receipt['stdout'].strip().split(';')[0] == job and '--hold' in commands[name]['argv'], 'Held submission acknowledgement differs')
    revoked = state['first_revoked_proof']
    require(set(revoked['flags']) == {'CANCELLED', 'COMPLETING'}, 'Original revocation proof absent')
    old_rows = json.loads(revoked['controller']['stdout'])['jobs']
    old = [j for j in old_rows if str(j['job_id']) == IDENTITY['physical_job']]
    require(len(old) == 1 and set(old[0]['job_state']) == {'CANCELLED', 'COMPLETING'}
            and old[0]['array_job_id']['number'] == 11317077 and old[0]['array_task_id']['number'] == 35
            and old[0]['user_id'] == os.getuid() and old[0]['restart_cnt'] == 2, 'Original revoked physical identity differs')
    require(revoked['baseline_sha256'] == bindings['baseline']['sha256'], 'Revocation baseline differs')
    rows = [r for r in data['recovery_registry'] if r['nonce'] == state['nonce']]
    require(len(rows) == 1, 'Successor nonce is missing or duplicated')
    registry = rows[0]
    require(registry == state['successor_registry'] and registry['logical_job'] == IDENTITY['logical_job']
            and registry['job'] == '11322758' and registry['shard'] == 35 and registry['K'] == 2
            and registry['command'] == commands['submit_successor']['argv'] and registry['freeze'] == FREEZE,
            'Exact registered successor differs')
    intent = read(bind('successor_intent', registry['intent']))
    require(intent['nonce'] == state['nonce'] and intent['command'] == registry['command']
            and intent['held_lifecycle']['phase'] == 'release_confirmed', 'Held successor release evidence differs')
    monitors = [r for r in data['operations_registry'] if str(r.get('job')) == IDENTITY['monitor_job']]
    require(len(monitors) == 1 and monitors[0]['source_sha256'] == {'helper': EXECUTED}
            and monitors[0]['gpus'] == 0 and monitors[0]['cpus'] == 1
            and monitors[0]['command'] == commands['submit_monitor']['argv'], 'Original monitor registration differs')
    status = data['monitor_status']
    require(str(status['job']) == IDENTITY['monitor_job'] and status['completed'] == 56 and status['expected'] == 60
            and status['complete'] is False and status['readonly'] is True and status['inference_mutations'] == 0
            and status['helper_sha256'] == EXECUTED, 'Failed monitor status was altered')
    require('AssertionError: Must select exact physical/array/task, never jobs[0]' in monitor_log
            and EXECUTED in monitor_log and 'controller_json' in monitor_log, 'Original monitor failure log missing')
    require(bindings['freeze']['sha256'] == FREEZE == baseline['freeze'] == registry['freeze'], 'Frozen execution differs')
    for path, expected in data['freeze']['files'].items():
        require(sha(ROOT / path) == expected, 'Frozen execution input changed: ' + path)
    accepted_source = accepted['accepted_audit_source_sha256']
    require(accepted['regressions_passed'] is True and not accepted.get('release_blocked'), 'Accepted auditor is blocked')
    bind('accepted_auditor_source', f'audit/source/audit_independent-{accepted_source}.py', accepted_source)
    require(sha(ROOT / 'scripts/agensh_handoff32/audit_independent.py') == accepted_source, 'Current auditor differs from accepted source')
    require(audit['passed'] is True and audit['complete'] is True and audit['mode'] == 'formal'
            and audit['audited_cases'] == audit['expected_cases'] == 3600 and audit['missing'] == 0
            and audit['errors'] == [] and audit['workers_ended'] == 115200
            and audit['final_raw_hash_revalidation'] is True and audit['regression_tests_passed'] is True
            and audit['audit_source_sha256'] == accepted_source, 'Full independent audit not released')
    require(stats['passed'] is True and stats['complete'] is True and stats['formal_episodes'] == 3600
            and stats['accepted_auditor_pointer_sha256'] == bindings['accepted_auditor']['sha256']
            and stats['accepted_audit_source_sha256'] == accepted_source
            and stats['independent_audit_sha256'] == bindings['independent_audit']['sha256']
            and stats['execution_freeze_sha256'] == FREEZE and stats['failures_retained'] is True
            and stats['calibration_included'] == 0, 'Full independent statistics binding differs')
    require(sha(ROOT / 'scripts/agensh_handoff32/verify_statistics.py') == stats['verifier_source_sha256'], 'Statistics verifier source differs')
    bind('audited_metrics', 'audit/formal/metrics.csv', audit['metrics_sha256'])
    cases = [c for c in data['manifest']['cases'] if c['shard'] == 35]
    require(len(cases) == 60 and len({c['id'] for c in cases}) == 60, 'Shard case inventory differs')
    cached = baseline['complete_markers']
    require(len(cached) == 54 and set(cached).union(baseline['missing_cases']) == {c['id'] for c in cases}
            and len(baseline['missing_cases']) == 6 and not set(cached).intersection(baseline['missing_cases']), 'Original54/new6 split differs')
    case_records = []
    for i, case in enumerate(cases):
        identity = case['id']; stem = f'main/{identity}'
        marker_path = bind(f'case_{i}_marker', stem + '/DONE.json', cached.get(identity))
        marker = read(marker_path)
        require(marker['id'] == identity and marker['condition'] == case['condition'] and marker['replicate'] == case['replicate']
                and marker['freeze'] == FREEZE and marker['source'] == data['freeze']['source'] == baseline['source']
                and set(marker['files']) == PAYLOADS and re.fullmatch(r'attempt-[A-Za-z0-9_-]+', marker['attempt']), 'DONE contract differs')
        if identity not in cached:
            require(marker['attempt'].startswith('attempt-11322758-'), 'New case did not use the registered successor')
        for name, digest in marker['files'].items():
            bind(f'case_{i}_{name}', stem + '/' + marker['attempt'] + '/' + name, digest)
        proof_path = bind(f'case_{i}_independent', f'audit/formal/cases/{identity}.json', stats['independent_case_proof_sha256'][identity])
        proof = read(proof_path)
        require(proof['passed'] is True and proof['id'] == identity and proof['freeze'] == FREEZE
                and proof['audit_source_sha256'] == accepted_source and proof['workers_ended'] == 32
                and proof['marker_sha256'] == sha(marker_path) and proof['files'] == marker['files'], 'Final independent case proof differs')
        case_records.append(dict(id=identity, marker_sha256=sha(marker_path), attempt=marker['attempt'], cached=identity in cached))
    partials = baseline['closed_incomplete_files']
    require(len(partials) == 4 and sum(p['bytes'] for p in partials) == 1117935, 'Partial inventory differs')
    for i, record in enumerate(partials):
        path = bind(f'preserved_partial_{i}', record['path'], record['sha256'])
        require(path.stat().st_size == record['bytes'], 'Partial size changed')
    receipts = dict(old_physical_absence=old_absence(IDENTITY['physical_job']), old_logical_absence=old_absence(IDENTITY['logical_job']))
    receipts['old_node_absence'] = command(['scontrol', 'listpids', IDENTITY['physical_job'], 'babel-p5-16'])
    require('JobId=11319006 does not exist on node babel-p5-16' in receipts['old_node_absence']['stdout'] + receipts['old_node_absence']['stderr'], 'Old node payload absence unproven')
    receipts['queue'] = command(['squeue', '-r', '-h', '-u', str(os.getuid()), '-o', '%i|%T'])
    require(receipts['queue']['returncode'] == 0, 'Queue query failed')
    related = set(IDENTITY.values()) | {'11322758'}
    require(not any(line.split('|')[0] in related for line in receipts['queue']['stdout'].splitlines()), 'Related allocation remains queued')
    fields = ('JobID', 'UID', 'State', 'ExitCode', 'ElapsedRaw', 'AllocTRES', 'Start', 'End', 'Account', 'JobName')
    receipts['accounting'] = command(['sacct', '-D', '-n', '-P', '-j', '11322758_35,11322759,11319148', '-S', '2026-11-28', '-o', ','.join(fields)])
    require(receipts['accounting']['returncode'] == 0, 'Accounting query failed')
    allocations = []
    for line in receipts['accounting']['stdout'].splitlines():
        values = line.split('|')
        if len(values) == len(fields) + 1 and values[-1] == '': values.pop()
        require(len(values) == len(fields), 'Unexpected accounting schema')
        allocations.append(dict(zip(fields, values)))
    selected = {}
    for job, expected in (('11322758_35', ('COMPLETED', '0:0', 'handoff32-k2', 16, 2)),
                          ('11322759', ('FAILED', '1:0', 'handoff35-monitor', 1, 0)),
                          ('11319148', ('COMPLETED', '0:0', 'handoff-ops-watch', 1, 0))):
        rows = [r for r in allocations if r['JobID'] == job]
        require(bool(rows), 'Missing accounting allocation: ' + job)
        record = max(rows, key=lambda r: (r['Start'], r['End']))
        require(record['UID'] == str(os.getuid()) and record['Account'] == 'cx'
                and (record['State'], record['ExitCode'], record['JobName']) == expected[:3]
                and record['End'] not in {'Unknown', 'None', ''}, 'Terminal identity/state differs: ' + job)
        tres = dict(p.split('=', 1) for p in record['AllocTRES'].split(',') if '=' in p)
        require(int(tres.get('cpu', 0)) == expected[3] and int(tres.get('gres/gpu', 0)) == expected[4], 'Terminal resources differ')
        selected[job] = record
    failed = selected['11322759']
    require(int(failed['ElapsedRaw']) == 494, 'Failed monitor recorded elapsed differs')
    for record in bindings.values():
        require(sha(OUT / record['path']) == record['sha256'], 'Evidence changed during proof construction')
    return dict(schema=1, complete=True, passed=True, readonly=True, inference_mutations=0, **IDENTITY,
                created_at=time.time(), bindings=bindings,
                checks=dict(deep_valid_cases=60, cached_cases_unchanged=54, new_successor_cases=6,
                            partial_files_unchanged=4, partial_bytes_unchanged=1117935,
                            old_job_absent=True, ops_restored=True, failed_monitor_preserved=True),
                failed_monitor_accounting=dict(job='11322759', state='FAILED', exit_code='1:0', gpus=0, cpus=1,
                                               elapsed_seconds=494, recorded_CPUh=494 / 3600),
                controller_receipts=receipts, terminal_allocations=selected, case_checks=case_records,
                limitations=['This proof does not rewrite or reinterpret the failed read-only monitor.',
                             'Final raw/primary validity is bound to the accepted full3600 independent audit and statistics.',
                             'Current controller/node absence does not reconstruct historical cleanup resource-hold duration.'])


def main():
    destination = OUT / 'operations/manual_infra_repairs/CG35-terminal-proof.json'
    require(not destination.exists(), 'Refusing to overwrite an existing terminal proof')
    source_sha = sha(Path(__file__))
    proof = build()
    require(sha(Path(__file__)) == source_sha, 'Builder source changed while running')
    archive = OUT / 'operations/source' / source_sha / 'terminal_proof.py'
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        with archive.open('xb') as stream: stream.write(Path(__file__).read_bytes())
    require(sha(archive) == source_sha, 'Archived builder differs')
    proof['source'] = dict(path=str(archive.relative_to(OUT)), sha256=source_sha)
    with destination.open('x') as stream:
        json.dump(proof, stream, indent=2, allow_nan=False); stream.write('\n')
    print(json.dumps(dict(passed=True, proof=str(destination), proof_sha256=sha(destination), source_sha256=source_sha,
                          deep_valid_cases=60, cached_cases=54, new_cases=6, preserved_partials=4), indent=2))


if __name__ == '__main__':
    main()
