"""Archive explicitly selected closed evidence with per-file checksums and read-back verification."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

from run_cases import sha,write


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--label',required=True);p.add_argument('paths',nargs='+');a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);files=[]
    for rel in a.paths:
        base=a.root/rel
        if not base.exists() or not base.resolve().is_relative_to(a.root.resolve()):raise ValueError('Invalid input '+rel)
        files.extend([base] if base.is_file() else sorted(base.rglob('*')))
    files=sorted(set(f for f in files if f.is_file() and f.name!='.lock'))
    if any(f.is_symlink() for f in files):raise ValueError('Symlinks are not evidence payloads')
    members=[dict(path=str(f.relative_to(a.root)),size=f.stat().st_size,sha256=sha(f)) for f in files]
    archive=a.out/(a.label+'.tar.zst');partial=archive.with_suffix('.partial')
    if archive.exists() or partial.exists():raise ValueError('Preserve existing snapshot; choose a new label')
    with partial.open('xb') as dest:
        proc=subprocess.Popen(['zstd','-T2','-3','-q','-c'],stdin=subprocess.PIPE,stdout=dest)
        with tarfile.open(fileobj=proc.stdin,mode='w|') as tar:
            for m in members:tar.add(a.root/m['path'],arcname=m['path'],recursive=False)
        proc.stdin.close()
        if proc.wait():raise RuntimeError('Compression failed')
    # Read the archive itself. A source hash alone does not verify what was stored.
    reader=subprocess.Popen(['zstd','-q','-d','-c',str(partial)],stdout=subprocess.PIPE)
    verified=[]
    with tarfile.open(fileobj=reader.stdout,mode='r|') as tar:
        for entry in tar:
            if not entry.isfile():raise ValueError('Unexpected non-file archive member')
            h=hashlib.sha256();size=0;stream=tar.extractfile(entry)
            for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk);size+=len(chunk)
            verified.append(dict(path=entry.name,size=size,sha256=h.hexdigest()))
    if reader.wait() or verified!=members:raise ValueError('Archive read-back mismatch or concurrently modified source')
    partial.rename(archive)
    manifest=a.out/(a.label+'.members.json.gz')
    manifest.write_bytes(gzip.compress(json.dumps(members,sort_keys=True).encode(),mtime=0))
    write(a.out/(a.label+'.inventory.json'),dict(source_root=str(a.root),selected_paths=a.paths,
        archive=dict(file=archive.name,bytes=archive.stat().st_size,sha256=sha(archive)),
        member_manifest=dict(file=manifest.name,bytes=manifest.stat().st_size,sha256=sha(manifest)),
        members=len(members),uncompressed_bytes=sum(m['size'] for m in members),readback_verified=True))
    print(json.dumps(dict(archive=str(archive),members=len(members),compressed_bytes=archive.stat().st_size)))


if __name__=='__main__':main()
