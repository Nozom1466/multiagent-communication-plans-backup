"""Package scripts, registered plans, inputs, accounting and traces for both runs."""
import hashlib
import io
import os
from pathlib import Path
import tarfile

ROOT=Path(__file__).resolve().parents[2]
R=ROOT/"results/agensh"


def collect():
    selected=set()
    def add_tree(root,predicate):
        selected.update(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and predicate(p))
    for name in ["experiments/agensh","scripts/agensh","scripts/agensh_dependency","tasks/blocked-team","configs/shared_workspace/worlds"]:
        add_tree(ROOT/name,lambda p:p.suffix in {".md",".py",".sh",".mjs",".toml",".patch",".txt",".json"})
    for folder in [R/"tables",R/"dependency/tables",R/"dependency/program"]:
        add_tree(folder,lambda p:True)
    for folder in [R/"main",R/"oracle",R/"pilot",R/"pilot-final",*[R/"dependency"/p for p in ("main","check","check-final","pilot","pilot-final")]]:
        add_tree(folder,lambda p:p.name in {"manifest.json","DONE.json","launch.json","audit.json","outcome.json","fixture.json","events.jsonl"})
    selected.add(R/"dependency/manifest.json")
    for folder in [R/"logs",R/"dependency/logs"]:
        add_tree(folder,lambda p:p.name=="services.json")
    return sorted(selected)


def package():
    files=collect()
    assert len(list((R/"main").glob("*/DONE.json")))==96 and len(list((R/"dependency/main").glob("*/DONE.json")))==144
    hashes=[];archive=R/"Agensh_Experiments.tar.gz";tmp=R/"Agensh_Experiments.inprogress"
    with tarfile.open(tmp,"w:gz",compresslevel=6) as tar:
        for f in files:
            name=str(f.relative_to(ROOT));hashes.append(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+name+"\n")
            tar.add(f,arcname=name,recursive=False)
        body="".join(hashes).encode();info=tarfile.TarInfo("SHA256SUMS"); info.size=len(body)
        tar.addfile(info,io.BytesIO(body))
    with tarfile.open(tmp,"r:gz") as tar:
        for line in hashes:
            digest,name=line.rstrip("\n").split("  ",1)
            p=tar.extractfile(name)
            assert hashlib.sha256(p.read()).hexdigest()==digest
        assert len(tar.getmembers())==len(files)+1
    os.replace(tmp,archive)
    checksum=hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".gz.sha256").write_text(checksum+"  "+archive.name+"\n")
    print(archive.name,len(files),"files",archive.stat().st_size,"bytes",checksum)

if __name__=="__main__":package()
