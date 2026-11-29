"""Run the source-pinned post-obstruction analysis after complete formal collection.

This worker reads the accepted feature corpus. It neither runs models nor
changes an experiment. Interrupted attempts remain separate from completion.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
START_SELF = Path(__file__).read_bytes()
PINNED_FILES = (
    'post_obstruction_run.py', 'post_obstruction_worker.sh',
    'post_obstruction_paths.py', 'post_obstruction_figures.py',
    'environment_run.py', 'environment_figures.py', 'analysis_own_task.py', 'render_figures.py',
    'analysis_extract.py', 'environment_features.py', 'main_audit.py',
    'audit_calibration.py', 'POST_OBSTRUCTION_PATHS.md',
    '../../experiments/agensh/network_behavior32/SECONDARY_ROLE_TASK_ADDENDUM.md',
)

from environment_run import (canonical, completion_binding, environment,
                             read, require, sha, write)

REQUIRED_ANALYSIS_OUTPUTS = {
    'post_anchors.csv.gz', 'post_anchor_readers.csv.gz',
    'post_publications.csv.gz', 'post_publication_inputs.csv.gz',
    'post_records.csv.gz', 'post_record_inputs.csv.gz',
    'post_proposals.csv.gz', 'post_proposal_inputs.csv.gz',
    'post_proposal_commits.csv.gz', 'post_target_lifespans.csv.gz',
    'post_case_endpoints.csv',
}


class Interrupted(BaseException):
    pass


def stop(signum, frame):
    raise Interrupted('Post-obstruction worker received its allocation signal')


def make_pin(path):
    require(not Path(path).exists(), 'Use a new source pin')
    require(Path(__file__).read_bytes() == START_SELF, 'Runner changed during startup')
    body = dict(schema_version=1,
                files={str((HERE / n).resolve()): sha(HERE / n) for n in PINNED_FILES},
                environment=environment())
    body['fingerprint'] = hashlib.sha256(canonical(body)).hexdigest()
    write(path, body)
    return body


def verify_pin(path, expected):
    pin = read(path)
    body = {k: v for k, v in pin.items() if k != 'fingerprint'}
    require(pin['fingerprint'] == expected == hashlib.sha256(canonical(body)).hexdigest(),
            'Post-obstruction source fingerprint mismatch')
    require(set(pin['files']) == {str((HERE / n).resolve()) for n in PINNED_FILES},
            'Post-obstruction source pin lacks a dependency')
    require(pin['environment'] == environment(), 'Analysis interpreter or packages changed')
    require(Path(__file__).read_bytes() == START_SELF, 'Runner changed during startup')
    require(all(sha(p) == h for p, h in pin['files'].items()), 'Pinned analysis code changed')
    return pin


def verify_common(meta, binding):
    require(meta.get('scientific_result') is True and meta.get('engineering_preview') is False
            and meta.get('cohort_complete') is True and meta.get('data_cohort') == 'formal_main',
            'Complete formal post-obstruction evidence required')
    require(meta.get('completed_episodes') == meta.get('registered_episodes') == 12060
            and meta.get('all_agent_seats') == 385920 and meta.get('anchor_views') == 771840,
            'Post-obstruction case, seat or two-view coverage differs')
    require(meta.get('runtime_freezes') == [binding['execution_freeze']],
            'Post-obstruction execution freeze differs')
    require(meta.get('features_manifest') == dict(
        path=str(Path(binding['features']) / 'manifest.json'),
        sha256=binding['features_manifest_sha256']), 'Post-obstruction feature corpus differs')


def verify_files(meta, home):
    require(meta.get('source_sha256') and meta.get('output_sha256'), 'Missing evidence hashes')
    for name, digest in meta['source_sha256'].items():
        require(sha(name) == digest, 'Post-obstruction source changed: ' + name)
    for name, digest in meta['output_sha256'].items():
        require(Path(name).name == name and sha(Path(home) / name) == digest,
                'Post-obstruction output changed: ' + name)


def verify_analysis(home, binding):
    home = Path(home)
    path = home / 'post_obstruction_manifest.json'
    meta = read(path)
    verify_common(meta, binding)
    require(REQUIRED_ANALYSIS_OUTPUTS <= set(meta.get('output_sha256', {})),
            'Post-obstruction analysis lacks inspectable path evidence')
    verify_files(meta, home)
    return dict(path=str(path.resolve()), sha256=sha(path))


def verify_gallery(home, binding, analysis):
    home = Path(home)
    path = home / 'post_obstruction_figure_manifest.json'
    meta = read(path)
    verify_common(meta, binding)
    require(meta.get('analysis_manifest') == analysis,
            'Post-obstruction figures use a different path analysis')
    verify_files(meta, home)
    names = [f['name'] for f in meta['figures']]
    require(len(names) == len(set(names)), 'Duplicate post-obstruction figure')
    for fig in meta['figures']:
        require(fig['name'].startswith('post_plot_'), 'Unexpected figure namespace')
        require(fig.get('min_source_font_points', 0) >= 9, 'Figure labels below nine source points')
        require(set(fig['outputs']) >= {'pdf', 'png', 'csv'}, 'Figure lacks reproducible artifacts')
        for item in fig['outputs'].values():
            require(meta['output_sha256'].get(item['path']) == item['sha256'],
                    'Figure artifact is not bound to its manifest')
    return dict(path=str(path.resolve()), sha256=sha(path))


def run(args):
    verify_pin(args.source_pin, args.expected_source_fingerprint)
    binding = completion_binding(args.features, args.manifest, args.analysis_certificate)
    home = args.out.resolve()
    require(home != args.features.resolve() and args.features.resolve() not in home.parents,
            'Post-obstruction output must be outside the feature cache')
    home.mkdir(parents=True, exist_ok=True)
    with (home / '.post-obstruction.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(status='another_post_obstruction_worker_is_running')
        done = home / 'DONE.json'
        if done.exists():
            marker = read(done)
            require(marker['source_fingerprint'] == args.expected_source_fingerprint
                    and marker['binding'] == binding, 'Completed analysis belongs to another source or corpus')
            analysis = verify_analysis(Path(marker['analysis_manifest']['path']).parent, binding)
            require(analysis == marker['analysis_manifest'], 'Completed path analysis changed')
            gallery = verify_gallery(Path(marker['gallery_manifest']['path']).parent, binding, analysis)
            require(gallery == marker['gallery_manifest'], 'Completed path figures changed')
            return dict(status='completed_post_obstruction_verified', gallery=gallery['path'])
        attempt = home / ('attempt-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
                          + '-' + uuid.uuid4().hex[:8])
        attempt.mkdir()
        status = dict(started_at=time.time(), source_fingerprint=args.expected_source_fingerprint,
                      binding=binding, source_pin=str(args.source_pin.resolve()),
                      source_pin_sha256=sha(args.source_pin), phase='running')
        write(attempt / 'launch.json', status)
        child = None
        try:
            stages = (
                ('paths', [sys.executable, str(HERE / 'post_obstruction_paths.py'),
                           '--features', str(args.features), '--manifest', str(args.manifest),
                           '--out', str(attempt / 'analysis')]),
                ('figures', [sys.executable, str(HERE / 'post_obstruction_figures.py'),
                             '--analysis', str(attempt / 'analysis'), '--out', str(attempt / 'gallery')]),
            )
            for name, command in stages:
                verify_pin(args.source_pin, args.expected_source_fingerprint)
                with (attempt / (name + '.stdout.log')).open('wb') as stdout, \
                        (attempt / (name + '.stderr.log')).open('wb') as stderr:
                    child = subprocess.Popen(command, cwd=ROOT, stdout=stdout, stderr=stderr,
                                             start_new_session=True)
                    require(child.wait() == 0, name + ' failed; preserve the attempt and diagnose')
                if name == 'paths':
                    verify_analysis(attempt / 'analysis', binding)
            verify_pin(args.source_pin, args.expected_source_fingerprint)
            require(binding == completion_binding(args.features, args.manifest, args.analysis_certificate),
                    'Formal evidence binding changed during post-obstruction analysis')
            analysis = verify_analysis(attempt / 'analysis', binding)
            gallery = verify_gallery(attempt / 'gallery', binding, analysis)
            status.update(phase='complete', finished_at=time.time(), analysis_manifest=analysis,
                          gallery_manifest=gallery)
            write(attempt / 'status.json', status)
            require(not done.exists(), 'A completion marker already exists')
            write(done, dict(schema_version=1, source_fingerprint=args.expected_source_fingerprint,
                             binding=binding, analysis_manifest=analysis, gallery_manifest=gallery,
                             attempt=attempt.name, completed_at=time.time()))
            return dict(status='post_obstruction_complete', gallery=gallery['path'])
        except BaseException as error:
            if child is not None and child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
            status.update(phase='interrupted' if isinstance(error, Interrupted) else 'failed_preserved',
                          error_type=type(error).__name__, error=str(error), finished_at=time.time())
            write(attempt / 'status.json', status)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--make-pin', type=Path)
    for name in ('source-pin', 'features', 'manifest', 'analysis-certificate', 'out'):
        parser.add_argument('--' + name, type=Path)
    parser.add_argument('--expected-source-fingerprint')
    args = parser.parse_args()
    if args.make_pin:
        print(canonical(make_pin(args.make_pin)).decode())
        return 0
    require(all(getattr(args, n) for n in ('source_pin', 'features', 'manifest', 'analysis_certificate',
                                          'out', 'expected_source_fingerprint')), 'Complete input bindings required')
    signal.signal(signal.SIGUSR1, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        print(canonical(run(args)).decode())
        return 0
    except Interrupted:
        return 75


if __name__ == '__main__':
    sys.exit(main())
