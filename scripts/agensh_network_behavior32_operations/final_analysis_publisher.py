"""Publish only the independently closed final-analysis bundle; own isolated clone."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path,PurePosixPath
import signal
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import closed_analysis_archive as producer
import isolated_publisher as transport
need,sha,load=transport.need,transport.sha,transport.load
STOP=False
IN_TRANSPORT=False
class PublisherInterrupted(BaseException):pass
SOURCE_NAMES=('final_analysis_publisher.py','final_analysis_publisher_worker.sh','closed_analysis_archive.py',
              'closed_analysis_archive_worker.sh','closed_shard_archive.py','isolated_publisher.py','publisher_worker.sh')

def source_hash():
    hashes={str(HERE/n):sha(HERE/n) for n in SOURCE_NAMES}
    hashes[str(producer.raw.ENGINE)]=sha(producer.raw.ENGINE)
    return hashlib.sha256(transport.canonical(hashes)).hexdigest()

def allowed_member(name,coverage):
    p=PurePosixPath(name);base=PurePosixPath(str(producer.raw.REL))
    need(not p.is_absolute() and '..' not in p.parts and p.is_relative_to(base),'Archive path escapes v3')
    rel=p.relative_to(base);parts=rel.parts
    need(not any(x in {'.git','.ssh','node_modules','weights','model_weights'} for x in parts),'Forbidden archive directory')
    environment_lock=PurePosixPath(str(producer.HOMES['environment'].relative_to(producer.ROOT)))/'.environment.lock'
    credential=any(x.lower().startswith('.env') or x.lower() in {'id_rsa','id_ed25519','credentials','credentials.json'} for x in parts)
    need(not credential or p==environment_lock,'Credential path forbidden')
    need(p.suffix.lower() not in {'.bin','.safetensors','.pt','.pth','.gguf','.db','.sqlite','.sqlite3','.pem','.key'},'Weights/database/key member forbidden')
    trees=[PurePosixPath(str(x.relative_to(producer.ROOT))) for x in producer.HOMES.values()]
    static=[base/'source',base/'source_external']
    is_tree=any(p.is_relative_to(root) for root in trees+static)
    exact={base/n for n in ('freeze.json','main_manifest.json','pilot_manifest.json','allocation_plan.json','pilot_certificate.json')}
    exact|={base/'analysis/submissions'/f'{kind}-20261129T1846Z.json' for kind in producer.FPS}
    exact|={PurePosixPath(str(x.relative_to(producer.ROOT))) for x in producer.PINS.values()}
    exact|={base/'operations'/x for x in ('analysis-11326340.log','environment-11326341.log','post-obstruction-11326342.log')}
    proof=base/'operations/closed-analysis-archive-proofs'/producer.LABEL
    need(is_tree or p in exact or (p.is_relative_to(proof) and len(p.relative_to(proof).parts)==2),'Member outside exact final-analysis scope')
    need(any(p.is_relative_to(PurePosixPath(x)) for x in coverage['roots']),'Member absent from declared roots')

def whole_tree_members(coverage,members,ledgerpaths,logs):
    expected=[*producer.HOMES.values(),*ledgerpaths,*logs,*producer.PINS.values()]
    expected += [producer.OUT/n for n in ('freeze.json','main_manifest.json','pilot_manifest.json','allocation_plan.json','pilot_certificate.json','source','source_external')]
    names={p.relative_to(producer.ROOT).as_posix() for p in expected}
    roots=coverage['roots'];proofbase=producer.raw.REL/'operations/closed-analysis-archive-proofs'/producer.LABEL
    proof=[Path(x) for x in roots if Path(x).is_relative_to(proofbase) and len(Path(x).relative_to(proofbase).parts)==1]
    need(len(proof)==1 and len(roots)==len(set(roots)) and set(roots)==names|{proof[0].as_posix()},'Final archive must include exactly all three whole trees plus closed provenance')
    producer.raw.safe_members(roots)
    actual={}
    for name in roots:
        path=producer.ROOT/name
        files=[path] if path.is_file() else [Path(base)/n for base,dirs,ns in os.walk(path,followlinks=False) for n in ns if '__pycache__' not in Path(base).parts and not n.endswith('.pyc')]
        for f in files:
            rel=f.relative_to(producer.ROOT).as_posix();need(rel not in actual,'Overlapping final archive roots')
            actual[rel]=f.stat().st_size
    need(actual=={r['path']:r['bytes'] for r in members},'Final archive omits or adds closed-tree files')

def bound_archive_outputs(membermap,bindings):
    for path,wanted in bindings.items():
        file=Path(path).resolve()
        need(file.is_relative_to(producer.OUT.resolve()),'Certified analysis output escapes version')
        logical=(producer.raw.REL/file.relative_to(producer.OUT.resolve())).as_posix()
        need(membermap.get(logical,{}).get('sha256')==wanted,'Archived output differs from completion evidence: '+logical)

def validate_bundle(directory,cfg,verify_archive=True):
    cfg.check();directory=Path(directory);label=producer.LABEL
    need(directory.name==label and directory.parent.resolve()==cfg.outbox.resolve() and not directory.is_symlink(),'Unexpected final-analysis bundle path')
    sealpath=directory/(label+'.SEALED.json');need(sealpath.is_file() and not sealpath.is_symlink() and sealpath.stat().st_size<=8*2**20,'Missing/oversize final seal')
    sealed=sha(sealpath);seal=load(sealpath)
    need(seal.get('schema_version')==1 and seal.get('label')==label and seal.get('mode')=='analysis_final' and seal.get('freeze')==producer.FREEZE,'Wrong final seal identity')
    need(seal.get('analysis_complete') is True and seal.get('paper_complete') is False and seal.get('snapshot_only') is True and seal.get('study_complete') is False,'Wrong completion scope')
    need(all(seal.get(k) is True for k in ('archive_verified','closure_verified','source_unchanged')),'Unverified final archive')
    need(seal.get('registered_episodes')==12060 and seal.get('all_agent_seats')==385920 and seal.get('source_fingerprints')==producer.FPS,'Final coverage differs')
    need(sha(cfg.runtime/'freeze.json')==producer.FREEZE,'Runtime freeze changed')
    files=seal['files'];need(isinstance(files,list) and 5<=len(files)<=10000,'Unexpected final file count')
    fixed={label+'.'+s for s in ('inventory.json','members.json.gz','coverage.json','source.json')};names=[x['file'] for x in files]
    need(len(names)==len(set(names)) and fixed<=set(names),'Missing/duplicate final file metadata')
    import re
    for row in files:
        name=row['file'];need(Path(name).name==name and (name in fixed or re.fullmatch(re.escape(label)+r'\.tar\.zst(?:\.part\d{4})?',name)),'Unsafe final file')
        p=directory/name;need(p.is_file() and not p.is_symlink() and p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],'Final file content changed')
    need({p.name for p in directory.iterdir()}==set(names)|{sealpath.name},'Unsealed final files')
    coverage=load(directory/(label+'.coverage.json'));source=load(directory/(label+'.source.json'));inv=load(directory/(label+'.inventory.json'))
    need(all(coverage.get(k)==seal[k] for k in ('label','mode','freeze','source_fingerprints','certificate_sha256')),'Final coverage metadata mismatch')
    need(coverage.get('closure_verified') is True and coverage.get('source_members_after_equal') is True and coverage.get('all_analysis_trees_and_attempts_included') is True,'Whole final trees not verified')
    need(coverage.get('paper_complete') is False,'Archive cannot claim a finished research paper')
    need(coverage['case_ids']==sorted(coverage['case_ids']) and len(set(coverage['case_ids']))==12060 and producer.digest(coverage['case_ids'])==seal['case_ids_digest'],'Final exact case digest differs')
    need(source.get('runtime_freeze')==producer.FREEZE and source.get('source_fingerprints')==producer.FPS and source.get('raw_helper_sha256')==producer.RAW_SHA,'Final source provenance mismatch')
    need(source.get('archiver_sha256')==sha(HERE/'closed_analysis_archive.py') and source.get('archive_engine_sha256')==sha(producer.raw.ENGINE),'Final packaging implementation changed')
    need(inv.get('label')==label and inv.get('snapshot_only') is True and inv.get('study_complete') is False and inv.get('independently_rehashed_all_members') is True,'Final inventory not independently checked')
    need(set(inv['roots'])==set(coverage['roots']),'Final inventory/coverage roots differ')
    memberpath=directory/(label+'.members.json.gz')
    need(inv['member_manifest']==dict(file=memberpath.name,sha256=sha(memberpath)),'Final member list binding differs')
    with gzip.open(memberpath,'rb') as f:buf=f.read(512*2**20+1)
    need(len(buf)<=512*2**20,'Oversize final member list');members=json.loads(buf)
    need(len(members)==inv['member_count']==len({x['path'] for x in members}),'Final member cardinality differs')
    for row in members:allowed_member(row['path'],coverage)
    need(sum(x['bytes'] for x in members)==inv['uncompressed_member_bytes'],'Final uncompressed length differs')
    rows={r['file']:r for r in files};parts=inv['parts'];partnames=[x['file'] for x in parts]
    need(set(partnames)==set(names)-fixed and len(partnames)==len(set(partnames)),'Final payload set differs')
    need(partnames==([label+'.tar.zst'] if len(parts)==1 and partnames[0]==label+'.tar.zst' else [label+'.tar.zst.part'+str(i).zfill(4) for i in range(len(parts))]),'Final payload ordering differs')
    need(all(x==rows[x['file']] for x in parts),'Final part digest disagreement')
    combined=hashlib.sha256();size=0
    for name in partnames:
        with (directory/name).open('rb') as f:
            for block in iter(lambda:f.read(1<<20),b''):combined.update(block);size+=len(block)
    need(size==inv['archive_bytes'] and combined.hexdigest()==inv['archive_sha256'],'Final payload combined hash differs')
    # Independently validate live closed certificates, cache outputs, source pins and current task closure.
    proof=producer.certify();tasks,ledgerpaths,logs=producer.ledgers();producer.scheduler(tasks)
    whole_tree_members(coverage,members,ledgerpaths,logs)
    need(proof['case_ids']==coverage['case_ids'] and proof['certificate_sha256']==seal['certificate_sha256'],'Final archive certifies another corpus')
    need(proof['binding']==coverage['binding'] and sorted(tasks)==coverage['job_ids'],'Final analysis/closure provenance differs')
    membermap={r['path']:r for r in members}
    bound_archive_outputs(membermap,proof['certified_output_sha256'])
    for kind,path in producer.cert_paths().items():
        name=path.relative_to(producer.ROOT).as_posix();need(membermap.get(name,{}).get('sha256')==seal['certificate_sha256'][kind],'Certified marker missing from archive')
    if verify_archive:transport.check_tar([directory/x for x in partnames],members)
    need(sha(sealpath)==sealed and all(sha(directory/x['file'])==x['sha256'] for x in files),'Final archive changed during independent validation')
    return dict(label=label,seal=seal,seal_sha256=sealed,files={transport.PREFIX+x['file']:dict(path=directory/x['file'],bytes=x['bytes'],sha256=x['sha256'],payload=x['file'] in partnames) for x in files}|{transport.PREFIX+sealpath.name:dict(path=sealpath,bytes=sealpath.stat().st_size,sha256=sealed,payload=False)})

def stop(signum,frame):
    global STOP
    STOP=True;transport.STOP=True
    if not IN_TRANSPORT:raise PublisherInterrupted('Final publisher advance signal')

def _main():
    global IN_TRANSPORT
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--execute',action='store_true');p.add_argument('--watch',action='store_true');p.add_argument('--expected-source');p.add_argument('--source-hash',action='store_true');p.add_argument('--interval',type=int,default=60)
    args=p.parse_args()
    if args.source_hash:print(source_hash());return 0
    captured=source_hash();need(not args.execute or args.expected_source==captured,'Explicit final publisher source fingerprint required')
    need(1<=args.interval<=60,'Interval must be1..60s');signal.signal(signal.SIGUSR1,stop);signal.signal(signal.SIGTERM,stop)
    cfg=transport.Settings(work=transport.GROUP/'network_behavior32_final_analysis_publisher');cfg.check();cfg.work.mkdir(parents=True,exist_ok=True)
    with transport.lock(cfg.work/'publisher.lock'):
        publisher=transport.Publisher(cfg);ready=False
        while not STOP:
            need(source_hash()==captured,'Final publisher source changed')
            directory=cfg.outbox/producer.LABEL
            if (directory/(producer.LABEL+'.SEALED.json')).is_file():
                try:
                    bundle=validate_bundle(directory,cfg)
                    need(source_hash()==captured,'Final publisher dependency changed during validation')
                    if args.execute:
                        IN_TRANSPORT=True
                        try:
                            if not ready:publisher.ensure_clone();ready=True
                            result=publisher.publish(bundle)
                        finally:IN_TRANSPORT=False
                    else:result=dict(label=bundle['label'],validated=True,read_only=True)
                    print(json.dumps(result),flush=True);return 0
                except ValueError as e:
                    publisher.journal('final-integrity-hold',reason=str(e));raise
                except (OSError,RuntimeError,subprocess.SubprocessError,producer.raw.NotReady) as e:
                    publisher.journal('final-transient-hold',reason=str(e));print(json.dumps(dict(pending=repr(e))),flush=True)
                    if not args.watch:return 2
            elif not args.watch:return 3
            for _ in range(args.interval):
                if STOP:break
                time.sleep(1)
    return 75

def main():
    try:return _main()
    except PublisherInterrupted:return 75

if __name__=='__main__':sys.exit(main())
