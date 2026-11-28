"""Make a self-contained release, then read and verify each archived member."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import tarfile

ROOT=Path(__file__).resolve().parents[2]

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        while chunk:=stream.read(2**22):h.update(chunk)
    return h.hexdigest()

def pack(root):
    out=root/"results/agensh/trajectory"
    docs=root/"experiments/agensh/trajectory"
    files=[out/"trajectories.sqlite3",out/"validation.json",*(out/"tables").glob("*.csv"),
           *(root/"scripts/agensh_trajectory").glob("*.py"),root/"scripts/agensh_trajectory/schema.sql",
           *docs.glob("*.md"),docs/"paired_timeline.png",root/"results/agensh/scale32/delivery/Agensh_32_vs_8.tar.gz",
           root/"results/agensh/scale32/delivery/Agensh_32_vs_8.tar.gz.sha256"]
    files=sorted(files);assert len(set(files))==len(files)
    expected={str(f.relative_to(root)):sha(f) for f in files}
    index="".join(f"{v}  {k}\n" for k,v in expected.items()).encode()
    dest=out/"delivery";dest.mkdir(exist_ok=True)
    final=dest/"Agensh_Trajectory_Analysis.tar.gz";tmp=dest/".trajectory-release.part"
    with tmp.open("wb") as raw,gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0,compresslevel=4) as zipped,tarfile.open(mode="w|",fileobj=zipped) as tf:
        for f in files:
            member=tf.gettarinfo(str(f),arcname=str(f.relative_to(root)));member.uid=member.gid=member.mtime=0
            member.uname=member.gname="";member.mode=0o644
            with f.open("rb") as stream:tf.addfile(member,stream)
        member=tarfile.TarInfo("SHA256SUMS");member.size=len(index);member.mode=0o644;tf.addfile(member,io.BytesIO(index))
    seen=set()
    with tarfile.open(tmp,mode="r|gz") as tf:
        for m in tf:
            assert m.isfile() and m.name not in seen;seen.add(m.name)
            stream=tf.extractfile(m)
            if m.name=="SHA256SUMS":assert stream.read()==index
            else:
                h=hashlib.sha256()
                while b:=stream.read(2**22):h.update(b)
                assert h.hexdigest()==expected[m.name],m.name
    assert seen==set(expected)|{"SHA256SUMS"}
    os.replace(tmp,final);digest=sha(final)
    (dest/(final.name+".sha256")).write_text(f"{digest}  {final.name}\n")
    print(f"{final}  {digest}  {len(seen)} members",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=ROOT);pack(p.parse_args().root.resolve())
