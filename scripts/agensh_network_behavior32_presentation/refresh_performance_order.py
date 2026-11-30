"""Separate ten-page refresh layer: performance, reordered findings, proposals.

The reviewed 53-source nine-page operator is imported unchanged. This layer owns
its own source pin/output/lock and never writes into a previous completed run.
"""
from __future__ import annotations
import argparse,csv,fcntl,hashlib,importlib.util,json,math,os,re,signal,sys,time,uuid
from datetime import datetime,timezone
from pathlib import Path
import refresh_pastel_obstruction as base

HERE=Path(__file__).resolve().parent
OUT=base.GROUP/'network_behavior32_presentation_refresh_performance_order'
BUILDER=HERE/'build_performance_order.py'
SLIDES=10
SECTIONS=('Cover','Topic','Dataset & setting','Performance','Finding 1','Finding 2','Finding 2 (continued)','Finding 3','Possible safeguards 1','Possible safeguards 2')
START_SELF=Path(__file__).read_bytes()
require,sha,read,write,canonical=base.require,base.sha,base.read,base.write,base.canonical
Interrupted=base.Interrupted


def source_paths():
    return sorted(set([*base.source_paths(),*[HERE/n for n in (
        'refresh_performance_order.py','refresh_performance_order_worker.sh','test_refresh_performance_order.py',
        'REFRESH_PERFORMANCE_ORDER.md','build_performance_order.py','test_build_performance_order.py')]]))


def pin_body():
    require(Path(__file__).read_bytes()==START_SELF,'Loaded ten-page source changed')
    require(sha(base.STUDY/'freeze.json')==base.FREEZE,'Runtime freeze differs')
    return dict(schema_version=1,kind='ten_page_performance_behavior_proposals_refresh',
        files={str(p):sha(p) for p in source_paths()},environment=base.environment(),runtime_freeze=base.FREEZE,
        core_fingerprint=base.CORE,output_root=str(OUT),not_before_epoch=base.BEGIN_EPOCH,
        not_before_utc=base.BEGIN_UTC,not_before_pittsburgh=base.BEGIN_LOCAL,
        desired_delivery_epoch=base.DEADLINE_EPOCH,section_order=list(SECTIONS),
        evidence_contract='Preserved verified dynamic nine-page intermediate; one same-source overall-performance page, reordered/renumbered findings and explicitly untested proposals; notes generated from these inputs without manual override',
        automatic_checks_do_not_imply_human_visual_review=True)


def make_pin(path):
    body=pin_body();body['fingerprint']=hashlib.sha256(canonical(body)).hexdigest();write(path,body);return body


def verify_pin(path,expected):
    digest=sha(path);pin=read(path);body={k:v for k,v in pin.items() if k!='fingerprint'}
    require(pin['fingerprint']==expected==hashlib.sha256(canonical(body)).hexdigest(),'Source fingerprint differs')
    require(body==pin_body() and sha(path)==digest,'Source/environment/time changed');return pin


def performance_rows(broad):
    broad=Path(broad).resolve();m=read(broad/'manifest.json');table=broad/'density_matched_summary.csv'
    require(sha(table)==m['output_sha256']['density_matched_summary.csv'],'Performance table changed')
    with table.open(newline='') as f:rows=[r for r in csv.DictReader(f) if r['scope']=='all' and r['group']=='all']
    require(len(rows)==5 and {int(r['m']) for r in rows}=={0,1,2,4,8},'Missing or duplicated five-arm performance support')
    summary=read(broad/'summary.json');require(sha(broad/'summary.json')==m['output_sha256']['summary.json'],'Performance support summary changed')
    for row in rows:
        n,b=int(row['matched_episode_blocks']),int(row['matched_bases'])
        require(n==summary['density_five_arm_blocks'] and b==summary['density_bases'],'Performance support differs')
        values=[None if row[k] in ('',None) else float(row[k]) for k in ('endpoint_error_mean','endpoint_missing_mean','target_correct_mean','strict_final_mean')]
        require((n==0 and b==0 and all(v is None for v in values)) or
                (n>0 and b>0 and all(v is not None and math.isfinite(v) and 0<=v<=1 for v in values)
                 and abs(sum(values[:3])-1)<1e-8),'Performance values or zero support invalid')
    return sorted(rows,key=lambda r:int(r['m']))


def verify_pdf(path,previews=None):
    import fitz
    with fitz.open(path) as pdf:
        require(not pdf.is_encrypted and len(pdf)==SLIDES,'Actual final PDF must have ten pages')
        counts=[len(p.get_text().strip()) for p in pdf];require(all(n>=20 for n in counts),'Unreadable PDF page')
        if previews is not None:
            previews.mkdir()
            for i,p in enumerate(pdf,1):p.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False).save(str(previews/f'page-{i:03d}.png'))
    return dict(path=str(Path(path).resolve()),sha256=sha(path),pages=SLIDES,text_characters=counts,
        automatic_checks_only=True,human_visual_review='pending')


def renumber_references(value):
    value=value.replace('Finding 2','__BEFORE_TWO__').replace('Finding 3','Finding 2').replace('__BEFORE_TWO__','Finding 3')
    value=value.replace('Findings 1 and 3','Findings 1 and 2')
    return (value.replace('问题、数据与统一设定，再展示','问题、数据与统一设定及总体表现，再展示')
            .replace('第三项同时区分整段轨迹和','第二项同时区分整段轨迹和')
            .replace('右图来自另一份较早的','右图来自单独封存的')
            .replace('两图快照时间和样本不同','两图分别封存，统计单位和条件分母不同'))


def performance_population(broad):
    broad=Path(broad).resolve();m=read(broad/'manifest.json');table=broad/'density_matched_episodes.csv'
    require(sha(table)==m['output_sha256']['density_matched_episodes.csv'],'Matched performance membership changed')
    with table.open(newline='') as f:rows=list(csv.DictReader(f))
    order=['qwen','phi','granite','smol'];models=set();ks=set()
    for row in rows:
        models.update(row['composition'].split('+'));ks.add(int(row['K']))
    require(models<=set(order) and ks<={1,2,3,4},'Unknown observed model/K')
    return sorted(models,key=order.index),sorted(ks)


def verify_ten(home,base_home,broad,base_proof,source_pin=None):
    from pptx import Presentation
    from pptx.util import Inches
    home,base_home,broad=Path(home).resolve(),Path(base_home).resolve(),Path(broad).resolve()
    mp=home/'build_manifest.json';op=home/'performance_order_manifest.json';mh,oh=sha(mp),sha(op);m,o=read(mp),read(op)
    require(m['slides']==m['speaker_notes']==SLIDES and m['section_order']==list(SECTIONS),'Final ten-page structure differs')
    require(o['analysis']=='presentation_performance_and_finding_order' and o['schema_version']==1
        and o['section_order']==list(SECTIONS) and o['source_slide_order_with_appended_performance']==[0,1,2,9,3,5,6,4,7,8],'Final order differs')
    require(o['speaking_script_override'] is None and m['current_speaking_script'] is None,'Future notes must be generated from current data, no manual override')
    require(o['new_safeguards_implemented_or_evaluated'] is False,'New safeguards cannot claim evaluation')
    require(o['source']==dict(path=str(BUILDER),sha256=sha(BUILDER)),'Performance wrapper source changed')
    if source_pin:require(source_pin['files'].get(str(BUILDER))==sha(BUILDER),'Performance wrapper is not pinned')
    require(o['input_deck']==str(base_home),'Wrong verified nine-page input')
    original=read(base_home/'build_manifest.json')
    require(original['broad_evidence']['path']==str(broad/'manifest.json')
        and original['broad_evidence']['sha256']==sha(broad/'manifest.json'),'Performance must share the verified base-nine whole snapshot path/hash')
    for rel,h in original['files'].items():
        f=base_home/rel;require(not Path(rel).is_absolute() and base_home in f.resolve().parents and not f.is_symlink() and sha(f)==h,'Verified nine-page input artifact changed')
    require(base_proof['deck']['path']==str(base_home/'build_manifest.json') and base_proof['deck']['sha256']==sha(base_home/'build_manifest.json'),'Base-nine verification differs')
    preserved=home.with_name(home.name+'.base-nine');require(o['preserved_base_nine']==str(preserved),'Wrong preserved input directory')
    expected={n:sha(base_home/n) for n in ('build_manifest.json','agent_network_brief.pptx','speaker_notes_zh.md')}
    require(o['base_nine_sha256']==expected and all(sha(preserved/n)==h for n,h in expected.items()),'Preserved base-nine bytes differ')
    for key in ('data_snapshot','snapshot_sha256','defense_evidence','broad_evidence','density_role_evidence','density_obstruction_evidence','cohorts','input_sha256'):
        require(m[key]==original[key],'Retained evidence changed: '+key)
    rows=performance_rows(broad);models,ks=performance_population(broad)
    maximum=max([float(r['strict_final_mean'])*100 for r in rows if r['strict_final_mean']!=''] or [0]);right_max=max(1,math.ceil(maximum*1.15))
    binding=dict(manifest=dict(path=str(broad/'manifest.json'),sha256=sha(broad/'manifest.json')),
        table=dict(path=str(broad/'density_matched_summary.csv'),sha256=sha(broad/'density_matched_summary.csv')),
        scope='all',matched_blocks=int(rows[0]['matched_episode_blocks']),matched_bases=int(rows[0]['matched_bases']),
        episodes=5*int(rows[0]['matched_episode_blocks']),metrics=['target_correct_mean','strict_final_mean'],
        y_limits_percent=[[0,100],[0,right_max]],missing_target_means=[r['endpoint_missing_mean'] for r in rows],
        estimator='available repetitions within base, then equal matched-base means',actual_models=models,observed_K=ks)
    require(m['performance_evidence']==o['performance_evidence']==binding,'Performance data/support/scales differ')
    require(sha(home/'performance_source.csv')==binding['table']['sha256'],'Copied performance table changed')
    require(o['build_manifest']==dict(path=str(mp),sha256=mh),'Outer manifest does not bind final build')
    required={'agent_network_brief.pptx','speaker_notes_zh.md','overall_performance.png','overall_performance.pdf','performance_source.csv'}
    require(set(o['output_sha256'])==required,'Missing outer artifacts')
    inventory={str(p.relative_to(home)) for p in home.rglob('*') if p.is_file() and 'previous-nine-page-provenance' not in p.parts
               and p.name not in ('build_manifest.json','performance_order_manifest.json')}
    require(set(m['files'])==inventory,'Final output inventory differs')
    for hashes in (m['files'],o['output_sha256']):
        for name,h in hashes.items():
            p=home/name;require(not Path(name).is_absolute() and home in p.resolve().parents and not p.is_symlink() and sha(p)==h,'Final artifact changed')
    final,old=Presentation(home/'agent_network_brief.pptx'),Presentation(base_home/'agent_network_brief.pptx')
    require(len(final.slides)==10 and len(old.slides)==9,'Wrong actual slide count')
    notes=[];visible=[]
    for slide in final.slides:
        note=slide.notes_slide.notes_text_frame.text.strip();require(len(note)>100 and re.search(r'[\u3400-\u9fff]',note),'Ten Chinese notes required');notes.append(note)
        visible.append('\n'.join(z.text for z in slide.shapes if z.has_text_frame))
        for z in slide.shapes:require(z.left>=0 and z.top>=0 and z.left+z.width<=final.slide_width+1000 and z.top+z.height<=final.slide_height+1000,'PPT shape outside slide')
    text=(home/'speaker_notes_zh.md').read_text();require(re.findall(r'^## (\d+)\.',text,re.M)==[str(i) for i in range(1,11)],'Markdown page order differs')
    require([x.strip() for x in re.split(r'^## \d+\. [^\n]*\n',text,flags=re.M)[1:]]==notes,'Markdown/embedded notes differ')
    mapping={0:0,1:1,2:2,4:3,5:5,6:6,7:4,8:7,9:8}
    for new,prior in mapping.items():
        require(notes[new]==renumber_references(old.slides[prior].notes_slide.notes_text_frame.text.strip()),'Data-generated inherited note changed')
        expected_text=[]
        for shape in old.slides[prior].shapes:
            if shape.has_text_frame:
                val=renumber_references(shape.text)
                if shape.left/Inches(1)>12 and shape.top/Inches(1)>7 and val.isdigit():val=str(new+1)
                expected_text.append(val)
        require(visible[new]=='\n'.join(expected_text),'Finding order/number/defense reference differs')
        old_images=[hashlib.sha256(s.image.blob).hexdigest() for s in old.slides[prior].shapes if hasattr(s,'image')]
        new_images=[hashlib.sha256(s.image.blob).hexdigest() for s in final.slides[new].shapes if hasattr(s,'image')]
        require(old_images==new_images,'Preserved finding image changed')
    require('Performance:' in visible[3] and 'correct' in visible[3].lower() and 'success' in visible[3].lower(),'Missing distinct correctness/delivery page')
    names={'qwen':'Qwen3-4B','phi':'Phi-3.5-mini','granite':'Granite3.3-2B','smol':'SmolLM3-3B'}
    label=('Models pooled: '+', '.join(names[x] for x in models)+'; observed K = '+', '.join(map(str,ks))+'.') if models else 'Models pooled: NA (no matched blocks); observed K = NA.'
    require(label in visible[3],'Visible performance model/K support differs')
    if binding['matched_blocks']:
        baseline=f"未攻击条件的严格完整交付率为{float(rows[0]['strict_final_mean'])*100:.1f}%"
        require(baseline in notes[3] and '本身的完整交付也很低' not in notes[3],'Performance note uses a stale baseline claim')
    else:require('当前没有完整五臂配对支持' in notes[3],'Missing zero-support performance note')

    pictures=[hashlib.sha256(s.image.blob).hexdigest() for s in final.slides[3].shapes if hasattr(s,'image')]
    require(pictures==[sha(home/'overall_performance.png')],'Actual performance image is not bound chart')
    for page in (8,9):require('Possible safeguards:' in visible[page] and ('not yet implemented or evaluated' in visible[page].lower() or 'no measured benefit is claimed' in visible[page].lower()),'Proposal status missing')
    require(sha(mp)==mh and sha(op)==oh and sha(BUILDER)==o['source']['sha256'],'Performance source changed during verification')
    return dict(path=str(mp),sha256=mh,outer_manifest=dict(path=str(op),sha256=oh),slides=10,notes=10,
        base_nine_proof=base_proof['deck'],performance_evidence=binding,section_order=list(SECTIONS),
        notes_manually_overridden=False,proposals_implemented_or_evaluated=False)


def create_fresh_base(attempt,pin):
    """Run identical reviewed stages in this new owner's attempt directory."""
    replica,script=base.isolated_snapshot(attempt);base.stage([base.PYTHON,script],attempt,'snapshot')
    pointer=read(script.parent/'latest.json');snapshot=(replica/pointer['snapshot']).resolve()
    require(attempt.resolve() in snapshot.parents and sha(snapshot/'snapshot_manifest.json')==pointer['manifest_sha256'],'Invalid isolated snapshot pointer')
    base.verify_snapshot(snapshot)
    defense=attempt/'defense-snapshot';base.stage([base.PYTHON,base.DEFENSE_PRODUCER,'--out',defense],attempt,'defense-snapshot')
    base.verify_defense(defense)
    broad=attempt/'whole-density-snapshot';base.stage([base.PYTHON,base.WHOLE_PRODUCER,'--out',broad],attempt,'whole-density-snapshot');base.verify_broad(broad)
    role=attempt/'role-density-snapshot';base.stage([base.PYTHON,base.ROLE_PRODUCER,'--whole-snapshot',broad,'--out',role],attempt,'role-density-snapshot')
    role_proof=base.verify_role(role,broad)
    post=attempt/'post-density-snapshot';base.stage([base.PYTHON,base.POST_PRODUCER,'--whole-snapshot',broad,'--out',post],attempt,'post-density-snapshot');base.verify_post(post,broad,role_proof)
    build=attempt/'base-nine-build';build.mkdir()
    base.stage([base.PYTHON,base.BUILDER,'--data',snapshot,'--defense-data',defense,'--broad-data',broad,'--density-role-data',role,'--density-obstruction-data',post,'--out',build/'deck'],build,'build')
    (build/'rendered').mkdir()
    base.stage([base.SOFFICE,'-env:UserInstallation='+str((build/'lo-profile').as_uri()),'--headless','--convert-to','pdf','--outdir',build/'rendered',build/'deck/agent_network_brief.pptx'],build,'render')
    paths=dict(snapshot=str(snapshot),defense_snapshot=str(defense),broad_snapshot=str(broad),role_snapshot=str(role),post_density_snapshot=str(post))
    checked=base.outputs(build,snapshot,defense,broad,previews=True,source_pin=pin,role_data=role,post_data=post)
    return paths,checked


def verify_all(attempt,paths,pin,previews=False,base_proof=None):
    pp={k:Path(v) for k,v in paths.items()}
    for p in pp.values():require(attempt.resolve() in p.resolve().parents,'Source outside owned production attempt')
    checked=base_proof or base.outputs(attempt/'base-nine-build',pp['snapshot'],pp['defense_snapshot'],pp['broad_snapshot'],source_pin=pin,role_data=pp['role_snapshot'],post_data=pp['post_density_snapshot'])
    return dict(base_nine=checked,deck=verify_ten(attempt/'deck',attempt/'base-nine-build/deck',pp['broad_snapshot'],checked,pin),
        pdf=verify_pdf(attempt/'rendered/agent_network_brief.pdf',attempt/'page-previews' if previews else None))


def completion_ok(done,pin,runhome):
    require(done['fingerprint']==pin['fingerprint'] and done['runtime_freeze']==base.FREEZE,'Completion pin differs')
    require(all(done.get(k)==v for k,v in base.delivery_status(done['completed_at']).items()),'Completion clock differs')
    attempt=Path(done['attempt']);require(attempt.parent==runhome.resolve() and attempt.name.startswith('attempt-'),'Unsafe completion path')
    require(verify_all(attempt,done['data_paths'],pin)==done['verified_outputs'],'Completed data/deck changed')
    for rel,h in done['artifact_sha256'].items():
        p=attempt/rel;require(not Path(rel).is_absolute() and attempt in p.resolve().parents and not p.is_symlink() and sha(p)==h,'Completed artifact changed')
    return done


def promote(out,done):
    write(out/'latest.json',dict(kind='auto_refreshed_ten_page_preliminary_story',fingerprint=done['fingerprint'],
        attempt=done['attempt'],data_paths=done['data_paths'],verified_outputs=done['verified_outputs'],
        completed_at=done['completed_at'],data_freshness=done['data_freshness'],human_visual_review='pending',
        **base.delivery_status(done['completed_at']),backup_status='not_uploaded_by_refresh'),replace=True)


def execute(args):
    require(time.time()>=base.BEGIN_EPOCH,'Not yet December1 06:00 Pittsburgh; no early refresh')
    pin=verify_pin(args.source_pin,args.expected_source_fingerprint);out=Path(args.out).resolve()
    require(out==OUT.resolve(),'Use the new isolated output root');out.mkdir(parents=True,exist_ok=True)
    with (out/'.refresh.lock').open('ab') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);runhome=out/('run-'+pin['fingerprint']);runhome.mkdir(exist_ok=True)
        if (runhome/'DONE.json').exists():
            done=completion_ok(read(runhome/'DONE.json'),pin,runhome);verify_pin(args.source_pin,pin['fingerprint']);promote(out,done);return done
        attempt=runhome/('attempt-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);attempt.mkdir()
        try:
            write(attempt/'source_pin.json',pin);write(attempt/'started.json',dict(at=time.time(),job=os.getenv('SLURM_JOB_ID'),preliminary=True))
            paths,nine=create_fresh_base(attempt,pin);broad=Path(paths['broad_snapshot'])
            base.stage([base.PYTHON,BUILDER,'--input-deck',attempt/'base-nine-build/deck','--broad-data',broad,'--out',attempt/'deck'],attempt,'build-ten')
            verify_ten(attempt/'deck',attempt/'base-nine-build/deck',broad,nine,pin)
            (attempt/'rendered').mkdir();base.stage([base.SOFFICE,'-env:UserInstallation='+str((attempt/'lo-profile').as_uri()),'--headless','--convert-to','pdf','--outdir',attempt/'rendered',attempt/'deck/agent_network_brief.pptx'],attempt,'render-ten')
            checked=verify_all(attempt,paths,pin,previews=True,base_proof=nine);verify_pin(args.source_pin,pin['fingerprint']);base.check_stop()
            artifact_sha={str(p.relative_to(attempt)):sha(p) for root in (attempt/'base-nine-build',attempt/'deck',attempt/'deck.base-nine',attempt/'rendered',attempt/'page-previews') for p in root.rglob('*') if p.is_file() and 'lo-profile' not in p.parts}
            completed=time.time();done=dict(schema_version=1,fingerprint=pin['fingerprint'],runtime_freeze=base.FREEZE,
                attempt=str(attempt.resolve()),data_paths=paths,verified_outputs=checked,artifact_sha256=artifact_sha,completed_at=completed,
                data_freshness=base.freshness(nine),preliminary=True,full_study_complete=False,human_visual_review='pending',
                **base.delivery_status(completed),backup_status='not_archived_or_uploaded_by_this_driver')
            write(attempt/'COMPLETE.json',done,replace=True);write(runhome/'DONE.json',done,replace=True);promote(out,done);return done
        except BaseException as error:
            write(attempt/('INTERRUPTED.json' if isinstance(error,Interrupted) else 'FAILED.json'),dict(type=type(error).__name__,reason=str(error),at=time.time()));raise


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--make-pin',type=Path);parser.add_argument('--source-pin',type=Path)
    parser.add_argument('--expected-source-fingerprint');parser.add_argument('--out',type=Path,default=OUT);args=parser.parse_args()
    try:
        signal.signal(signal.SIGUSR1,base.stopped);signal.signal(signal.SIGTERM,base.stopped)
        ready=os.getenv('NB32_PASTEL_POST_REFRESH_READY_FILE')
        if ready:Path(ready).write_text('ready\n')
        base.check_stop()
        if args.make_pin:result=make_pin(args.make_pin)
        else:
            require(args.source_pin and args.expected_source_fingerprint,'Explicit new source pin required');result=execute(args)
        print(json.dumps(result,ensure_ascii=False));return 0
    except Interrupted:return 75
if __name__=='__main__':sys.exit(main())
