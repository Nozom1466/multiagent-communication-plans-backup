"""Immutable research snapshots, including incomplete engineering attempts.

Never archives model weights or runtime databases. Roots must be explicitly
selected within this study. A snapshot is not a claim of study completion.
"""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path('results/agensh/network_behavior32')
DEST = ROOT/'backups/2026-11-29-network-behavior'
PART = 48 * 1024 * 1024


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def inventory(roots):
    rows = {}
    for name in roots:
        base = Path(name)
        if base.is_absolute() or '..' in base.parts or not base.is_relative_to(PREFIX):
            raise ValueError('Explicit study-relative roots only: '+str(base))
        path = ROOT/base
        if not path.exists():
            raise ValueError('Missing root: '+str(base))
        paths = [path] if path.is_file() else [Path(p)/n for p,ds,ns in os.walk(path,followlinks=True)
                 for n in ns if '__pycache__' not in Path(p).parts and not n.endswith('.pyc')]
        for file in paths:
            rel = file.relative_to(ROOT).as_posix()
            if rel in rows:
                raise ValueError('Overlapping roots: '+rel)
            if not file.is_file():
                raise ValueError('Nonregular member: '+rel)
            st = file.stat()
            rows[rel] = dict(path=rel,bytes=st.st_size,sha256=sha(file),mode=st.st_mode & 0o777)
    if not rows:
        raise ValueError('Empty snapshot')
    return [rows[k] for k in sorted(rows)]


def verify_tar(path, rows):
    expected = {r['path']:r for r in rows}
    seen = set()
    process = subprocess.Popen(['zstd','-qdc',str(path)],stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
            for member in archive:
                if not member.isfile() or member.name not in expected or member.name in seen:
                    raise ValueError('Unexpected archive member: '+member.name)
                h = hashlib.sha256()
                source = archive.extractfile(member)
                for block in iter(lambda: source.read(1 << 20), b''):
                    h.update(block)
                row = expected[member.name]
                if row['bytes'] != member.size or row['sha256'] != h.hexdigest():
                    raise ValueError('Archive content differs: '+member.name)
                seen.add(member.name)
        if process.wait() or seen != set(expected):
            raise ValueError('Incomplete archive')
    finally:
        if process.poll() is None:
            process.terminate();process.wait()


def create(label, roots):
    if not label or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in label):
        raise ValueError('Use a lowercase alphanumeric label with hyphens')
    DEST.mkdir(parents=True,exist_ok=True)
    if any(DEST.glob(label+'.*')):
        raise ValueError('Snapshot label already exists; never overwrite')
    rows = inventory(roots)
    with tempfile.TemporaryDirectory(prefix='.snapshot-',dir=DEST) as tmp:
        stage = Path(tmp)
        payload = stage/(label+'.tar.zst')
        with payload.open('wb') as sink:
            process = subprocess.Popen(['zstd','-q','-T1','-8','-c'],stdin=subprocess.PIPE,stdout=sink)
            try:
                with tarfile.open(fileobj=process.stdin,mode='w|',format=tarfile.PAX_FORMAT) as archive:
                    for row in rows:
                        member = tarfile.TarInfo(row['path'])
                        member.size,member.mode,member.mtime = row['bytes'],row['mode'],0
                        with (ROOT/row['path']).open('rb') as source:
                            archive.addfile(member,source)
                process.stdin.close()
                if process.wait():
                    raise ValueError('Compression failed')
            finally:
                if process.poll() is None:
                    process.terminate();process.wait()
        verify_tar(payload,rows)
        if inventory(roots) != rows:
            raise ValueError('Snapshot source changed during packaging; no publication')
        full_hash,full_size = sha(payload),payload.stat().st_size
        parts = []
        if full_size <= PART:
            parts.append(dict(file=payload.name,bytes=full_size,sha256=full_hash))
        else:
            with payload.open('rb') as stream:
                index = 0
                while block := stream.read(PART):
                    piece = stage/(payload.name+'.part'+str(index).zfill(4))
                    piece.write_bytes(block)
                    parts.append(dict(file=piece.name,bytes=len(block),sha256=sha(piece)))
                    index += 1
            payload.unlink()
        manifest = stage/(label+'.members.json.gz')
        manifest.write_bytes(gzip.compress(json.dumps(rows,separators=(',',':')).encode(),mtime=0))
        result = dict(schema=1,label=label,created_at=time.time(),roots=roots,
            snapshot_only=True,study_complete=False,member_count=len(rows),
            uncompressed_member_bytes=sum(r['bytes'] for r in rows),
            archive_bytes=full_size,archive_sha256=full_hash,parts=parts,
            member_manifest=dict(file=manifest.name,sha256=sha(manifest)),
            independently_rehashed_all_members=True,
            restore='Concatenate parts in listed order if split, then zstd -dc | tar -x. Paths are relative to the repository root.')
        (stage/(label+'.inventory.json')).write_text(json.dumps(result,indent=2)+'\n')
        for file in stage.iterdir():
            file.replace(DEST/file.name)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('roots',nargs='+')
    args = parser.parse_args()
    print(json.dumps(create(args.label,args.roots),indent=2))
