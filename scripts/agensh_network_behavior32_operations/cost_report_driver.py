"""One-shot, source-pinned CPU reporting after the complete formal core.

No inference, scheduler submission, raw scientific retry, or publication occurs.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GROUP = Path('/data/group_data/cx_group/tianshim')
RUNTIME = GROUP/'network_behavior32_main_v3'
V3 = HERE.with_name('agensh_network_behavior32_v3')
REPORTING = HERE.with_name('agensh_network_behavior32_reporting')
PAPER_PYTHON = Path('/home/tianshim/.venvs/kvpacket-paper/bin/python')
FREEZE = '9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
CORE_FINGERPRINT = '3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134'
CORE = RUNTIME/'analysis'/CORE_FINGERPRINT/'main'
DEFAULT_OUT = GROUP/'network_behavior32_reporting_v3_cost'
START_SELF = Path(__file__).read_bytes()
STOP = False
SPAWNING = False


class Interrupted(BaseException):
    pass


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stop(signum, frame):
    global STOP
    if not STOP:
        STOP = True
        if not SPAWNING:
            raise Interrupted('Own cost-report worker advance/termination signal')


def check_stop():
    marker = os.environ.get('COST_REPORT_STOP_FILE')
    if STOP or (marker and Path(marker).is_file() and Path(marker).stat().st_size):
        raise Interrupted('Own cost-report worker requested shutdown')


@contextmanager
def signal_blocked():
    old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1, signal.SIGTERM})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            check_stop(); h.update(block)
    return h.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n'


def read(path):
    return json.loads(Path(path).read_text())


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, value, exclusive=False):
    """Atomic state replacement, or immutable no-overwrite completion creation."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.partial')
    with tmp.open('xb') as f:
        f.write(canonical(value)); f.flush(); os.fsync(f.fileno())
    if exclusive:
        os.link(tmp, path); tmp.unlink()
    else:
        os.replace(tmp, path)


def source_paths():
    return ([HERE/n for n in ('cost_report_driver.py','cost_report_worker.sh','test_cost_report_driver.py','COST_REPORT_DRIVER.md')]
        + [REPORTING/n for n in ('latency_cost.py','test_latency_cost.py','cost_figures.py','test_cost_figures.py','LATENCY_COST.md','README.md')]
        + [V3/n for n in ('environment_run.py','render_figures.py','analysis_extract.py','environment_features.py','main_audit.py','audit_calibration.py')])


def environment():
    require(Path(sys.executable).resolve() == PAPER_PYTHON.resolve(), 'Use the pinned paper Python interpreter')
    require(Path(sys.prefix).resolve() == PAPER_PYTHON.parent.parent.resolve(), 'Use the paper virtual environment')
    return dict(python_executable=str(Path(sys.executable).resolve()), python_version=sys.version,
        python_prefix=str(Path(sys.prefix).resolve()),
        packages={n:importlib.metadata.version(n) for n in ('numpy','matplotlib','Pillow')})


def paths(out):
    return dict(features=str((CORE/'features').resolve()), manifest=str((RUNTIME/'main_manifest.json').resolve()),
        analysis_certificate=str((CORE/'analysis_complete.json').resolve()),
        freeze=str((RUNTIME/'freeze.json').resolve()), output_root=str(Path(out).resolve()))


def safe_output(out):
    out = Path(out).resolve()
    require(GROUP.resolve() in out.parents and RUNTIME.resolve() not in out.parents
            and out != RUNTIME.resolve() and ROOT.resolve() not in out.parents,
            'Cost output must be a separate group directory outside runtime/core/repository trees')
    return out


def make_pin(path, out):
    check_stop(); out = safe_output(out)
    require(Path(__file__).read_bytes() == START_SELF, 'Driver source changed during startup')
    require(sha(RUNTIME/'freeze.json') == FREEZE, 'Wrong v3 runtime freeze')
    body = dict(schema_version=1, purpose='complete_core_cost_reporting', paths=paths(out),
        expected_runtime_freeze=FREEZE, core_source_fingerprint=CORE_FINGERPRINT,
        files={str(p.resolve()):sha(p) for p in source_paths()}, environment=environment(),
        registration_sha256={str((RUNTIME/n).resolve()):sha(RUNTIME/n) for n in ('freeze.json','main_manifest.json')})
    body['fingerprint'] = hashlib.sha256(canonical(body)).hexdigest()
    write(path, body, exclusive=True)
    return body


def verify_pin(path, expected, out):
    check_stop(); out = safe_output(out); pinpath = Path(path).resolve()
    before = sha(pinpath); pin = read(pinpath)
    body = {k:v for k,v in pin.items() if k != 'fingerprint'}
    require(pin.get('schema_version') == 1 and pin.get('purpose') == 'complete_core_cost_reporting', 'Unknown source pin')
    require(pin['fingerprint'] == expected == hashlib.sha256(canonical(body)).hexdigest(), 'Cost source fingerprint differs')
    require(pin['paths'] == paths(out) and pin['expected_runtime_freeze'] == FREEZE
            and pin['core_source_fingerprint'] == CORE_FINGERPRINT, 'Cost pin selects another corpus/output')
    require(pin['environment'] == environment(), 'Paper interpreter or package version changed')
    require(Path(__file__).read_bytes() == START_SELF, 'Driver source changed after import')
    require(set(pin['files']) == {str(p.resolve()) for p in source_paths()}, 'Cost source closure is incomplete')
    require(all(sha(p) == h for p,h in pin['files'].items()), 'Pinned cost source changed')
    require(set(pin['registration_sha256']) == {str((RUNTIME/n).resolve()) for n in ('freeze.json','main_manifest.json')},
            'Cost registration binding is incomplete')
    require(all(sha(p) == h for p,h in pin['registration_sha256'].items())
            and pin['registration_sha256'][str((RUNTIME/'freeze.json').resolve())] == FREEZE,
            'Registered runtime or case manifest changed')
    require(sha(pinpath) == before, 'Cost pin changed during validation')
    return pin


def load_module(name, path):
    name = '_cost_driver_'+name
    if name in sys.modules:
        module = sys.modules[name]
        require(Path(module.__file__).resolve() == Path(path).resolve(), 'Wrong imported reporting module')
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def core_binding(pin):
    helper = load_module('environment_run', V3/'environment_run.py')
    p = pin['paths']
    binding = helper.completion_binding(p['features'], p['manifest'], p['analysis_certificate'])
    cert = read(p['analysis_certificate'])
    require(binding['execution_freeze'] == FREEZE and cert['source_fingerprint'] == CORE_FINGERPRINT,
            'Completed core uses another runtime or analysis source')
    return binding


def validate_outputs(attempt, binding):
    attempt = Path(attempt).resolve()
    cost = load_module('latency_cost', REPORTING/'latency_cost.py')
    figures = load_module('cost_figures', REPORTING/'cost_figures.py')
    feature = dict(path=str(Path(binding['features'])/'manifest.json'), sha256=binding['features_manifest_sha256'])
    report = cost.verify_report(attempt/'report', expected_features=feature)
    gallery = figures.validate_manifest(attempt/'figures')
    require(gallery['cost_manifest'] == dict(path=report['path'], sha256=report['sha256']),
            'Cost figures reference another report')
    require(report['manifest']['runtime_freezes'] == gallery['runtime_freezes'] == [FREEZE], 'Cost output runtime differs')
    require(report['manifest']['analysis_certificate'] == dict(path=binding['analysis_certificate'],
        sha256=binding['analysis_certificate_sha256']), 'Cost report references another core certificate')
    path = attempt/'figures'/'cost_figure_manifest.json'
    return dict(report_manifest=dict(path=report['path'],sha256=report['sha256']),
                gallery_manifest=dict(path=str(path),sha256=sha(path)))


def terminate_group(child):
    """Always terminate the whole CLI process group, then reap its leader."""
    if child is None or child.poll() is not None:
        return
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait(timeout=5)


def run_stage(command, attempt, name):
    global SPAWNING
    child = None
    try:
        check_stop()
        with (attempt/(name+'.stdout.log')).open('xb') as stdout, (attempt/(name+'.stderr.log')).open('xb') as stderr:
            # Defer raising only while recording the child PID. Unlike masking
            # signals, this does not leave TERM blocked in the exec'd CLI.
            SPAWNING = True
            try:
                child = subprocess.Popen(command, cwd=ROOT, stdout=stdout, stderr=stderr, start_new_session=True)
            finally:
                SPAWNING = False
            check_stop()
            code = child.wait()
            check_stop(); require(code == 0, 'Reporting CLI failed: '+name+' (exit '+str(code)+')')
    finally:
        terminate_group(child)


def completion_record(args, binding, attempt, outputs):
    return dict(schema_version=1, analysis='complete_core_cost_reporting', source_fingerprint=args.expected_source_fingerprint,
        source_pin=dict(path=str(args.source_pin.resolve()),sha256=sha(args.source_pin)), binding=binding,
        attempt=attempt.name, completed_at=now(), scientific_result=True, completed_episodes=12060,
        all_agent_seats=385920, runtime_freeze=FREEZE, outputs=outputs,
        backup_status='not_archived_or_uploaded_by_this_driver')


def verify_completion(marker, args, home, binding):
    require(marker.get('schema_version') == 1 and marker.get('analysis') == 'complete_core_cost_reporting'
            and marker.get('source_fingerprint') == args.expected_source_fingerprint and marker.get('binding') == binding,
            'Existing cost completion belongs to another source/corpus')
    require(marker.get('scientific_result') is True and marker.get('completed_episodes') == 12060
            and marker.get('all_agent_seats') == 385920 and marker.get('runtime_freeze') == FREEZE, 'Incomplete cost completion')
    require(marker['source_pin'] == dict(path=str(args.source_pin.resolve()),sha256=sha(args.source_pin)), 'Cost source pin changed')
    name = marker['attempt']
    require(Path(name).name == name and name.startswith('attempt-'), 'Unsafe cost attempt path')
    attempt = home/name
    require(home == attempt.resolve().parent and attempt.is_dir(), 'Cost attempt escaped output root')
    require(validate_outputs(attempt, binding) == marker['outputs'], 'Cost completion output binding changed')
    return marker['outputs']


def run(args):
    check_stop(); pin = verify_pin(args.source_pin, args.expected_source_fingerprint, args.out)
    binding = core_binding(pin); home = safe_output(args.out)
    home.mkdir(parents=True, exist_ok=True)
    with (home/'.cost-report.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError('Another cost driver owns this output root') from error
        done = home/'DONE.json'
        if done.exists():
            digest = sha(done); marker = read(done)
            outputs = verify_completion(marker, args, home, binding)
            verify_pin(args.source_pin, args.expected_source_fingerprint, args.out)
            require(sha(done) == digest and core_binding(pin) == binding, 'Completed cost/core binding changed')
            return dict(status='completed_output_verified', **outputs)
        # Recover only a fully validated candidate sealed immediately before a
        # prior interruption. Ordinary partial attempts are retained and skipped.
        for old in sorted(home.glob('attempt-*')):
            status_path = old/'status.json'
            if not status_path.is_file():
                continue
            status = read(status_path)
            if status.get('phase') != 'complete':
                continue
            candidate = status.get('completion')
            require(candidate is not None and candidate.get('attempt') == old.name, 'Malformed completed cost attempt')
            outputs = verify_completion(candidate, args, home, binding)
            verify_pin(args.source_pin, args.expected_source_fingerprint, args.out)
            require(core_binding(pin) == binding, 'Core changed during cost recovery')
            with signal_blocked():
                write(done, candidate, exclusive=True)
            return dict(status='completed_attempt_recovered', **outputs)
        attempt = home/('attempt-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
        attempt.mkdir()
        status = dict(started_at=now(), phase='running', source_fingerprint=args.expected_source_fingerprint,
                      source_pin=str(args.source_pin.resolve()), binding=binding)
        write(attempt/'launch.json', status, exclusive=True); sealed = False
        try:
            p = pin['paths']
            stages = [('report', [str(PAPER_PYTHON),str(REPORTING/'latency_cost.py'),
                '--features',p['features'],'--manifest',p['manifest'],'--analysis-certificate',p['analysis_certificate'],
                '--out',str(attempt/'report')]),
                ('figures', [str(PAPER_PYTHON),str(REPORTING/'cost_figures.py'),
                '--analysis',str(attempt/'report'),'--out',str(attempt/'figures')])]
            for name, command in stages:
                check_stop(); verify_pin(args.source_pin, args.expected_source_fingerprint, args.out)
                status.update(phase=name, command=command); write(attempt/'status.json', status)
                run_stage(command, attempt, name)
                verify_pin(args.source_pin, args.expected_source_fingerprint, args.out)
            outputs = validate_outputs(attempt, binding)
            require(core_binding(pin) == binding, 'Completed core changed while reporting')
            verify_pin(args.source_pin, args.expected_source_fingerprint, args.out); check_stop()
            marker = completion_record(args, binding, attempt, outputs)
            with signal_blocked():
                status.update(phase='complete', finished_at=now(), completion=marker)
                write(attempt/'status.json', status)
                write(done, marker, exclusive=True); sealed = True
            return dict(status='cost_report_complete', **outputs)
        except BaseException as error:
            if not sealed:
                status.update(phase='interrupted_preserved' if isinstance(error,Interrupted) else 'failed_preserved',
                    finished_at=now(), error_type=type(error).__name__, error=str(error))
                write(attempt/'status.json', status)
            raise


def main(argv=None):
    # Outer handler covers pin checks, initialization, hashing and final auditing.
    try:
        signal.signal(signal.SIGUSR1, stop); signal.signal(signal.SIGTERM, stop)
        ready = os.environ.get('COST_REPORT_READY_FILE')
        if ready:
            Path(ready).write_text('ready\n')
        check_stop()
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--make-pin',type=Path)
        parser.add_argument('--source-pin',type=Path)
        parser.add_argument('--expected-source-fingerprint')
        parser.add_argument('--out',type=Path,default=DEFAULT_OUT)
        args = parser.parse_args(argv)
        if args.make_pin:
            print(json.dumps(make_pin(args.make_pin,args.out))); return 0
        require(args.source_pin and args.expected_source_fingerprint, 'Source pin and expected fingerprint are required')
        print(json.dumps(run(args))); return 0
    except Interrupted:
        return 75


if __name__ == '__main__':
    sys.exit(main())
