"""Pinned CPU-only refresh of the explicitly preliminary presentation."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
GROUP=Path('/data/group_data/cx_group/tianshim')
OUT=GROUP/'network_behavior32_presentation_refresh'
STUDY=ROOT/'results/agensh/network_behavior32/main-v3'
V3=ROOT/'scripts/agensh_network_behavior32_v3'
PYTHON=GROUP/'nb32_presentation_env/bin/python'
SOFFICE=GROUP/'nb32_presentation_tools/extracted/opt/libreoffice25.8/program/soffice'
FONTS=GROUP/'nb32_presentation_fonts'
SNAPSHOT=ROOT/'docs/presentation_20261130/interim_data/build_snapshot.py'
DEFENSE_DATA=ROOT/'docs/presentation_20261130/interim_defense'
DEFENSE_MANIFEST_SHA='7bcdbe73725d5336b6bfe53c1891c137d8d1cba25b0a1da7e2424171b1a053c9'
SLIDES=10
FREEZE='9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d'
CORE='3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134'
CORE_SOURCE=STUDY/'analysis'/CORE/'analysis_source.json'
BEGIN_EPOCH=1796122800
BEGIN_UTC='2026-12-01T11:00:00+00:00'
BEGIN_LOCAL='2026-12-01T06:00:00-05:00'
DEADLINE_EPOCH=1796126400
START_SELF=Path(__file__).read_bytes()
STOP=False
SPAWNING=False
MANAGING_CHILD=False


class Interrupted(BaseException):pass


def require(ok,reason):
    if not ok:raise ValueError(reason)


def stopped(signum,frame):
    global STOP
    if not STOP:
        STOP=True
        if not SPAWNING and not MANAGING_CHILD:
            raise Interrupted('Presentation refresh allocation interrupted')


def check_stop():
    p=os.getenv('NB32_REFRESH_STOP_FILE')
    if STOP or (p and Path(p).is_file() and Path(p).stat().st_size):
        raise Interrupted('Presentation refresh stop requested')


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):check_stop();h.update(b)
    return h.hexdigest()


def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def read(p):return json.loads(Path(p).read_text())


def write(p,x,replace=False):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    if replace:
        tmp=p.with_name('.'+p.name+'.'+uuid.uuid4().hex+'.partial')
        write(tmp,x);os.replace(tmp,p)
    else:
        with p.open('xb') as f:f.write(canonical(x)+b'\n');f.flush();os.fsync(f.fileno())


def core_sources():
    meta=read(CORE_SOURCE)
    body=dict(files=meta['source_sha256'],environment=meta['environment'])
    require(meta['fingerprint']==CORE==hashlib.sha256(canonical(body)).hexdigest(),'Wrong captured core source fingerprint')
    require(all(sha(p)==s for p,s in meta['source_sha256'].items()),'Frozen analysis dependency changed')
    return meta


def source_paths():
    core=core_sources()
    names=[HERE/n for n in ('refresh.py','refresh_worker.sh','test_refresh.py','test_refresh_content.py','REFRESH.md','build.py')]
    names += [SNAPSHOT,CORE_SOURCE,STUDY/'freeze.json']
    names += [DEFENSE_DATA/n for n in ('manifest.json','method_outcomes.csv','COHORT_SEALED.json')]
    names += [V3/n for n in ('post_obstruction_paths.py','environment_figures.py','POST_OBSTRUCTION_PATHS.md')]
    names += [Path(p) for p in core['source_sha256']]
    return sorted(set(p.resolve() for p in names))


def environment():
    require(Path(sys.prefix).resolve()==PYTHON.parent.parent.resolve(),'Use the isolated presentation Python')
    p=subprocess.run([str(SOFFICE),'--version'],capture_output=True,text=True,check=True,timeout=30)
    return dict(python=sys.version,executable=str(Path(sys.executable).resolve()),prefix=str(Path(sys.prefix).resolve()),
                packages={n:importlib.metadata.version(n) for n in ('python-pptx','matplotlib','numpy','Pillow','PyMuPDF','lxml')},
                soffice=str(SOFFICE),soffice_version=p.stdout.strip(),
                font_sha256={str(p):sha(p) for p in [FONTS/'fonts.conf',*[FONTS/'Arial'/n for n in ('Arial.TTF','Arialbd.TTF','Arialbi.TTF','Ariali.TTF')]]},
                tool_sha256={str(p):sha(p) for p in (PYTHON.resolve(),SOFFICE,SOFFICE.with_name('soffice.bin'))})


def pin_body():
    require(Path(__file__).read_bytes()==START_SELF,'Refresh source changed during import')
    require(sha(STUDY/'freeze.json')==FREEZE,'Wrong runtime freeze')
    return dict(schema_version=1,kind='preliminary_presentation_refresh',files={str(p):sha(p) for p in source_paths()},
                environment=environment(),runtime_freeze=FREEZE,core_fingerprint=CORE,output_root=str(OUT),
                not_before_epoch=BEGIN_EPOCH,not_before_utc=BEGIN_UTC,not_before_pittsburgh=BEGIN_LOCAL,
                desired_delivery_epoch=DEADLINE_EPOCH,fixed_defense_snapshot=defense_snapshot())


def make_pin(path):
    body=pin_body();body['fingerprint']=hashlib.sha256(canonical(body)).hexdigest();write(path,body);return body


def verify_pin(path,expected):
    digest=sha(path);pin=read(path);body={k:v for k,v in pin.items() if k!='fingerprint'}
    require(pin['fingerprint']==expected==hashlib.sha256(canonical(body)).hexdigest(),'Source pin fingerprint mismatch')
    require(body==pin_body(),'Refresh source, interpreter, tools or target time changed')
    require(sha(path)==digest,'Source pin changed while reading');return pin


def live_group(pgid):
    """Linux descendants may outlive their already-reaped process-group leader."""
    members=[]
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():continue
        try:fields=(entry/'stat').read_text().rpartition(')')[2].split()
        except (FileNotFoundError,ProcessLookupError,PermissionError):continue
        if len(fields)>2 and int(fields[2])==pgid and fields[0] not in ('Z','X'):
            members.append(int(entry.name))
    return members


def terminate(child):
    if child is None:return
    try:os.killpg(child.pid,signal.SIGTERM)
    except ProcessLookupError:
        child.wait(timeout=2);return
    # Waiting only for the leader is insufficient: a shell/CLI may exit while
    # a descendant keeps writing. Bound the whole owned group before unlock.
    until=time.monotonic()+2
    while live_group(child.pid) and time.monotonic()<until:time.sleep(.03)
    if live_group(child.pid):
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    child.wait(timeout=2)
    until=time.monotonic()+2
    while live_group(child.pid) and time.monotonic()<until:time.sleep(.03)
    require(not live_group(child.pid),'Owned subprocess group could not be stopped; do not requeue over it')


def stage(command,attempt,name):
    global SPAWNING,MANAGING_CHILD
    child=None
    # Cover cleanup entry as well as cleanup itself. A first signal cannot
    # asynchronously unwind the finally block while owned descendants live.
    MANAGING_CHILD=True
    try:
        check_stop()
        write(attempt/(name+'.command.json'),dict(command=list(map(str,command)),at=time.time()))
        with (attempt/(name+'.stdout.log')).open('xb') as out,(attempt/(name+'.stderr.log')).open('xb') as err:
            SPAWNING=True
            try:child=subprocess.Popen(list(map(str,command)),cwd=ROOT,stdout=out,stderr=err,start_new_session=True,env={**os.environ,'FONTCONFIG_FILE':str(FONTS/'fonts.conf')})
            finally:SPAWNING=False
            while True:
                check_stop()
                try:code=child.wait(timeout=.2);break
                except subprocess.TimeoutExpired:continue
            check_stop()
            require(code==0,name+' failed with exit '+str(code))
    finally:
        try:terminate(child)
        finally:MANAGING_CHILD=False
    check_stop()


def isolated_snapshot(attempt):
    """The unmodified producer's early latest pointer remains attempt-local."""
    replica=attempt/'replica'
    target=replica/'docs/presentation_20261130/interim_data/build_snapshot.py'
    target.parent.mkdir(parents=True);target.write_bytes(SNAPSHOT.read_bytes())
    (replica/'scripts').mkdir()
    (replica/'scripts/agensh_network_behavior32_v3').symlink_to(V3,target_is_directory=True)
    p=replica/'results/agensh/network_behavior32';p.mkdir(parents=True)
    (p/'main-v3').symlink_to(STUDY.resolve(),target_is_directory=True)
    require(sha(target)==sha(SNAPSHOT),'Snapshot source copy changed')
    return replica,target


def verify_snapshot(home):
    p=home/'snapshot_manifest.json';digest=sha(p);m=read(p)
    require(m['status']=='partial_preliminary_snapshot' and m['final_study_complete'] is False,'Snapshot lost preliminary label')
    require(m['runtime_freeze']==FREEZE and m['analysis_source_fingerprint']==CORE,'Wrong snapshot runtime/core')
    require(m['selected_agent_episodes']==32*m['selected_cases'] and m['two_event_definition_seat_rows']==64*m['selected_cases'],
            'Snapshot seat/view counts differ')
    require(len(set(m['selected_case_ids']))==m['selected_cases'],'Duplicate snapshot cases')
    require(all(sha(s)==v for s,v in m['source_sha256'].items()),'Snapshot source changed')
    expected=m['output_sha256']
    actual={str(x.relative_to(home)) for x in home.rglob('*') if x.is_file()}
    require(actual==set(expected)|{'snapshot_manifest.json'},'Snapshot inventory differs')
    for name,value in expected.items():
        f=home/name
        require(not Path(name).is_absolute() and home.resolve() in f.resolve().parents and not f.is_symlink(), 'Unsafe snapshot output')
        require(sha(f)==value,'Snapshot output changed: '+name)
    require(sha(p)==digest,'Snapshot manifest changed while reading')
    return dict(path=str(p.resolve()),sha256=digest,selected_cases=m['selected_cases'],cutoff=m['cutoff'])


def defense_snapshot(data=None):
    data=Path(data or DEFENSE_DATA);manifest=data/'manifest.json';digest=sha(manifest)
    require(digest==DEFENSE_MANIFEST_SHA,'Wrong fixed defense snapshot manifest')
    meta=read(manifest);seal_path=data/'COHORT_SEALED.json';seal_digest=sha(seal_path);seal=read(seal_path)
    require(meta['complete_registered_study'] is False,'Defense snapshot must remain preliminary')
    require(sha(data/'method_outcomes.csv')==meta['output_sha256']['method_outcomes.csv']
            and seal_digest==meta['output_sha256']['COHORT_SEALED.json']==meta['cohort_seal_sha256'],
            'Fixed defense input hash mismatch')
    cohort={k:v for k,v in seal.items() if k not in {'case_ids','block_ids'}}
    require(meta['cohort']==cohort and meta['snapshot_cutoff_utc']==cohort['snapshot_cutoff_utc'],
            'Defense cohort binding mismatch')
    require((cohort['unique_episodes'],cohort['joint_blocks'],cohort['unique_bases'])==(768,96,83)
            and len(seal['case_ids'])==len(set(seal['case_ids']))==768
            and len(seal['block_ids'])==len(set(seal['block_ids']))==96,'Wrong fixed defense cohort support')
    require(cohort['snapshot_cutoff_utc']=='2026-11-30T06:07:05.727741+00:00','Defense snapshot cutoff changed')
    require(sha(manifest)==digest and sha(seal_path)==seal_digest,'Defense binding changed while reading')
    return dict(source=str(data.resolve()),manifest_sha256=digest,cohort=cohort,
                method_outcomes_sha256=meta['output_sha256']['method_outcomes.csv'],cohort_seal_sha256=seal_digest,
                snapshot_cutoff_utc=cohort['snapshot_cutoff_utc'],snapshot_cutoff_est='2026-11-30 01:07 EST',
                refreshed_by_driver=False)


def verify_deck(home,snapshot):
    from pptx import Presentation
    p=home/'build_manifest.json';digest=sha(p);m=read(p)
    require(m['slides']==m['speaker_notes']==SLIDES and m['object_bounds']=='passed','Incomplete deck manifest')
    require(m['data_snapshot']==str(snapshot.resolve()) and m['snapshot_sha256']==sha(snapshot/'snapshot_manifest.json'), 'Deck snapshot mismatch')
    require(m['builder_sha256']==sha(HERE/'build.py'),'Deck builder changed')
    defense=defense_snapshot()
    require(m.get('defense_evidence')=={k:defense[k] for k in ('manifest_sha256','source','cohort','method_outcomes_sha256')},
            'Deck fixed defense binding mismatch')
    for name,h in m['input_sha256'].items():require(sha(snapshot/name)==h,'Deck input changed')
    for name,h in m['files'].items():
        require(Path(name).name==name and sha(home/name)==h,'Deck output changed')
    deck=Presentation(home/'agent_network_brief.pptx')
    require(len(deck.slides)==SLIDES,'PPTX slide count differs')
    actual_notes=[]
    for s in deck.slides:
        require(s.has_notes_slide and len(s.notes_slide.notes_text_frame.text.strip())>100,'Missing speaker notes')
        note=s.notes_slide.notes_text_frame.text.strip()
        require(re.search(r'[\u3400-\u9fff]',note) is not None,'Chinese speaker notes are required on every slide')
        actual_notes.append(note)
        for z in s.shapes:require(z.left>=0 and z.top>=0 and z.left+z.width<=deck.slide_width+1000 and z.top+z.height<=deck.slide_height+1000,'PPT shape outside slide')
    notes=(home/'speaker_notes_zh.md').read_text()
    require(re.findall(r'^## (\d+)\.',notes,re.M)==[str(i) for i in range(1,SLIDES+1)],'Markdown notes do not match ten slides')
    bodies=re.split(r'^## \d+\. [^\n]*\n',notes,flags=re.M)[1:]
    require([body.strip() for body in bodies]==actual_notes,'Markdown and embedded speaker notes differ')
    require(sha(p)==digest,'Deck manifest changed while reading')
    return dict(path=str(p.resolve()),sha256=digest,slides=SLIDES,notes=SLIDES,defense_snapshot=defense)


def verify_pdf(path,previews=None):
    import fitz
    with fitz.open(path) as pdf:
        require(not pdf.is_encrypted and len(pdf)==SLIDES,'Rendered PDF must contain ten readable pages')
        counts=[len(p.get_text().strip()) for p in pdf]
        require(all(n>=20 for n in counts),'Empty or unreadable rendered slide')
        if previews is not None:
            previews.mkdir()
            for i,p in enumerate(pdf,1):p.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False).save(str(previews/f'page-{i:03d}.png'))
    return dict(path=str(Path(path).resolve()),sha256=sha(path),pages=SLIDES,text_characters=counts,
                automatic_checks_only=True,human_visual_review='pending')


def outputs(attempt,snapshot,previews=False):
    return dict(snapshot=verify_snapshot(snapshot),deck=verify_deck(attempt/'deck',snapshot),
                pdf=verify_pdf(attempt/'rendered/agent_network_brief.pdf',attempt/'page-previews' if previews else None))


def completion_ok(done,pin,runhome):
    require(done['fingerprint']==pin['fingerprint'] and done['runtime_freeze']==FREEZE,'Completion belongs to another pin')
    attempt=Path(done['attempt']);require(attempt.parent==runhome.resolve() and attempt.name.startswith('attempt-'),'Unsafe completed attempt')
    snapshot=Path(done['snapshot']);require(attempt in snapshot.parents,'Snapshot outside completed attempt')
    require(outputs(attempt,snapshot)==done['verified_outputs'],'Completed artifacts changed')
    for name,digest in done['artifact_sha256'].items():
        f=attempt/name;require(not Path(name).is_absolute() and attempt in f.resolve().parents and sha(f)==digest,'Completed artifact changed')
    return done


def promote(out,done):
    write(out/'latest.json',dict(kind='auto_refreshed_preliminary_presentation',fingerprint=done['fingerprint'],
        attempt=done['attempt'],snapshot=done['snapshot'],verified_outputs=done['verified_outputs'],
        completed_at=done['completed_at'],data_freshness=freshness(done['verified_outputs']),
        human_visual_review='pending',backup_status='not_uploaded_by_refresh'),replace=True)


def freshness(checked):
    defense=checked['deck']['defense_snapshot']
    return dict(behavior=dict(cutoff=checked['snapshot']['cutoff'],updated_by_this_refresh=True),
                defense=dict(cutoff_utc=defense['snapshot_cutoff_utc'],cutoff_est=defense['snapshot_cutoff_est'],
                             fixed_unique_episodes=768,updated_by_this_refresh=False))


def execute(args):
    require(time.time()>=BEGIN_EPOCH,'Not yet December1 06:00 Pittsburgh; no early refresh')
    pin=verify_pin(args.source_pin,args.expected_source_fingerprint)
    out=Path(args.out).resolve();require(out==OUT.resolve(),'Only the separate group refresh output root is allowed')
    out.mkdir(parents=True,exist_ok=True)
    with (out/'.refresh.lock').open('ab') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        runhome=out/('run-'+pin['fingerprint']);runhome.mkdir(exist_ok=True)
        if (runhome/'DONE.json').exists():
            done=completion_ok(read(runhome/'DONE.json'),pin,runhome);verify_pin(args.source_pin,pin['fingerprint']);promote(out,done);return done
        attempt=runhome/('attempt-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);attempt.mkdir()
        try:
            write(attempt/'source_pin.json',pin)
            write(attempt/'started.json',dict(at=time.time(),requested_begin_epoch=BEGIN_EPOCH,deadline_epoch=DEADLINE_EPOCH,
                                            job=os.getenv('SLURM_JOB_ID'),preliminary=True))
            replica,script=isolated_snapshot(attempt)
            stage([PYTHON,script],attempt,'snapshot')
            pointer=read(script.parent/'latest.json');snapshot=(replica/pointer['snapshot']).resolve()
            require(attempt.resolve() in snapshot.parents and sha(snapshot/'snapshot_manifest.json')==pointer['manifest_sha256'],'Invalid isolated snapshot pointer')
            verify_snapshot(snapshot)
            stage([PYTHON,HERE/'build.py','--data',snapshot,'--out',attempt/'deck'],attempt,'build')
            verify_deck(attempt/'deck',snapshot)
            (attempt/'rendered').mkdir()
            stage([SOFFICE,'-env:UserInstallation='+str((attempt/'lo-profile').as_uri()),'--headless','--convert-to','pdf','--outdir',attempt/'rendered',attempt/'deck/agent_network_brief.pptx'],attempt,'render')
            checked=outputs(attempt,snapshot,previews=True)
            verify_pin(args.source_pin,pin['fingerprint']);check_stop()
            # Runtime LibreOffice profile is not part of the published result;
            # all actual presentation, snapshot and inspection artifacts are.
            artifacts={str(p.relative_to(attempt)):sha(p) for base in [attempt/'deck',attempt/'rendered',attempt/'page-previews'] for p in base.rglob('*') if p.is_file()}
            done=dict(schema_version=1,fingerprint=pin['fingerprint'],runtime_freeze=FREEZE,attempt=str(attempt.resolve()),
                      snapshot=str(snapshot),verified_outputs=checked,artifact_sha256=artifacts,completed_at=time.time(),
                      data_freshness=freshness(checked),
                      preliminary=True,full_study_complete=False,human_visual_review='pending',
                      backup_status='not_archived_or_uploaded_by_this_driver')
            # An interrupted JSON write must never leave a visible false DONE.
            write(attempt/'COMPLETE.json',done,replace=True)
            write(runhome/'DONE.json',done,replace=True)
            promote(out,done);return done
        except BaseException as error:
            write(attempt/('INTERRUPTED.json' if isinstance(error,Interrupted) else 'FAILED.json'),dict(type=type(error).__name__,reason=str(error),at=time.time()))
            raise


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--make-pin',type=Path);ap.add_argument('--source-pin',type=Path)
    ap.add_argument('--expected-source-fingerprint');ap.add_argument('--out',type=Path,default=OUT);args=ap.parse_args()
    try:
        signal.signal(signal.SIGUSR1,stopped);signal.signal(signal.SIGTERM,stopped)
        marker=os.getenv('NB32_REFRESH_READY_FILE')
        if marker:Path(marker).write_text('ready\n')
        check_stop()
        if args.make_pin:result=make_pin(args.make_pin)
        else:
            require(args.source_pin and args.expected_source_fingerprint,'Explicit source pin and fingerprint required');result=execute(args)
        print(json.dumps(result,ensure_ascii=False));return 0
    except Interrupted:return 75


if __name__=='__main__':sys.exit(main())
