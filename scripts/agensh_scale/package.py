"""Archive selected physical attempts and frozen source, then stream-verify every member."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile

from build import HERE, OUT, PRIVATE, PRIMARY, ROOT, digest


def selected():
    files={PRIMARY,PRIVATE,OUT/"manifest.json"}
    for m in (json.loads(PRIMARY.read_text()),json.loads(PRIVATE.read_text()),json.loads((OUT/"manifest.json").read_text())):
        files.update(ROOT / name for name in m["sources"])
    files.update(p for p in HERE.iterdir() if p.is_file())
    files.update(p for p in (ROOT/"experiments/agensh/scale32").glob("*.md") if p.is_file())
    files.update((OUT/"tables").glob("*.csv"))
    files.update(p for p in (OUT/"program").iterdir() if p.is_file())
    files.update((ROOT/"scripts/agensh").glob("*.mjs"))
    files.update([ROOT/"scripts/agensh/reproduce.sh",ROOT/"experiments/agensh/RUNBOOK_zh.md"])
    for phase,n in (("check",36),("pilot",12),("main",480)):
        markers=sorted((OUT/phase).glob("*/DONE.json"))
        assert len(markers)==n
        for marker in markers:
            files.add(marker)
            m=json.loads(marker.read_text())
            a=marker.parent/m["attempt"]
            for name,expected in m["files"].items():
                file=a/name
                assert digest(file)==expected
                files.add(file)
    return sorted(files)


def package():
    files=selected()
    directory=OUT/"delivery"
    directory.mkdir(exist_ok=True)
    archive=directory/"Agensh_32_vs_8.tar.gz"
    scratch=archive.with_suffix(".part")
    checks={str(f.relative_to(ROOT)):digest(f) for f in files}
    listing="".join(f"{h}  {n}\n" for n,h in checks.items()).encode()
    with scratch.open("wb") as raw, gzip.GzipFile(fileobj=raw,mode="wb",compresslevel=5,mtime=0,filename="") as zipped, tarfile.open(fileobj=zipped,mode="w|") as tf:
        for f in files:
            name=str(f.relative_to(ROOT));info=tf.gettarinfo(str(f),arcname=name)
            info.uid=info.gid=0; info.uname=info.gname="";info.mtime=0
            with f.open("rb") as fd:
                tf.addfile(info,fd)
        info=tarfile.TarInfo("SHA256SUMS");info.size=len(listing);info.mode=0o644
        tf.addfile(info,io.BytesIO(listing))
    seen=set()
    with tarfile.open(scratch,mode="r|gz") as tf:
        for member in tf:
            assert member.isfile() and member.name not in seen
            seen.add(member.name)
            stream=tf.extractfile(member)
            if member.name=="SHA256SUMS":
                assert stream.read()==listing
            else:
                h=hashlib.sha256()
                while block:=stream.read(262144):
                    h.update(block)
                assert h.hexdigest()==checks[member.name],member.name
    assert seen==set(checks)|{"SHA256SUMS"}
    scratch.replace(archive)
    sha=digest(archive)
    (directory/(archive.name+".sha256")).write_text(f"{sha}  {archive.name}\n")
    print(archive,len(seen),sha,flush=True)


if __name__=="__main__":
    package()
