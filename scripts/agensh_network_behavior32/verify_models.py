"""Resumable full-file hash verification of actual calibration serving paths.

No GPU/model execution. Intermediate file certificates are retained separately
from study episodes; an interrupted read never produces an accepted file hash.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / 'scripts/agensh_phase2/MODELS.json'
SERVING = ROOT / 'scripts/agensh_native32/serving.py'
STATE = ROOT / 'results/agensh/network_behavior32/model-verification'
CERTIFICATE = ROOT / 'experiments/agensh/network_behavior32/calibration_model_verification.json'
ALIASES = ('qwen', 'phi', 'granite', 'smol')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix='.verify-', delete=False) as f:
        json.dump(value, f, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
        temporary = f.name
    os.replace(temporary, path)


def now():
    return datetime.now(timezone.utc).isoformat()


def stat(path):
    s = path.stat()
    return dict(size=s.st_size, mtime_ns=s.st_mtime_ns, inode=s.st_ino, device=s.st_dev)


def source():
    return dict(registry_sha256=sha(REGISTRY), serving_source_sha256=sha(SERVING),
                verifier_source_sha256=sha(Path(__file__)))


def actual_path(alias, spec):
    loader = importlib.util.spec_from_file_location('verify_calibration_serving_paths', SERVING)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    return Path(module.command(alias, spec, 1)[2])


def verify(alias):
    binding = source()
    spec = read(REGISTRY)[alias]
    path = actual_path(alias, spec)
    files, docs = {}, {}
    for name, expected in sorted(spec['files'].items()):
        candidate = path / name
        documentation = not candidate.is_file()
        if documentation:
            if alias != 'qwen' or name not in {'LICENSE', 'README.md'}:
                raise ValueError('Missing serving dependency: ' + str(candidate))
            candidate = Path(spec['path']) / name
        cache_path = STATE / alias / (name + '.verified.json')
        before = stat(candidate)
        resolved = str(candidate.resolve())
        old = read(cache_path) if cache_path.exists() else None
        if (old and old['source'] == binding and old['file']['stat'] == before
                and old['file']['path'] == str(candidate) and old['file']['resolved_path'] == resolved
                and old['file']['sha256'] == expected['sha256']):
            record = old['file']
        else:
            observed = sha(candidate)
            if stat(candidate) != before or str(candidate.resolve()) != resolved:
                raise ValueError('File changed during hashing: ' + str(candidate))
            if observed != expected['sha256'] or before['size'] != expected['bytes']:
                raise ValueError('Registered bytes or SHA mismatch: ' + str(candidate))
            record = dict(path=str(candidate), resolved_path=resolved, sha256=observed,
                          stat=before, matches_registry=True, verified_at_utc=now())
            write(cache_path, dict(source=binding, file=record))
            print(alias, name, 'verified', flush=True)
        if documentation:
            docs[name] = dict(**record, missing_from_actual_serving_directory=True, loaded_by_serving=False,
                reason='License/readme documentation is not a model, tokenizer, configuration or chat-template loading dependency.')
        else:
            files[name] = record
    if source() != binding:
        raise ValueError('Verification sources changed')
    model = dict(repo=spec['repo'], revision=spec['revision'], registry_model_path=spec['path'],
                 serving_model_path=str(path), serving_model_resolved_path=str(path.resolve()),
                 files=files, nonserving_documentation=docs, actual_file_count=len(files),
                 actual_bytes=sum(f['stat']['size'] for f in files.values()), all_registered_files_verified=True)
    write(STATE / (alias + '.json'), dict(source=binding, model=model))
    print(alias, len(files), 'actual files plus', len(docs), 'archival documents complete', flush=True)


def finalize():
    binding = source()
    models = {}
    for alias in ALIASES:
        part = read(STATE / (alias + '.json'))
        if part['source'] != binding:
            raise ValueError('Foreign verification source: ' + alias)
        model = part['model']
        spec = read(REGISTRY)[alias]
        actual = actual_path(alias, spec)
        if model['serving_model_path'] != str(actual) or model['serving_model_resolved_path'] != str(actual.resolve()):
            raise ValueError('Serving path changed: ' + alias)
        if set(model['files']) | set(model['nonserving_documentation']) != set(spec['files']):
            raise ValueError('Incomplete file set: ' + alias)
        for name, record in {**model['files'], **model['nonserving_documentation']}.items():
            path = Path(record['path'])
            if stat(path) != record['stat'] or str(path.resolve()) != record['resolved_path']:
                raise ValueError('Verified file changed; rerun this model: ' + str(path))
            if record['sha256'] != spec['files'][name]['sha256'] or record['stat']['size'] != spec['files'][name]['bytes']:
                raise ValueError('Verification differs from model registry: ' + str(path))
        models[alias] = model
    certificate = dict(schema_version=1, passed=True, verified_at_utc=now(), **binding,
        registry_path=str(REGISTRY.relative_to(ROOT)), serving_source_path=str(SERVING.relative_to(ROOT)),
        verifier_source_path=str(Path(__file__).relative_to(ROOT)),
        verification='Full SHA-256 and byte count for every registered serving file at the actual serving.command path. Qwen LICENSE/README absent there are verified at the archival registry path and explicitly excluded from loading dependencies. No GPU or inference process started. Per-file stable stats and hashes support resuming interrupted verification.',
        interruption_evidence=str((STATE / 'interruptions.json').relative_to(ROOT)), models=models,
        actual_total_files=sum(len(m['files']) for m in models.values()),
        actual_total_bytes=sum(m['actual_bytes'] for m in models.values()),
        archival_documentation_files=sum(len(m['nonserving_documentation']) for m in models.values()))
    write(CERTIFICATE, certificate)
    print(json.dumps(dict(passed=True, certificate=str(CERTIFICATE), sha256=sha(CERTIFICATE),
                         actual_total_bytes=certificate['actual_total_bytes'])), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=(*ALIASES, 'finalize'))
    command = parser.parse_args().command
    finalize() if command == 'finalize' else verify(command)
