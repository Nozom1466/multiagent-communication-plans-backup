"""Make independently readable private-Page download parts, each below the attachment size limit."""
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/phase2"
DOC=ROOT/"experiments/agensh/phase2"
DATA=OUT/"analysis"
LIMIT=8_500_000


def part_file(path):
    return Path(path).read_bytes()


def split_files(entries, destination, stem):
    # Each source entry is already a small, independently readable file. The resulting
    # archives are regular ZIPs, not multi-part volumes requiring a special extractor.
    dest=[]
    bundle=[];used=0
    def close():
        nonlocal used
        if not bundle:return
        path=destination/f"{stem}-{len(dest)+1:02d}.zip"
        with ZipFile(path,"w",compression=ZIP_DEFLATED,compresslevel=5) as z:
            for key,data in bundle:z.writestr(key,data)
        assert path.stat().st_size<10*1024**2, path
        with ZipFile(path) as z:assert z.testzip() is None
        dest.append(path);bundle.clear();used=0
    for entry in entries:
        # A raw trace and its signed-off completion record share the same ZIP.
        group=entry if isinstance(entry,list) else [entry]
        members=[(str(name),part_file(value) if isinstance(value,Path) else value) for name,value in group]
        n=sum(len(data)+1024 for name,data in members)
        if used+n>LIMIT:close()
        assert n<LIMIT,[name for name,_ in members]
        bundle.extend(members);used+=n
    close()
    return dest


def detailed():
    for file in sorted(DATA.glob("*.csv.gz")):
        if file.stat().st_size < LIMIT-2048:
            yield file.name,file
            continue
        # For large tables, repeat the header for every partition. Gzip bytes
        # never exceed the size of the uncompressed chunk by more than 0.1%.
        with gzip.open(file,"rb") as src:
            header=next(src)
            buf=io.BytesIO(header);buf.seek(0,2);part=1
            for line in src:
                if buf.tell()+len(line)>LIMIT-24000:
                    yield file.name.replace(".csv.gz",f".{part:02d}.csv.gz"),gzip.compress(buf.getvalue(),mtime=0)
                    buf=io.BytesIO(header);buf.seek(0,2);part+=1
                buf.write(line)
            if buf.tell()>len(header):
                yield file.name.replace(".csv.gz",f".{part:02d}.csv.gz"),gzip.compress(buf.getvalue(),mtime=0)


def main():
    dest=DOC/"downloads";dest.mkdir(exist_ok=True)
    audit=json.loads((OUT/"audit.json").read_bytes())
    assert audit["complete"] and audit["matched_pairs_verified"]==360
    manifest=json.loads((DOC/"manifest.json").read_bytes())
    idx=[];blobs=[]
    for c in manifest["cases"]:
        folder=OUT/"episodes"/c["id"];done=json.loads((folder/"done.json").read_bytes())
        rel=Path("episodes")/c["id"]
        blobs.append([(rel/"done.json",folder/"done.json"),(rel/done["trace"],folder/done["trace"])])
        idx.append(dict(id=c["id"],pair_id=c["pair_id"],arm=c["arm"],relative_file=str(rel/done["trace"]),
                        sha256=done["sha256"],bytes=done["bytes"],decisions=done["decisions"]))
    with (DATA/"trace_index.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(idx[0]));w.writeheader();w.writerows(idx)
    meta=[(p.name,p) for p in sorted(DATA.glob("*.csv"))]
    meta.append(("model_choice_qa.json",DATA/"model_choice_qa.json"))
    meta += [(p.name,p) for p in [DOC/"GOAL_zh.md",DOC/"RESULTS_zh.md",DOC/"REPRODUCE_zh.md",DOC/"manifest.json",
               OUT/"freeze.json",OUT/"audit.json",OUT/"accounting.json",OUT/"jobs.tsv"]]
    meta += [(str(p.relative_to(ROOT)),p) for p in sorted((ROOT/"configs/shared_workspace/worlds").glob("*.json"))]
    meta += [(str(p.relative_to(ROOT)),p) for p in sorted((ROOT/"scripts/agensh_phase2").glob("*")) if p.is_file()]
    meta += [("calibration/"+p.name,p) for p in [OUT/"models/calibration.json",OUT/"models/pilot/summary.json",OUT/"models/pilot/audit.json"]]
    for extra in ("allocation_plan.json","runner_recovery_check.json","memory_amendment.json","audit_sample16.json","calibration_accounting.json","backfill_amendment.json"):
        if (OUT/extra).is_file():meta.append((extra,OUT/extra))
    meta += [(p.name,p) for p in sorted(OUT.glob("verified_requeue*.json"))]
    packs=split_files(meta,dest,"phase2-study")+split_files(detailed(),dest,"phase2-tables")+split_files(blobs,dest,"phase2-traces")
    files=[dict(file=p.name,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in packs]
    (dest/"checksums.json").write_text(json.dumps(files,indent=2)+"\n")
    print(json.dumps(files,indent=2))
if __name__=="__main__":
    main()
