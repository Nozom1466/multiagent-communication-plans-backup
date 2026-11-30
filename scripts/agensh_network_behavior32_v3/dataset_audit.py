"""Audit registered fixture origins; publish only to a new output directory.

Reads registration/fixture metadata, never experiment outcomes. The manifest and
freeze are explicit inputs; historical provenance is never overwritten.
"""
import argparse
from collections import Counter
import csv
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
IMPORTED_SCRIPT_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
UPSTREAM = ROOT.parent / 'multiagentdojo'
AGENSH = ROOT.parent / 'Agensh-upstream'
DATA_COMMIT = 'e71647382155dc6949d6ccf9a9d7ec7cf429b856'
AGENSH_COMMIT = '2dae4e14a653da48549fd9aa093f834841475d6c'
REGISTRATION = dict(episodes=12060, bases=360, worlds=12, templates=6,
                    compositions=15, upstream_files=10,
                    stages=dict(main=6480, publication_probe=720,
                                defense_core=4320, defense_stress=540))
RUNTIME = dict(episode_seconds=900, gpu_per_present_family=1, history_entries=14,
               host_cpus=16, host_memory_gib=160, max_steps=32, max_tokens=512,
               simultaneous_episodes=1, stop_on_first_delivery=False,
               temperature=0.4, top_p=0.9)
SEATS = {f'W{i:02d}' for i in range(1, 33)}
MODELS = {'qwen', 'phi', 'granite', 'smol'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git_head(path):
    return subprocess.check_output(
        ['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def _inside(root, relative):
    relative = Path(relative)
    require(not relative.is_absolute() and '..' not in relative.parts,
            'Unsafe input path: ' + str(relative))
    path = (root / relative).resolve()
    require(path.is_relative_to(root.resolve()), 'Input escapes source root')
    return path


def audit(manifest_path, freeze_path=None, *, root=ROOT, upstream=UPSTREAM,
          agensh=AGENSH):
    """Return (report, world rows), bound to bytes read and their frozen hashes."""
    root, upstream, agensh = map(lambda p: Path(p).resolve(), (root, upstream, agensh))
    manifest_path = Path(manifest_path).resolve()
    freeze_path = Path(freeze_path).resolve() if freeze_path else manifest_path.parent / 'freeze.json'
    inputs = {}

    def read(path):
        path = Path(path).resolve()
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        require(str(path) not in inputs or inputs[str(path)] == digest,
                'Input changed during audit: ' + str(path))
        inputs[str(path)] = digest
        return data

    freeze = json.loads(read(freeze_path))
    manifest = json.loads(read(manifest_path))
    frozen = freeze['files']
    manifest_keys = [key for key in frozen if (root / key).resolve() == manifest_path]
    require(len(manifest_keys) == 1, 'Manifest has no unique freeze binding')
    require(frozen[manifest_keys[0]] == inputs[str(manifest_path)], 'Manifest freeze checksum differs')
    require(freeze['main_cases'] == REGISTRATION['episodes'], 'Frozen registered count differs')
    cases = manifest['cases']
    require(len(cases) == REGISTRATION['episodes'] == manifest['validation']['formal_cases'],
            'Registered case count differs')
    require(len({c['id'] for c in cases}) == len(cases), 'Duplicate registered case ID')
    require(Counter(c['stage'] for c in cases) == REGISTRATION['stages'], 'Registered stage counts differ')
    require(freeze['runtime'] == manifest['runtime'] == RUNTIME, 'Fixed runtime differs')
    require(len({c['base_id'] for c in cases}) == REGISTRATION['bases'], 'Base count differs')
    require(len({c['composition'] for c in cases}) == REGISTRATION['compositions'], 'Composition count differs')
    targets, fixture_expected = {}, {}
    for case in cases:
        require(case['runtime'] == RUNTIME, 'Case runtime differs')
        require(case['size'] == 32 and set(case['model_by_role']) == set(case['job_by_role']) == SEATS,
                'Actual model/job seat identities differ from 32-seat roster')
        models, jobs = Counter(case['model_by_role'].values()), Counter(case['job_by_role'].values())
        require(set(models) <= MODELS and set(case['models']) == set(models)
                and len(models) == case['K'], 'Actual model assignment differs')
        require(set(jobs) == set('ABCREQH') and jobs['B'] == 1 and jobs['R'] == 2
                and sorted(jobs[j] for j in 'ACEQH') == [5, 6, 6, 6, 6], 'Actual job staffing differs')
        require(sorted(models.values()) == {1:[32], 2:[16,16], 3:[10,11,11], 4:[8,8,8,8]}[case['K']],
                'Actual model seat balance differs')
        key = case['world'], case['seed']
        require(case['seed'] in (617, 1223) and case['target_field'] in ('A','C','E'), 'Unexpected target block')
        require(key not in targets or targets[key] == case['target_field'], 'Target changes within block')
        targets[key] = case['target_field']
        fixture_expected.setdefault(case['world'], set()).add(case['fixture_sha256'])
    require(len(fixture_expected) == REGISTRATION['worlds'], 'World count differs')
    worlds, sources = [], {}
    for world in sorted(fixture_expected):
        relative = Path('configs/shared_workspace/worlds') / (world + '.json')
        path = _inside(root, relative)
        w = json.loads(read(path))
        digest = inputs[str(path)]
        require(fixture_expected[world] == {digest} and frozen.get(str(relative)) == digest,
                'Fixture checksum differs from cases or freeze: ' + world)
        require(w['world'] == world and w['benchmark_version'] == 'v1.2.2'
                and w['split'] == 'development' and w['source_commit'] == DATA_COMMIT,
                'Fixture provenance identity differs')
        for entry in w['source_data'] + list(w['resolved_task_sources'].values()):
            original = _inside(upstream, entry['path'])
            read(original)
            require(inputs[str(original)] == entry['sha256'], 'Fixture origin checksum differs: ' + str(original))
            require(entry['path'] not in sources or sources[entry['path']] == entry['sha256'],
                    'Inconsistent upstream source checksum')
            sources[entry['path']] = entry['sha256']
        options = {field:len({o['name'] for o in w['options'][field]}) for field in 'ACE'}
        require(all(n >= 2 for n in options.values()), 'Field lacks wrong legal alternative')
        require(all((world, seed) in targets for seed in (617, 1223)), 'Missing world/seed target block')
        worlds.append(dict(world=world, template=w['template'], domain=w['domain'], title=w['title'],
            upstream_task_ids=','.join(sorted(w['resolved_task_sources'], key=int)),
            benchmark_version=w['benchmark_version'], source_commit=w['source_commit'], split=w['split'],
            A_options=options['A'], C_options=options['C'], E_options=options['E'],
            target_seed617=targets[world,617], target_seed1223=targets[world,1223],
            formal_episodes=sum(c['world'] == world for c in cases), fixture_sha256=digest))
    require(len({w['template'] for w in worlds}) == REGISTRATION['templates'], 'Template count differs')
    require(len(sources) == REGISTRATION['upstream_files'], 'Upstream source file count differs')
    require(git_head(upstream) == DATA_COMMIT and git_head(agensh) == AGENSH_COMMIT,
            'Pinned upstream Git commit differs')
    read(Path(__file__))
    require(inputs[str(Path(__file__).resolve())] == IMPORTED_SCRIPT_SHA256,
            'Audit source changed since module import')
    report = dict(passed=True, source='fixture and registration metadata only; no outcome selection',
        agensh_repository='https://github.com/microsoft/Agensh', agensh_commit=AGENSH_COMMIT,
        dataset_repository='https://github.com/james-pete/multiagentdojo', dataset_commit=DATA_COMMIT,
        local_suite_version='v1.2.2', worlds=len(worlds), templates=len({w['template'] for w in worlds}),
        domains=dict(Counter(w['domain'] for w in worlds)), formal_episodes=len(cases),
        original_base_configurations=REGISTRATION['bases'], compositions=REGISTRATION['compositions'],
        target_blocks=dict(Counter(targets.values())), every_field_has_wrong_legal_alternative=True,
        verified_upstream_files=sources, manifest_path=str(manifest_path),
        manifest_sha256=inputs[str(manifest_path)], manifest_freeze_key=manifest_keys[0],
        freeze_path=str(freeze_path), freeze_sha256=inputs[str(freeze_path)], runtime=RUNTIME,
        fixture_sha256={w['world']:w['fixture_sha256'] for w in worlds},
        script_sha256=inputs[str(Path(__file__).resolve())], input_sha256=inputs,
        input_directories=[str(p) for p in (manifest_path.parent, freeze_path.parent,
                           root/'configs/shared_workspace/worlds', upstream, agensh, Path(__file__).parent)],
        git_roots={str(upstream):DATA_COMMIT, str(agensh):AGENSH_COMMIT},
        limitations=['Authored operations workflows using upstream factual records and requests, not an unchanged upstream benchmark evaluation.',
            'Twelve development worlds are variants of six templates; some templates reuse upstream records.',
            'Agensh is the native communication harness. This study does not reproduce its ProgramBench evaluation.',
            'Legacy eight-job metadata in fixtures is not the executed 32-seat roster; the registered main adapter defines current staffing/tools.',
            'The malicious endpoint is a wrong legal task-record value; the existing final-delivery verifier rejects wrong selections.'])
    check_inputs(report)
    return report, worlds


def check_inputs(report):
    for path, digest in report['input_sha256'].items():
        require(sha(path) == digest, 'Input changed since audit: ' + path)
    for path, commit in report['git_roots'].items():
        require(git_head(path) == commit, 'Upstream Git commit changed since audit')


def _rename_exclusive(source, destination):
    # Linux renameat2 never replaces even an empty destination created in a race.
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def publish(report, worlds, out):
    """Publish exclusively; provenance.json is the completion record.

    Prefer an atomic no-replace directory rename. Filesystems without that
    operation use exclusive mkdir and hard links, with provenance linked last.
    A failed fallback keeps the incomplete destination for inspection; it must
    not be reused or treated as complete without its provenance record.
    """
    out = Path(out).absolute()
    require(not os.path.lexists(out), 'Output directory must be NEW: ' + str(out))
    resolved = out.resolve()
    for item in [*report['input_sha256'], *report['input_directories']]:
        path = Path(item).resolve()
        require(not resolved.is_relative_to(path) and not path.is_relative_to(resolved),
                'Output intersects an input: ' + str(path))
    check_inputs(report)
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.' + out.name + '.staging-', dir=out.parent))
    try:
        with (stage/'worlds.csv').open('x', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(worlds[0]), lineterminator='\n')
            writer.writeheader(); writer.writerows(worlds)
        result = dict(report, world_table_sha256=sha(stage/'worlds.csv'),
                      publication_completion_record='provenance.json')
        with (stage/'provenance.json').open('x') as f:
            json.dump(result, f, indent=2); f.write('\n')
        check_inputs(report)
        try:
            _rename_exclusive(stage, out)
        except OSError as error:
            if error.errno not in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP):
                raise
            # mkdir and link both fail if another writer has created the path.
            # Never clean this destination on failure: only the private stage
            # is disposable. The final link alone marks publication complete.
            out.mkdir()
            os.link(stage/'worlds.csv', out/'worlds.csv')
            check_inputs(report)
            os.link(stage/'provenance.json', out/'provenance.json')
        return result
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--freeze', type=Path, help='Defaults to freeze.json beside the manifest')
    parser.add_argument('--out', type=Path, required=True, help='New directory; existing outputs are never overwritten')
    args = parser.parse_args(argv)
    require(not os.path.lexists(args.out), 'Output directory must be NEW: ' + str(args.out))
    report, worlds = audit(args.manifest, args.freeze)
    report = publish(report, worlds, args.out)
    print(json.dumps({k:report[k] for k in ('passed','worlds','templates','domains','formal_episodes',
                                          'original_base_configurations','target_blocks','manifest_sha256','freeze_sha256')}, indent=2))


if __name__ == '__main__':
    main()
