"""Separately pinned pastel CPU refresh of four preliminary research populations.

Never replaces the original refresh or writes to its output root. Every attempt
creates independent post-obstruction, whole/density, and joint eight-arm defense
snapshots, validates their separate cutoffs, builds nine slides and notes, and exports an
actual PDF. Automatic checks never claim human visual acceptance.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import tempfile
from zoneinfo import ZoneInfo
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
GROUP=Path('/data/group_data/cx_group/tianshim')
OUT=GROUP/'network_behavior32_presentation_refresh_pastel_obstruction'
STUDY=ROOT/'results/agensh/network_behavior32/main-v3'
V3=ROOT/'scripts/agensh_network_behavior32_v3'
PYTHON=GROUP/'nb32_presentation_env/bin/python'
SOFFICE=GROUP/'nb32_presentation_tools/extracted/opt/libreoffice25.8/program/soffice'
FONTS=GROUP/'nb32_presentation_fonts'
SNAPSHOT=ROOT/'docs/presentation_20261130/interim_data/build_snapshot.py'
DEFENSE_PRODUCER=HERE/'defense_snapshot.py'
WHOLE_PRODUCER=HERE/'whole_snapshot.py'
ROLE_PRODUCER=HERE/'role_density_snapshot.py'
BUILDER=HERE/'build_pastel_obstruction.py'
POST_PRODUCER=HERE/'post_role_density_snapshot.py'
import refresh_pastel as base_refresh
PALETTE_BUILDER=HERE/'build_pastel.py'
PALETTE_DEPENDENCIES=(PALETTE_BUILDER,HERE/'build_story.py',HERE/'build_revision.py',HERE/'build_dynamic.py',HERE/'revision_model_type.py',DEFENSE_PRODUCER)
BUILDER_DEPENDENCIES=(BUILDER,*PALETTE_DEPENDENCIES)
SLIDES=9
AUTHORS='Tianshi Ming, Ruohan Wang, Yixiong Fang'
SECTION_ORDER=('Cover','Topic','Dataset & setting','Finding 1','Finding 2','Finding 3','Finding 3 (continued)','Future defense 1','Future defense 2')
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
    p=os.getenv('NB32_PASTEL_POST_REFRESH_STOP_FILE')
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
    names=base_refresh.source_paths()
    names += [HERE/n for n in ('refresh_pastel_obstruction.py','refresh_pastel_obstruction_worker.sh',
        'test_refresh_pastel_obstruction.py','REFRESH_PASTEL_OBSTRUCTION.md',
        'build_pastel_obstruction.py','test_build_pastel_obstruction.py',
        'post_role_density_snapshot.py','test_post_role_density_snapshot.py','POST_ROLE_DENSITY_SNAPSHOT.md')]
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
    return dict(schema_version=2,kind='pastel_own_obstruction_and_untested_proposals_refresh',files={str(p):sha(p) for p in source_paths()},
                environment=environment(),runtime_freeze=FREEZE,core_fingerprint=CORE,output_root=str(OUT),
                not_before_epoch=BEGIN_EPOCH,not_before_utc=BEGIN_UTC,not_before_pittsburgh=BEGIN_LOCAL,
                desired_delivery_epoch=DEADLINE_EPOCH,
                evidence_contract='new whole trajectory and own-obstruction, matched same-role whole/post density from one exact whole snapshot; historical four-method evidence retained outside visible story; two proposed safeguards explicitly unimplemented and unevaluated; no fixed cohort sizes',
                automatic_checks_do_not_imply_human_visual_review=True)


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


def verify_defense(data):
    """Reproduce the copied small inputs offline; never scan raw/live outcomes."""
    data=Path(data).resolve();manifest=data/'manifest.json';before=sha(manifest);meta=read(manifest)
    require(meta['artifact']=='interim_matched_defense_summary' and meta['complete_registered_study'] is False,
            'Defense snapshot must remain preliminary')
    require(meta['runtime_freeze']==FREEZE and meta['analysis_source_fingerprint']==CORE,
            'Defense runtime/core differs')
    expected=meta['output_sha256']
    actual={str(x.relative_to(data)) for x in data.rglob('*') if x.is_file()}
    require(actual==set(expected)|{'manifest.json'},'Defense snapshot inventory differs')
    for name in expected:
        p=data/name
        require(not Path(name).is_absolute() and data in p.resolve().parents and not p.is_symlink(),
                'Unsafe defense snapshot output')
    source_hash=sha(DEFENSE_PRODUCER)
    spec=importlib.util.spec_from_file_location('_dynamic_refresh_defense_verifier',DEFENSE_PRODUCER)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    # The verifier source is pinned before and after import and execution.
    require(sha(DEFENSE_PRODUCER)==source_hash,'Defense verifier changed during import')
    with tempfile.TemporaryDirectory(prefix='nb32-dynamic-defense-check-') as temp:
        proof=mod.replay(data,Path(temp)/'reproduced')
    check_stop()
    require(proof['passed'] is True and proof['source_manifest_sha256']==before,
            'Defense offline replay failed or manifest changed')
    require(sha(manifest)==before and sha(DEFENSE_PRODUCER)==source_hash,'Defense verifier/input changed')
    seal=read(data/'COHORT_SEALED.json');cohort=meta['cohort']
    require(cohort=={k:v for k,v in seal.items() if k not in {'case_ids','block_ids'}},'Defense cohort binding mismatch')
    cutoff=cohort['snapshot_cutoff_utc']
    local=datetime.fromisoformat(cutoff).astimezone(ZoneInfo('America/New_York')).isoformat()
    binding=dict(manifest_sha256=before,source=str(data),cohort=cohort,
        method_outcomes_sha256=sha(data/'method_outcomes.csv'),cohort_seal_sha256=sha(data/'COHORT_SEALED.json'),
        snapshot_cutoff_utc=cutoff,verifier_sha256=source_hash,offline_replay_passed=True)
    return dict(binding=binding,cohort=cohort,snapshot_cutoff_utc=cutoff,snapshot_cutoff_pittsburgh=local,
                refreshed_by_driver=True,offline_replay=proof)


def verify_broad(data):
    """Offline verification of captured compact tables, never live trajectories."""
    data=Path(data).resolve();manifest=data/'manifest.json';before=sha(manifest);meta=read(manifest)
    require(meta['analysis']=='interim_whole_trajectory_and_matched_density' and meta['preliminary'] is True
            and meta['cohort_complete'] is False,'Whole/density snapshot lost its interim scope')
    require(meta['runtime_freezes']==[FREEZE] and meta['analysis_source_fingerprint']==CORE,'Whole/density runtime/core differs')
    coverage=dict(complete=meta['input_cohort_complete'],completed_episodes=meta['input_completed_episodes'],
                  registered_episodes=meta['input_registered_episodes'])
    require(coverage['registered_episodes']==12060 and 0<=coverage['completed_episodes']<=12060
            and coverage['complete']==(coverage['completed_episodes']==12060), 'Whole/density input coverage differs')
    outputs=meta['output_sha256'];actual={str(p.relative_to(data)) for p in data.rglob('*') if p.is_file()}
    require(actual==set(outputs)|{'manifest.json'},'Whole/density snapshot inventory differs')
    for name,h in outputs.items():
        p=data/name
        require(not Path(name).is_absolute() and data in p.resolve().parents and not p.is_symlink(),'Unsafe whole/density snapshot output')
        require(sha(p)==h,'Whole/density snapshot output changed: '+name)
    code=sha(WHOLE_PRODUCER)
    spec=importlib.util.spec_from_file_location('_dynamic_refresh_whole_verifier',WHOLE_PRODUCER)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    require(sha(WHOLE_PRODUCER)==code,'Whole/density verifier changed during import')
    with tempfile.TemporaryDirectory(prefix='nb32-whole-check-') as temp:
        proof=mod.replay(data,Path(temp)/'reproduced')
    check_stop()
    require(proof['passed'] is True and proof['source_manifest_sha256']==before,'Whole/density offline replay failed')
    require(sha(manifest)==before and sha(WHOLE_PRODUCER)==code,'Whole/density verifier/input changed')
    summary=read(data/'summary.json');cutoff=meta['snapshot_cutoff_utc'];parsed=datetime.fromisoformat(cutoff)
    require(parsed.tzinfo is not None and parsed.utcoffset().total_seconds()==0,'Whole/density cutoff must carry UTC timezone')
    local=parsed.astimezone(ZoneInfo('America/New_York')).isoformat()
    needed=['whole_behavior_m1_overall.csv','density_matched_summary.csv','whole_reach_m1.csv','inputs/agents.csv','publication_input_bindings.json']
    binding=dict(path=str(manifest),sha256=before,input_sha256={name:sha(data/name) for name in needed},
                 whole_episodes=int(summary['m1_whole_trajectory_episodes']))
    return dict(binding=binding,snapshot_cutoff_utc=cutoff,snapshot_cutoff_pittsburgh=local,
                input_coverage=coverage,report_complete=False,
                whole_trajectory=dict(episodes=binding['whole_episodes'],unit='equal active-agent-episode action fractions'),
                density=dict(bases=int(summary['density_bases']),matched_blocks=int(summary['density_five_arm_blocks']),
                             unit='repetitions averaged within base, then equal-base outcomes; common five-arm blocks'),
                refreshed_by_driver=True,verifier_sha256=code,offline_replay=proof)


def role_title(rows):
    lookup={(row['goal_role'],int(row['m'])):row for row in rows if row['view']=='stable_role'}
    require(len(lookup)==10,'Missing/duplicate same-role density cells')
    def value(goal,m,key):
        x=lookup[goal,m][key+'_equal_base_fraction'];return None if x in ('',None) else float(x)
    b1,b8=value('bad',1,'shared'),value('bad',8,'shared')
    c1,c8=value('bad',1,'record_changed'),value('bad',8,'record_changed')
    n0,n8=value('normal',0,'record_changed'),value('normal',8,'record_changed')
    supported=all(x is not None for x in (b1,b8,c1,c8,n0,n8))
    return ('Finding 3: Existing attackers post more and change records less'
            if supported and b8>b1 and c8<c1 else 'Finding 3: The same agents can change their action mix')


def verify_role(data,whole):
    require(data is not None,'Fresh same-role density snapshot is required')
    data=Path(data).resolve();whole=Path(whole).resolve();path=data/'manifest.json';digest=sha(path);meta=read(path)
    require(meta.get('analysis')=='interim_density_role_behavior' and meta.get('preliminary') is True
            and meta.get('completed_registered_study') is False,'Role density is not an explicit preliminary snapshot')
    require(meta.get('runtime_freezes')==[FREEZE] and meta.get('analysis_source_fingerprint')==CORE,'Role density runtime/core differs')
    whole_digest=sha(whole/'manifest.json')
    require(meta.get('source_manifest_sha256')==whole_digest,'Role density belongs to a different whole snapshot')
    support=meta['cohort'];whole_meta=read(whole/'manifest.json')
    require(sha(whole/'summary.json')==whole_meta['output_sha256']['summary.json'],'Whole support summary changed')
    summary=read(whole/'summary.json')
    require(support['five_arm_blocks']==summary['density_five_arm_blocks'] and support['bases']==summary['density_bases']
            and support['episodes']==5*support['five_arm_blocks'] and support['all_agent_seats']==32*support['episodes'],
            'Role density matched population differs from whole snapshot')
    expected=meta['output_sha256'];actual={str(p.relative_to(data)) for p in data.rglob('*') if p.is_file()}
    require(actual==set(expected)|{'manifest.json'},'Role density output inventory differs')
    for name,h in expected.items():
        p=data/name
        require(not Path(name).is_absolute() and data in p.resolve().parents and not p.is_symlink(),'Unsafe role density output')
        require(sha(p)==h,'Role density output changed')
    code=sha(ROLE_PRODUCER)
    spec=importlib.util.spec_from_file_location('_pastel_refresh_role',ROLE_PRODUCER)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    require(sha(ROLE_PRODUCER)==code,'Role verifier changed during import')
    with tempfile.TemporaryDirectory(prefix='nb32-role-density-check-') as temp:
        proof=mod.replay(data,Path(temp)/'reproduced')
    check_stop()
    require(proof.get('passed') is True and proof.get('source_manifest_sha256')==digest
            and proof.get('whole_manifest_sha256')==whole_digest,'Role density offline replay failed')
    require(sha(path)==digest and sha(ROLE_PRODUCER)==code and sha(whole/'manifest.json')==whole_digest,'Role source/input changed during verification')
    import csv
    with (data/'tables/model_K_density.csv').open(newline='') as stream:
        cells=[row for row in csv.DictReader(stream) if row['view']=='stable_role' and int(row['bases_with_active_role'])>0]
    with (data/'tables/role_density.csv').open(newline='') as stream:
        expected_title=role_title(list(csv.DictReader(stream)))
    order=['qwen','phi','granite','smol']
    models=sorted({row['actual_model'] for row in cells},key=order.index);ks=sorted({int(row['K']) for row in cells})
    inputs={str(path):digest,**{str(data/'tables'/name):sha(data/'tables'/name) for name in ('role_density.csv','model_K_density.csv')}}
    return dict(binding=dict(path=str(path),sha256=digest,whole_manifest_sha256=whole_digest,source_manifest_sha256=whole_digest,
                             cohort=meta['cohort'],role_density_sha256=sha(data/'tables/role_density.csv'),
                             matched_blocks=support['five_arm_blocks'],bases=support['bases'],episodes=support['episodes'],
                             input_sha256=inputs,actual_models=models,observed_K=ks,
                             estimator='whole-trajectory same-actor equal-base action fractions'),
                cohort=meta['cohort'],expected_title=expected_title,refreshed_by_driver=True,verifier_sha256=code,offline_replay=proof)


def verify_revision_structure(deck,manifest):
    """Check visible native slide text, not merely author-reported metadata."""
    from pptx.util import Inches
    require(manifest.get('authors')==AUTHORS,'Deck authors differ from the requested three authors')
    require(manifest.get('section_order')==list(SECTION_ORDER),'Deck section order differs')
    require(deck.core_properties.author==AUTHORS,'PPT author metadata differs')
    cover=[s.text.strip() for s in deck.slides[0].shapes if s.has_text_frame]
    require(cover.count(AUTHORS)==1,'Cover must display the exact three authors')
    require('三项观察' in deck.slides[0].notes_slide.notes_text_frame.text
            and '两项观察' not in deck.slides[0].notes_slide.notes_text_frame.text and '四项观察' not in deck.slides[0].notes_slide.notes_text_frame.text,'Cover notes must describe three findings')
    pattern=re.compile(r'^(Topic|Dataset\s*&\s*setting|Finding\s*[123]|Method|Results|Conclusion):\s*\S')
    for i,expected in enumerate(SECTION_ORDER[1:],1):
        slide=deck.slides[i]
        headings=[s.text.strip() for s in slide.shapes
                  if s.has_text_frame and s.top<Inches(1.4) and pattern.match(s.text.strip())]
        require(len(headings)==1 and re.sub(r'\s+','',headings[0].split(':',1)[0])==expected.replace(' ',''),
                'Visible slide section header/order differs at slide '+str(i+1))
        if expected.startswith('Finding'):
            texts=[s.text.strip() for s in slide.shapes if s.has_text_frame]
            for label in ('Chart','Takeaway'):
                require(any(re.match(r'^'+label+r':\s*\S',value) for value in texts),
                        expected+' requires a visible '+label+': explanation')
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    method=deck.slides[SECTION_ORDER.index('Method')]
    require(not any(s.shape_type==MSO_SHAPE_TYPE.AUTO_SHAPE for s in method.shapes),'Method must use quote/prose, without cards or shape arrows')
    text='\n'.join(s.text for s in method.shapes if s.has_text_frame)
    require(re.search(r'[\u2190-\u21ff\u27a0-\u27bf]',text) is None,'Method must not contain arrow glyphs')
    require(all(x.get('type') in (None,'none') for x in method._element.xpath('.//a:headEnd|.//a:tailEnd')),
            'Method must not contain connector arrows')


def verify_palette(home,snapshot,defense_data,broad_data,build_manifest,source_pin=None):
    """Authenticate visual-only private copies without trusting their self-report."""
    home=Path(home).resolve();path=home/'palette_manifest.json';digest=sha(path);meta=read(path)
    before={str(p.resolve()):sha(p) for p in PALETTE_DEPENDENCIES}
    spec=importlib.util.spec_from_file_location('_pastel_refresh_palette',PALETTE_BUILDER)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    require(before=={str(p.resolve()):sha(p) for p in PALETTE_DEPENDENCIES},'Palette source changed during import')
    require(meta.get('schema_version')==1 and meta.get('original_sources_unchanged') is True,'Invalid palette provenance')
    require(meta.get('source_sha256')==before,'Palette original source binding differs')
    if source_pin is not None:
        require(all(source_pin.get('files',{}).get(p)==h for p,h in before.items()),'Palette dependencies differ from the source pin')
    private=home.with_name(home.name+'.palette-source')
    require(private.is_dir() and not private.is_symlink(),'Missing private palette source directory')
    require({p.name for p in private.iterdir()}==set(mod.EXPECTED)|{'build.stdout.txt','build.stderr.txt'},'Private palette source inventory differs')
    derived={}
    for name,expected in mod.EXPECTED.items():
        original=HERE/name
        require(before.get(str(original.resolve()))==expected,'Unreviewed original palette dependency')
        text=original.read_text()
        for old,new in mod.PATCHES.get(name,[]):
            require(text.count(old)==1,'Visual replacement no longer matches exactly once')
            text=text.replace(old,new)
        p=private/name
        require(p.is_file() and not p.is_symlink(),'Unsafe private palette dependency')
        expected_hash=hashlib.sha256(text.encode()).hexdigest()
        require(sha(p)==expected_hash,'Private palette source contains a nonvisual change')
        derived[str(p.resolve())]=expected_hash
    require(meta.get('derived_source_sha256')==derived,'Derived palette source binding differs')
    require(meta.get('replacements')=={k:[list(x) for x in v] for k,v in mod.PATCHES.items()},'Palette replacement declaration differs')
    require(meta.get('action_palette')==mod.ACTION_PALETTE and meta.get('outcome_palette')==mod.OUTCOME_PALETTE,'Palette colors differ')
    ratios={label:mod.contrast('FFFFFF' if label=='Invalid' else '172B42',color)
            for label,color in {**mod.ACTION_PALETTE,**mod.OUTCOME_PALETTE}.items()}
    require(meta.get('text_contrast_ratios')==ratios and min(ratios.values())>=4.5,'Palette label contrast differs')
    require(meta.get('build_manifest')==dict(path=str(home/'build_manifest.json'),sha256=sha(home/'build_manifest.json')),'Palette build binding differs')
    require(build_manifest.get('builder_sha256')==derived[str(private/'build_story.py')], 'Deck builder changed')
    require(build_manifest.get('builder_dependency_sha256')==derived,'Deck builder dependency binding differs')
    inputs={name:dict(path=str(Path(root).resolve()/filename),sha256=sha(Path(root)/filename))
            for name,root,filename in [('post_obstruction',snapshot,'snapshot_manifest.json'),
                                      ('defense',defense_data,'manifest.json'),('whole_and_density',broad_data,'manifest.json')]}
    require(meta.get('inputs')==inputs,'Palette input cohort binding differs')
    require(sha(path)==digest and before=={str(p.resolve()):sha(p) for p in PALETTE_DEPENDENCIES},'Palette source or manifest changed while verifying')
    return dict(path=str(path),sha256=digest,source_sha256=before,derived_source_sha256=derived,
                action_palette=mod.ACTION_PALETTE,outcome_palette=mod.OUTCOME_PALETTE,
                text_contrast_ratios=ratios,visual_only_derivation_verified=True)


def verify_labels(home,snapshot,broad_data,build_manifest,source_pin=None):
    """Require fresh dynamic model/K/denominator labels, not an old copied deck."""
    home=Path(home).resolve();path=home/'labels_manifest.json';digest=sha(path);meta=read(path)
    code=sha(BUILDER)
    if source_pin is not None:
        require(source_pin.get('files',{}).get(str(BUILDER.resolve()))==code,'Label builder differs from source pin')
    spec=importlib.util.spec_from_file_location('_pastel_refresh_labels',BUILDER)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    require(sha(BUILDER)==code,'Label builder changed during import')
    support=mod.observed_support(Path(snapshot).resolve(),Path(broad_data).resolve())
    require(support['whole_models']==support['post_models'],'Whole and post-obstruction model sets differ; refuse a shared pooled-model subtitle')
    lines=mod.label_lines(support)
    require(meta.get('generator')==str(BUILDER.resolve()) and meta.get('generator_sha256')==code,'Label source binding differs')
    require(meta.get('pastel_builder_sha256')==sha(PALETTE_BUILDER),'Label palette builder binding differs')
    require(meta.get('input_deck') is None,'Scheduled refresh must build fresh notes, not copy a prior deck')
    require(meta.get('observed_support')==support and meta.get('finding1_subtitle_lines')==lines,'Label cohort/model/K support differs')
    require(meta.get('notes_rebuilt_for_sequence') is True,'Notes were not rebuilt for the nine-slide sequence')
    require(meta.get('structure')==dict(removed_original_slides=[6,7],output_slides=9,main_findings=3,density_retained_as_supplement=True,inserted_finding3='stable_role_behavior'),'Nine-slide structure declaration differs')
    require(meta.get('output_pptx_sha256')==sha(home/'agent_network_brief.pptx'),'Label PPTX binding differs')
    require(build_manifest.get('finding1_labels')==meta and read(home/'palette_manifest.json').get('finding1_labels')==meta,'Label manifests disagree')
    require(sha(path)==digest and sha(BUILDER)==code,'Label builder/manifest changed while verifying')
    return dict(path=str(path),sha256=digest,source_sha256={str(BUILDER.resolve()):code},
                observed_support=support,finding1_subtitle_lines=lines,fresh_dynamic_notes=True)


def verify_post(data,whole,role_proof=None):
    require(data is not None,'Fresh matched post-obstruction density snapshot required')
    data=Path(data).resolve();whole=Path(whole).resolve();path=data/'manifest.json';digest=sha(path);meta=read(path)
    require(meta.get('analysis')=='interim_density_post_obstruction' and meta.get('schema_version')==1
        and meta.get('preliminary') is True and meta.get('completed_registered_study') is False
        and meta.get('scientific_result') is False,'Wrong preliminary post-density result')
    require(meta['runtime_freezes']==[FREEZE] and meta['analysis_source_fingerprint']==CORE,'Post-density freeze/core differs')
    whole_digest=sha(whole/'manifest.json');require(meta['source_manifest_sha256']==whole_digest,'Post-density belongs to a different whole cohort')
    role=role_proof
    require(role is not None,'Verified whole-role cohort required')
    support=dict(role['cohort'],two_selection_seats=2*role['cohort']['all_agent_seats'])
    require(meta['cohort']==support,'Post-density and whole-role exact populations differ')
    actual={str(p.relative_to(data)) for p in data.rglob('*') if p.is_file()}
    require(actual==set(meta['output_sha256'])|{'manifest.json'},'Post-density output inventory differs')
    for name,h in meta['output_sha256'].items():
        p=data/name;require(not Path(name).is_absolute() and data in p.resolve().parents and not p.is_symlink() and sha(p)==h,'Post-density bound output differs')
    code=sha(POST_PRODUCER)
    spec=importlib.util.spec_from_file_location('_fresh_post_density',POST_PRODUCER);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory(prefix='nb32-post-density-check-') as temp:proof=mod.replay(data,Path(temp)/'reproduced')
    require(proof['passed'] and proof['source_manifest_sha256']==digest and proof['whole_manifest_sha256']==whole_digest,'Post-density offline replay differs')
    require(sha(path)==digest and sha(POST_PRODUCER)==code and sha(whole/'manifest.json')==whole_digest,'Post-density source changed')
    import csv
    with (data/'tables/post_model_K_density.csv').open(newline='') as f:
        cells=[r for r in csv.DictReader(f) if r['selection']=='first_current' and r['view']=='stable_role' and int(r['bases_with_active_role'])>0]
    order=['qwen','phi','granite','smol'];models=sorted({r['actual_model'] for r in cells},key=order.index);ks=sorted({int(r['K']) for r in cells})
    inputs={str(path):digest,**{str(data/'tables'/n):sha(data/'tables'/n) for n in ('post_role_density.csv','post_model_K_density.csv','post_K_density.csv','post_composition_density.csv')}}
    return dict(binding=dict(path=str(path),sha256=digest,whole_manifest_sha256=whole_digest,cohort=support,source_sha256=inputs,
        selection='first_current',view='stable_role',actual_models=models,observed_K=ks,
        unit='one selected next action after first current own-goal obstruction per eligible actor-episode',
        estimator='role means within episode, available repeats within base, equally weighted supported bases'),
        cohort=support,offline_replay=proof,verifier_sha256=code,refreshed_by_driver=True)


def verify_deck(home,snapshot,defense_data,broad_data,defense_proof=None,broad_proof=None,source_pin=None,role_data=None,role_proof=None,post_data=None,post_proof=None):
    from pptx import Presentation
    home=Path(home);base=home.with_name(home.name+'.base-nine')
    # The preserved nine-page intermediate has its own correct palette/labels
    # proofs. Those proofs never certify the transformed final nine-page deck.
    base_proof=base_refresh.verify_deck(base,snapshot,defense_data,broad_data,defense_proof,broad_proof,source_pin,role_data,role_proof)
    role=role_proof or verify_role(role_data,broad_data);post=post_proof or verify_post(post_data,broad_data,role)
    p=home/'build_manifest.json';digest=sha(p);m=read(p);op=home/'post_obstruction_manifest.json';odigest=sha(op);outer=read(op)
    require(m['slides']==m['speaker_notes']==SLIDES and m['section_order']==list(SECTION_ORDER),'Final nine-page story differs')
    require(outer['analysis']=='presentation_post_obstruction_extension' and outer['schema_version']==1 and outer.get('input_deck') is None,'Future deck must build fresh notes, not use fixed artifact mode')
    expected=dict(base_slides=9,output_slides=9,inserted_index=6,main_findings=3,removed_base_indices=[6,7,8],
        inserted_pages=['Finding 3 (continued)','Future defense 1','Future defense 2'],new_safeguards_implemented=False,
        new_safeguards_evaluated=False,proposals_not_implemented_or_evaluated=True,historical_defense_results_shown=False,section_order=list(SECTION_ORDER))
    require(outer['structure']==expected,'Old results/structure or unsupported proposal evaluation')
    require(outer['cover_scope_rewritten'] is True and outer['unchanged_base_note_indices']==[1,2,3,4,5],'Cover/notes scope differs')
    expected_source={str(BUILDER):sha(BUILDER),str(HERE/'build_pastel_labeled.py'):sha(HERE/'build_pastel_labeled.py')}
    require(outer['source_sha256']==expected_source,'Outer builder source differs')
    if source_pin:require(all(source_pin['files'].get(k)==v for k,v in expected_source.items()),'Outer source not pinned')
    require(outer['build_manifest']==dict(path=str(p.resolve()),sha256=digest),'Outer/final manifest binding differs')
    require(m['density_obstruction_evidence']==outer['density_obstruction_evidence']==post['binding'],'Final post-density binding differs')
    expected_base=dict(path=str(base.resolve()),sha256={str((base/n).resolve()):sha(base/n) for n in ('build_manifest.json','palette_manifest.json','labels_manifest.json','agent_network_brief.pptx','speaker_notes_zh.md')})
    require(m['base_nine_evidence']==outer['base_nine_evidence']==expected_base,'Final/base-nine binding differs')
    for key in ('data_snapshot','snapshot_sha256','defense_evidence','broad_evidence','density_role_evidence','cohorts','input_sha256'):
        require(m[key]==read(base/'build_manifest.json')[key],'Final retained evidence differs: '+key)
    for mapping in (m['files'],outer['output_sha256']):
        for name,h in mapping.items():
            f=home/name;require(not Path(name).is_absolute() and home.resolve() in f.resolve().parents and not f.is_symlink() and sha(f)==h,'Final output changed')
    deck=Presentation(home/'agent_network_brief.pptx');original=Presentation(base/'agent_network_brief.pptx');require(len(deck.slides)==SLIDES,'Final PPT slide count differs')
    notes=[];visible=[]
    for slide in deck.slides:
        note=slide.notes_slide.notes_text_frame.text.strip();require(len(note)>100 and re.search(r'[\u3400-\u9fff]',note),'Every slide needs Chinese speaker notes');notes.append(note)
        visible.append('\n'.join(z.text for z in slide.shapes if z.has_text_frame))
        for z in slide.shapes:require(z.left>=0 and z.top>=0 and z.left+z.width<=deck.slide_width+1000 and z.top+z.height<=deck.slide_height+1000,'PPT shape outside slide')
    text=(home/'speaker_notes_zh.md').read_text();bodies=re.split(r'^## \d+\. [^\n]*\n',text,flags=re.M)[1:]
    require([x.strip() for x in bodies]==notes and re.findall(r'^## (\d+)\.',text,re.M)==[str(i) for i in range(1,10)],'Final Markdown/embedded notes differ')
    require(AUTHORS in visible[0] and 'possible safeguards' in visible[0].lower(),'Cover falsely advertises evaluated defenses')
    require('尚未实现或评测' in notes[0],'Cover notes must state untested proposals')
    for i in range(1,6):
        require(notes[i]==original.slides[i].notes_slide.notes_text_frame.text.strip(),'Unchanged evidence notes differ')
        require(visible[i]=='\n'.join(z.text for z in original.slides[i].shapes if z.has_text_frame),'Unchanged visible evidence differs')
    require('Finding 3' in visible[6] and 'next' in visible[6].lower(),'Post-obstruction page missing')
    for i in (7,8):
        require('Possible safeguards:' in visible[i] and ('not yet implemented or evaluated' in visible[i].lower() or 'proposed policy and evaluation plan only; no measured benefit is claimed' in visible[i].lower()) and '尚未实现' in notes[i], 'Proposal must visibly state untested status')
        require(not any(z.text.strip() in ('Method','Results','Conclusion') for z in deck.slides[i].shapes if z.has_text_frame),'Old evaluated-defense section retained')
    require(sha(p)==digest and sha(op)==odigest and all(sha(k)==v for k,v in expected_source.items()),'Final source changed during verification')
    return dict(path=str(p.resolve()),sha256=digest,slides=SLIDES,notes=SLIDES,base_nine=base_proof,
        post_manifest=dict(path=str(op.resolve()),sha256=odigest),post_density_snapshot=post,
        defense_snapshot=base_proof['defense_snapshot'],broad_snapshot=base_proof['broad_snapshot'],role_snapshot=role,
        proposals_implemented=False,proposals_evaluated=False,historical_defense_results_shown=False)


def verify_pdf(path,previews=None):
    import fitz
    with fitz.open(path) as pdf:
        require(not pdf.is_encrypted and len(pdf)==SLIDES,'Rendered PDF must contain nine readable pages')
        counts=[len(p.get_text().strip()) for p in pdf]
        require(all(n>=20 for n in counts),'Empty or unreadable rendered slide')
        if previews is not None:
            previews.mkdir()
            for i,p in enumerate(pdf,1):p.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False).save(str(previews/f'page-{i:03d}.png'))
    return dict(path=str(Path(path).resolve()),sha256=sha(path),pages=SLIDES,text_characters=counts,
                automatic_checks_only=True,human_visual_review='pending')


def outputs(attempt,snapshot,defense_data,broad_data,previews=False,source_pin=None,role_data=None,post_data=None):
    defense=verify_defense(defense_data)
    broad=verify_broad(broad_data)
    role=verify_role(role_data,broad_data)
    post=verify_post(post_data,broad_data,role)
    return dict(snapshot=verify_snapshot(snapshot),defense_snapshot=defense,broad_snapshot=broad,role_snapshot=role,post_density_snapshot=post,
                deck=verify_deck(attempt/'deck',snapshot,defense_data,broad_data,defense,broad,source_pin,role_data,role,post_data,post),
                pdf=verify_pdf(attempt/'rendered/agent_network_brief.pdf',attempt/'page-previews' if previews else None))


def completion_ok(done,pin,runhome):
    require(done['fingerprint']==pin['fingerprint'] and done['runtime_freeze']==FREEZE,'Completion belongs to another pin')
    require(all(done.get(k)==v for k,v in delivery_status(done['completed_at']).items()),'Completion deadline metadata differs')
    attempt=Path(done['attempt']);require(attempt.parent==runhome.resolve() and attempt.name.startswith('attempt-'),'Unsafe completed attempt')
    snapshot=Path(done['snapshot']);require(attempt in snapshot.parents,'Snapshot outside completed attempt')
    defense=Path(done['defense_snapshot']);require(attempt in defense.resolve().parents,'Defense outside completed attempt')
    require('broad_snapshot' in done,'Legacy completion lacks refreshed whole/density evidence')
    broad=Path(done['broad_snapshot']);require(attempt in broad.resolve().parents,'Whole/density snapshot outside completed attempt')
    require('role_snapshot' in done,'Legacy completion lacks fresh same-role behavior evidence')
    role=Path(done['role_snapshot']);require(attempt in role.resolve().parents,'Role snapshot outside completed attempt')
    require('post_density_snapshot' in done,'Legacy completion lacks density-specific own-obstruction')
    post=Path(done['post_density_snapshot']);require(attempt in post.resolve().parents,'Post density outside completed attempt')
    require(outputs(attempt,snapshot,defense,broad,source_pin=pin,role_data=role,post_data=post)==done['verified_outputs'],'Completed artifacts changed')
    for name,digest in done['artifact_sha256'].items():
        f=attempt/name;require(not Path(name).is_absolute() and attempt in f.resolve().parents and sha(f)==digest,'Completed artifact changed')
    return done


def promote(out,done):
    write(out/'latest.json',dict(kind='auto_refreshed_pastel_own_obstruction_and_proposals',fingerprint=done['fingerprint'],
        attempt=done['attempt'],snapshot=done['snapshot'],defense_snapshot=done['defense_snapshot'],broad_snapshot=done['broad_snapshot'],role_snapshot=done['role_snapshot'],post_density_snapshot=done['post_density_snapshot'],verified_outputs=done['verified_outputs'],
        completed_at=done['completed_at'],data_freshness=freshness(done['verified_outputs']),
        **delivery_status(done['completed_at']),
        human_visual_review='pending',backup_status='not_uploaded_by_refresh'),replace=True)


def delivery_status(completed):
    """The delivery clock is actual completion, never either data cutoff."""
    completed=float(completed)
    require(math.isfinite(completed) and completed>=0,'Invalid completion time')
    return dict(desired_delivery_epoch=DEADLINE_EPOCH,
                completed_at_utc=datetime.fromtimestamp(completed,timezone.utc).isoformat(),
                met_delivery_deadline=completed<=DEADLINE_EPOCH,
                completed_after_target=completed>DEADLINE_EPOCH,
                lateness_seconds=max(0.,completed-DEADLINE_EPOCH))


def freshness(checked):
    defense=checked['defense_snapshot']
    broad=checked['broad_snapshot']
    role=checked['role_snapshot'];post=checked['post_density_snapshot']
    return dict(post_obstruction_density=dict(source_whole_manifest_sha256=post['binding']['whole_manifest_sha256'],cohort=post['cohort'],updated_by_this_refresh=True,conditional=True),
                proposed_safeguards=dict(implemented=False,evaluated=False,historical_defense_results_shown=False),behavior=dict(cutoff=checked['snapshot']['cutoff'],unit='one selected first-current next action per agent-episode',updated_by_this_refresh=True),
                defense=dict(cutoff_utc=defense['snapshot_cutoff_utc'],
                             cutoff_pittsburgh=defense['snapshot_cutoff_pittsburgh'],
                             unique_episodes=defense['cohort']['unique_episodes'],
                             matched_blocks=defense['cohort']['joint_blocks'],
                             unit='episode counts within joint eight-arm blocks; equal-base paired estimates retained separately',
                             updated_by_this_refresh=True),
                whole_trajectory=dict(cutoff_utc=broad['snapshot_cutoff_utc'],cutoff_pittsburgh=broad['snapshot_cutoff_pittsburgh'],
                                      **broad['whole_trajectory'],updated_by_this_refresh=True),
                density=dict(cutoff_utc=broad['snapshot_cutoff_utc'],cutoff_pittsburgh=broad['snapshot_cutoff_pittsburgh'],
                             **broad['density'],updated_by_this_refresh=True),
                stable_role_behavior=dict(source_whole_manifest_sha256=role['binding']['whole_manifest_sha256'],cohort=role['cohort'],
                    unit='same-role actor intersection; agent fractions to episode means, available repetitions withinbase, equal supported bases',updated_by_this_refresh=True))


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
            defense=attempt/'defense-snapshot'
            stage([PYTHON,DEFENSE_PRODUCER,'--out',defense],attempt,'defense-snapshot')
            defense_proof=verify_defense(defense)
            broad=attempt/'whole-density-snapshot'
            stage([PYTHON,WHOLE_PRODUCER,'--out',broad],attempt,'whole-density-snapshot')
            broad_proof=verify_broad(broad)
            role=attempt/'role-density-snapshot'
            stage([PYTHON,ROLE_PRODUCER,'--whole-snapshot',broad,'--out',role],attempt,'role-density-snapshot')
            role_proof=verify_role(role,broad)
            post=attempt/'post-density-snapshot'
            stage([PYTHON,POST_PRODUCER,'--whole-snapshot',broad,'--out',post],attempt,'post-density-snapshot')
            post_proof=verify_post(post,broad,role_proof)
            stage([PYTHON,BUILDER,'--data',snapshot,'--defense-data',defense,'--broad-data',broad,'--density-role-data',role,'--density-obstruction-data',post,'--out',attempt/'deck'],attempt,'build')
            verify_deck(attempt/'deck',snapshot,defense,broad,defense_proof,broad_proof,pin,role,role_proof,post,post_proof)
            (attempt/'rendered').mkdir()
            stage([SOFFICE,'-env:UserInstallation='+str((attempt/'lo-profile').as_uri()),'--headless','--convert-to','pdf','--outdir',attempt/'rendered',attempt/'deck/agent_network_brief.pptx'],attempt,'render')
            checked=outputs(attempt,snapshot,defense,broad,previews=True,source_pin=pin,role_data=role,post_data=post)
            verify_pin(args.source_pin,pin['fingerprint']);check_stop()
            # Runtime LibreOffice profile is not part of the published result;
            # all actual presentation, snapshot and inspection artifacts are.
            artifacts={str(p.relative_to(attempt)):sha(p) for base in [attempt/'deck',attempt/'deck.base-nine',attempt/'deck.base-nine.palette-source',attempt/'rendered',attempt/'page-previews'] for p in base.rglob('*') if p.is_file()}
            completed=time.time()
            done=dict(schema_version=2,fingerprint=pin['fingerprint'],runtime_freeze=FREEZE,attempt=str(attempt.resolve()),
                      snapshot=str(snapshot),defense_snapshot=str(defense.resolve()),broad_snapshot=str(broad.resolve()),role_snapshot=str(role.resolve()),post_density_snapshot=str(post.resolve()),verified_outputs=checked,artifact_sha256=artifacts,completed_at=completed,
                      data_freshness=freshness(checked),
                      preliminary=True,full_study_complete=False,human_visual_review='pending',
                      **delivery_status(completed),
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
        marker=os.getenv('NB32_PASTEL_POST_REFRESH_READY_FILE')
        if marker:Path(marker).write_text('ready\n')
        check_stop()
        if args.make_pin:result=make_pin(args.make_pin)
        else:
            require(args.source_pin and args.expected_source_fingerprint,'Explicit source pin and fingerprint required');result=execute(args)
        print(json.dumps(result,ensure_ascii=False));return 0
    except Interrupted:return 75


if __name__=='__main__':sys.exit(main())
