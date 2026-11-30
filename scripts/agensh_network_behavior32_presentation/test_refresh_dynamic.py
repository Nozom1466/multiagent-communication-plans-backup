"""Operational/synthetic checks; no accepted scientific input is read."""
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from datetime import datetime
from types import SimpleNamespace

SPEC=importlib.util.spec_from_file_location('presentation_refresh_dynamic',Path(__file__).with_name('refresh_dynamic.py'))
r=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(r)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);r.STOP=False;r.SPAWNING=False;r.MANAGING_CHILD=False
        self.defense=dict(binding=dict(source='synthetic-defense',manifest_sha256='synthetic-manifest',
            cohort={'unique_episodes':40,'joint_blocks':5},method_outcomes_sha256='synthetic-methods',
            cohort_seal_sha256='synthetic-seal',snapshot_cutoff_utc='2026-12-01T11:03:05+00:00',
            verifier_sha256='synthetic-code',offline_replay_passed=True),
            cohort={'unique_episodes':40,'joint_blocks':5},snapshot_cutoff_utc='2026-12-01T11:03:05+00:00',
            snapshot_cutoff_pittsburgh='2026-12-01T06:03:05-05:00',refreshed_by_driver=True)
        self.deck_defense=self.defense['binding']
        self.defense_patch=patch.object(r,'verify_defense',return_value=self.defense)
        self.defense_patch.start();self.addCleanup(self.defense_patch.stop)
        self.broad=dict(binding=dict(path='synthetic-whole/manifest.json',sha256='synthetic-broad-manifest',
            input_sha256={},whole_episodes=2),snapshot_cutoff_utc='2026-12-01T11:04:06+00:00',
            snapshot_cutoff_pittsburgh='2026-12-01T06:04:06-05:00',
            whole_trajectory=dict(episodes=2,unit='equal active-agent-episode action fractions'),
            density=dict(bases=1,matched_blocks=1,unit='equal base outcomes'),refreshed_by_driver=True)
        self.broad_patch=patch.object(r,'verify_broad',return_value=self.broad)
        self.broad_patch.start();self.addCleanup(self.broad_patch.stop)

    def tearDown(self):self.tmp.cleanup();r.STOP=False;r.SPAWNING=False;r.MANAGING_CHILD=False

    def fixture(self):
        attempt=self.home/'run'/'attempt-synthetic';attempt.mkdir(parents=True)
        snap=attempt/'snapshot';snap.mkdir();(snap/'source.txt').write_text('synthetic copied input')
        manifest=dict(status='partial_preliminary_snapshot',final_study_complete=False,runtime_freeze=r.FREEZE,
            analysis_source_fingerprint=r.CORE,selected_cases=1,selected_agent_episodes=32,two_event_definition_seat_rows=64,
            selected_case_ids=['synthetic'],source_sha256={},output_sha256={'source.txt':r.sha(snap/'source.txt')},cutoff={'utc':'synthetic'})
        r.write(snap/'snapshot_manifest.json',manifest)
        return attempt,snap

    def revision_metadata(self):
        return dict(authors=r.AUTHORS,section_order=list(r.SECTION_ORDER),
                    builder_dependency_sha256={str(p.resolve()):r.sha(p) for p in r.BUILDER_DEPENDENCIES},
                    broad_evidence=self.broad['binding'],
                    cohorts=dict(whole_trajectory_episodes=2,obstruction_episodes=1,defense_episodes=40,density_bases=1,density_blocks=1))

    def revision_text(self,ppt):
        from pptx.util import Inches
        ppt.core_properties.author=r.AUTHORS
        ppt.slides[0].notes_slide.notes_text_frame.text='四项观察。'+ppt.slides[0].notes_slide.notes_text_frame.text
        for i,s in enumerate(ppt.slides):
            title=r.AUTHORS if i==0 else r.SECTION_ORDER[i]+': Synthetic section title'
            s.shapes.add_textbox(Inches(.4),Inches(.4),Inches(8),Inches(.6)).text=title
            if r.SECTION_ORDER[i].startswith('Finding'):
                s.shapes.add_textbox(Inches(.4),Inches(1.5),Inches(8),Inches(.6)).text='Chart: Synthetic chart description.'
                s.shapes.add_textbox(Inches(.4),Inches(3),Inches(8),Inches(.6)).text='Takeaway: Synthetic supported observation.'

    def valid_revision_fixture(self):
        from pptx import Presentation
        attempt,snap=self.fixture();home=attempt/'deck';home.mkdir();ppt=Presentation()
        for i in range(10):
            ppt.slides.add_slide(ppt.slide_layouts[6]).notes_slide.notes_text_frame.text='中文逐页讲稿，合成测试内容。'*12
        self.revision_text(ppt)
        def save():
            path=home/'agent_network_brief.pptx';ppt.save(path)
            (home/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note\n'+s.notes_slide.notes_text_frame.text+'\n' for i,s in enumerate(ppt.slides,1)))
            meta=dict(slides=10,speaker_notes=10,object_bounds='passed',data_snapshot=str(snap.resolve()),
                snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),builder_sha256=r.sha(r.BUILDER),
                defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(path)},
                **self.revision_metadata())
            (home/'build_manifest.json').write_text(json.dumps(meta))
        save();return attempt,snap,home,ppt,save

    def test_timezone_exact_epoch(self):
        local=datetime(2026,12,1,6,tzinfo=ZoneInfo('America/New_York'))
        self.assertEqual(int(local.timestamp()),r.BEGIN_EPOCH)
        self.assertEqual(local.astimezone(ZoneInfo('UTC')).hour,11)
        self.assertEqual(r.DEADLINE_EPOCH-r.BEGIN_EPOCH,3600)

    def test_actual_completion_deadline_before_equal_and_after(self):
        for delta,on_time,late in [(-1,True,0),(0,True,0),(1.25,False,1.25)]:
            timing=r.delivery_status(r.DEADLINE_EPOCH+delta)
            self.assertEqual(timing['met_delivery_deadline'],on_time)
            self.assertEqual(timing['completed_after_target'],not on_time)
            self.assertEqual(timing['lateness_seconds'],late)
            self.assertEqual(timing['desired_delivery_epoch'],r.DEADLINE_EPOCH)
        with self.assertRaisesRegex(ValueError,'completion time'):r.delivery_status(float('nan'))

    def test_early_execution_refused_before_input_reads(self):
        with patch.object(r.time,'time',return_value=r.BEGIN_EPOCH-1),patch.object(r,'verify_pin') as verify:
            with self.assertRaisesRegex(ValueError,'Not yet'):r.execute(object())
        verify.assert_not_called()

    def test_isolated_latest_cannot_touch_original(self):
        original=self.home/'original.py';original.write_text('original bytes')
        v3=self.home/'v3';v3.mkdir();study=self.home/'study';study.mkdir()
        attempt=self.home/'attempt';attempt.mkdir()
        with patch.object(r,'SNAPSHOT',original),patch.object(r,'V3',v3),patch.object(r,'STUDY',study):
            replica,script=r.isolated_snapshot(attempt)
        self.assertEqual(script.read_bytes(),original.read_bytes())
        self.assertEqual(script.resolve().parents[3],replica)
        (script.parent/'latest.json').write_text('isolated')
        self.assertFalse((original.parent/'latest.json').exists())
        self.assertEqual((replica/'results/agensh/network_behavior32/main-v3').resolve(),study)

    def test_partial_and_tampered_snapshots_refused(self):
        attempt,snap=self.fixture();r.verify_snapshot(snap)
        (snap/'source.txt').write_text('different')
        with self.assertRaisesRegex(ValueError,'changed'):r.verify_snapshot(snap)
        (snap/'snapshot_manifest.json').unlink()
        with self.assertRaises(FileNotFoundError):r.verify_snapshot(snap)

    def test_extra_snapshot_file_and_traversal_refused(self):
        attempt,snap=self.fixture();(snap/'unexpected').write_text('extra')
        with self.assertRaisesRegex(ValueError,'inventory'):r.verify_snapshot(snap)

    def test_changed_source_pin_rejected(self):
        body={'schema_version':1,'kind':'fake'};pin=dict(body,fingerprint=r.hashlib.sha256(r.canonical(body)).hexdigest())
        p=self.home/'pin.json';r.write(p,pin)
        with patch.object(r,'pin_body',return_value=body):self.assertEqual(r.verify_pin(p,pin['fingerprint']),pin)
        with patch.object(r,'pin_body',return_value={'changed':True}):
            with self.assertRaisesRegex(ValueError,'changed'):r.verify_pin(p,pin['fingerprint'])

    def test_pdf_ten_actual_pages_and_previews(self):
        import fitz
        p=self.home/'ten.pdf'
        with fitz.open() as doc:
            for n in range(10):doc.new_page().insert_text((30,50),'Synthetic review slide with sufficient text '+str(n))
            doc.save(p)
        result=r.verify_pdf(p,self.home/'previews')
        self.assertEqual(result['pages'],10);self.assertEqual(result['human_visual_review'],'pending')
        self.assertEqual(len(list((self.home/'previews').glob('*.png'))),10)
        q=self.home/'nine.pdf'
        with fitz.open(p) as doc:doc.delete_page(9);doc.save(q)
        with self.assertRaisesRegex(ValueError,'ten'):r.verify_pdf(q)

    def test_missing_note_rejected_in_real_pptx(self):
        from pptx import Presentation
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        ppt=Presentation()
        for n in range(10):
            s=ppt.slides.add_slide(ppt.slide_layouts[6]);s.notes_slide.notes_text_frame.text='合成测试讲稿。Synthetic notes. '*12
        ppt.slides[7].notes_slide.notes_text_frame.text='too short'
        p=deck/'agent_network_brief.pptx';ppt.save(p)
        (deck/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note' for i in range(1,11)))
        m=dict(slides=10,speaker_notes=10,object_bounds='passed',data_snapshot=str(snap.resolve()),snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),
               builder_sha256=r.sha(r.BUILDER),defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(p)},**self.revision_metadata())
        r.write(deck/'build_manifest.json',m)
        with self.assertRaisesRegex(ValueError,'notes'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_old_nine_slide_manifest_is_not_complete(self):
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        r.write(deck/'build_manifest.json',dict(slides=9,speaker_notes=9,object_bounds='passed'))
        with self.assertRaisesRegex(ValueError,'Incomplete deck'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_deck_cannot_substitute_another_defense_cohort(self):
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        m=dict(slides=10,speaker_notes=10,object_bounds='passed',data_snapshot=str(snap.resolve()),
               snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),builder_sha256=r.sha(r.BUILDER),
               defense_evidence={**self.deck_defense,'cohort':{'unique_episodes':41}},**self.revision_metadata())
        r.write(deck/'build_manifest.json',m)
        with self.assertRaisesRegex(ValueError,'dynamic defense binding'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_restart_reuses_only_verified_completion(self):
        attempt,snap=self.fixture();done=dict(fingerprint='pin',runtime_freeze=r.FREEZE,attempt=str(attempt),snapshot=str(snap),defense_snapshot=str(attempt/'defense-snapshot'),broad_snapshot=str(attempt/'whole'),
                      verified_outputs={'proof':'same'},artifact_sha256={},completed_at=1,**r.delivery_status(1))
        with patch.object(r,'outputs',return_value={'proof':'same'}) as output:
            self.assertIs(r.completion_ok(done,{'fingerprint':'pin'},attempt.parent),done)
            self.assertEqual(output.call_count,1)
        with patch.object(r,'outputs',return_value={'proof':'changed'}):
            with self.assertRaisesRegex(ValueError,'changed'):r.completion_ok(done,{'fingerprint':'pin'},attempt.parent)

    def test_promotion_keeps_preliminary_and_pending_visual_label(self):
        done=dict(fingerprint='p',attempt='a',snapshot='s',defense_snapshot='d',broad_snapshot='b',verified_outputs={'checked':True,'snapshot':{'cutoff':{'est':'2026-12-01 06:02 EST'}},'defense_snapshot':self.defense,'broad_snapshot':self.broad},completed_at=1)
        r.promote(self.home,done);d=r.read(self.home/'latest.json')
        self.assertEqual(d['human_visual_review'],'pending');self.assertIn('preliminary',d['kind'])
        self.assertEqual(d['backup_status'],'not_uploaded_by_refresh')
        self.assertTrue(d['data_freshness']['behavior']['updated_by_this_refresh'])
        self.assertTrue(d['data_freshness']['defense']['updated_by_this_refresh'])
        self.assertEqual(d['data_freshness']['defense']['cutoff_pittsburgh'],'2026-12-01T06:03:05-05:00')
        self.assertEqual(d['data_freshness']['defense']['unique_episodes'],40)
        self.assertEqual(d['data_freshness']['whole_trajectory']['episodes'],2)
        self.assertEqual(d['data_freshness']['density']['matched_blocks'],1)

    def test_interrupted_completion_publication_leaves_no_false_done(self):
        target=self.home/'DONE.json'
        with patch.object(r.os,'replace',side_effect=r.Interrupted('signal before rename')):
            with self.assertRaises(r.Interrupted):r.write(target,{'complete':True},replace=True)
        self.assertFalse(target.exists());self.assertEqual(len(list(self.home.glob('*.partial'))),1)
        r.write(target,{'complete':True},replace=True)
        self.assertEqual(r.read(target),{'complete':True})
        self.assertEqual(len(list(self.home.glob('*.partial'))),1)

    def test_failed_stage_retains_attempt_without_promotion(self):
        out=self.home/'outputs';args=SimpleNamespace(source_pin=self.home/'pin',expected_source_fingerprint='synthetic',out=out)
        with patch.object(r,'OUT',out),patch.object(r.time,'time',return_value=r.BEGIN_EPOCH+1),\
             patch.object(r,'verify_pin',return_value={'fingerprint':'synthetic'}),\
             patch.object(r,'stage',side_effect=RuntimeError('simulated stage failure')):
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError,'simulated'):r.execute(args)
        home=out/'run-synthetic';attempts=list(home.glob('attempt-*'))
        self.assertEqual(len(attempts),2)
        self.assertTrue(all((a/'FAILED.json').is_file() for a in attempts))
        self.assertFalse((home/'DONE.json').exists());self.assertFalse((out/'latest.json').exists())

    def test_english_only_notes_rejected_and_chinese_notes_match_markdown(self):
        from pptx import Presentation
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        p=deck/'agent_network_brief.pptx';ppt=Presentation()
        for _ in range(10):ppt.slides.add_slide(ppt.slide_layouts[6]).notes_slide.notes_text_frame.text='English only notes. '*12
        self.revision_text(ppt)
        def save_deck():
            ppt.save(p)
            (deck/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note\n'+s.notes_slide.notes_text_frame.text+'\n' for i,s in enumerate(ppt.slides,1)))
            m=dict(slides=10,speaker_notes=10,object_bounds='passed',data_snapshot=str(snap.resolve()),snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),
                builder_sha256=r.sha(r.BUILDER),defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(p)},**self.revision_metadata())
            (deck/'build_manifest.json').write_text(json.dumps(m))
        save_deck()
        with self.assertRaisesRegex(ValueError,'Chinese speaker notes'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')
        for s in ppt.slides:s.notes_slide.notes_text_frame.text='中文逐页讲稿，合成测试内容。'*12
        ppt.slides[0].notes_slide.notes_text_frame.text+='四项观察。'
        save_deck();self.assertEqual(r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')['notes'],10)
        note=deck/'speaker_notes_zh.md';note.write_text(note.read_text().replace('合成测试内容','不一致的内容',1))
        with self.assertRaisesRegex(ValueError,'embedded'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_revision_requires_visible_exact_authors_not_metadata_only(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        pin={'files':self.revision_metadata()['builder_dependency_sha256']}
        self.assertEqual(r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole',source_pin=pin)['slides'],10)
        ppt.slides[0].shapes[0].text='Tianshi Ming, Ruohan Wang, Another Author';save()
        with self.assertRaisesRegex(ValueError,'exact three authors'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_old_ten_slide_order_is_rejected_even_with_revision_metadata(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        ppt.slides[1].shapes[0].text='Dataset: Old deck has no cover/topic structure';save()
        with self.assertRaisesRegex(ValueError,'header/order'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_every_finding_requires_visible_nonempty_chart_and_takeaway(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        for slide in (3,4,5,6):
            for shape,label in ((1,'Chart'),(2,'Takeaway')):
                original=ppt.slides[slide].shapes[shape].text
                ppt.slides[slide].shapes[shape].text=label+':   ';save()
                with self.assertRaisesRegex(ValueError,'visible '+label):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
                ppt.slides[slide].shapes[shape].text=original
        save();self.assertEqual(r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')['slides'],10)

    def test_revision_dependencies_exact_and_source_pin_bound(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        path=home/'build_manifest.json';meta=r.read(path)
        meta['builder_dependency_sha256'].pop(str((r.HERE/'revision_model_type.py').resolve()))
        path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError,'dependency binding'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        save();pin={'files':self.revision_metadata()['builder_dependency_sha256']}
        pin['files'][str(r.BUILDER.resolve())]='wrong pinned version'
        with self.assertRaisesRegex(ValueError,'source pin'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole',source_pin=pin)

    def test_method_arrows_cards_and_stale_three_finding_notes_rejected(self):
        from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
        from pptx.util import Inches
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        method=ppt.slides[7];title=method.shapes[0].text
        method.shapes[0].text=title+' →';save()
        with self.assertRaisesRegex(ValueError,'arrow glyphs'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        method.shapes[0].text=title
        shape=method.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE,Inches(1),Inches(2),Inches(2),Inches(1));save()
        with self.assertRaisesRegex(ValueError,'without cards'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        shape._element.getparent().remove(shape._element)
        ppt.slides[0].notes_slide.notes_text_frame.text=ppt.slides[0].notes_slide.notes_text_frame.text.replace('四项观察','三项观察');save()
        with self.assertRaisesRegex(ValueError,'four findings'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_broad_population_binding_and_units_cannot_be_substituted(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture();path=home/'build_manifest.json'
        meta=r.read(path);meta['broad_evidence']['whole_episodes']=3;path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError,'whole/density binding'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        save();meta=r.read(path);meta['cohorts']['density_blocks']=2;path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError,'population support'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_interruption_reaps_real_process_group(self):
        attempt=self.home/'attempt';attempt.mkdir();ready=self.home/'ready';childpid=self.home/'child'
        script=self.home/'worker.py'
        script.write_text('import os,time,subprocess,sys\nfrom pathlib import Path\np=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"])\nPath('+repr(str(childpid))+').write_text(str(p.pid))\nPath('+repr(str(ready))+').write_text("ready")\ntime.sleep(60)\n')
        old=signal.signal(signal.SIGUSR1,r.stopped)
        def trigger():
            end=time.time()+5
            while not ready.exists() and time.time()<end:time.sleep(.01)
            os.kill(os.getpid(),signal.SIGUSR1)
        t=threading.Thread(target=trigger);t.start();started=time.monotonic()
        try:
            with self.assertRaises(r.Interrupted):r.stage([sys.executable,script],attempt,'test-child')
        finally:signal.signal(signal.SIGUSR1,old);t.join()
        self.assertLess(time.monotonic()-started,8)
        pid=int(childpid.read_text());status=Path('/proc')/str(pid)/'stat'
        until=time.monotonic()+1
        while status.exists() and status.read_text().split()[2]!='Z' and time.monotonic()<until:time.sleep(.02)
        if status.exists():self.assertEqual(status.read_text().split()[2],'Z')
        self.assertFalse((attempt/'COMPLETE.json').exists())

    def test_term_ignoring_grandchild_cannot_outlive_refresh_cleanup(self):
        attempt=self.home/'attempt';attempt.mkdir();ready=self.home/'grandchild-ready'
        grand=self.home/'grandchild.py'
        grand.write_text('import os,signal,time\nfrom pathlib import Path\nsignal.signal(signal.SIGTERM,signal.SIG_IGN)\nPath('+repr(str(ready))+').write_text(str(os.getpid()))\ntime.sleep(60)\n')
        leader=self.home/'leader.py'
        leader.write_text('import subprocess,sys,time\nsubprocess.Popen([sys.executable,'+repr(str(grand))+'])\ntime.sleep(60)\n')
        old=signal.signal(signal.SIGUSR1,r.stopped)
        def trigger():
            end=time.time()+5
            while not ready.exists() and time.time()<end:time.sleep(.01)
            os.kill(os.getpid(),signal.SIGUSR1)
        t=threading.Thread(target=trigger);t.start();started=time.monotonic()
        try:
            with self.assertRaises(r.Interrupted):r.stage([sys.executable,leader],attempt,'ignoring-grandchild')
        finally:signal.signal(signal.SIGUSR1,old);t.join()
        self.assertLess(time.monotonic()-started,8)
        p=Path('/proc')/ready.read_text()/'stat'
        if p.exists():self.assertEqual(p.read_text().split()[2],'Z')

    def test_first_signal_after_normal_leader_exit_cannot_unwind_cleanup(self):
        attempt=self.home/'attempt';attempt.mkdir();ready=self.home/'ready'
        grand=self.home/'ignoring.py'
        grand.write_text('import os,signal,time\nfrom pathlib import Path\nsignal.signal(signal.SIGTERM,signal.SIG_IGN)\nPath('+repr(str(ready))+').write_text(str(os.getpid()))\ntime.sleep(60)\n')
        leader=self.home/'normal_exit.py'
        leader.write_text('import subprocess,sys,time\nfrom pathlib import Path\nsubprocess.Popen([sys.executable,'+repr(str(grand))+'])\nwhile not Path('+repr(str(ready))+').exists():time.sleep(.01)\n')
        real_group=r.live_group;seen=[]
        def signal_inside_cleanup(pgid):
            members=real_group(pgid)
            if members and not seen:
                # The leader exited normally and child.wait already reaped it.
                self.assertFalse((Path('/proc')/str(pgid)).exists())
                self.assertIn(int(ready.read_text()),members)
                self.assertFalse(r.STOP);seen.append(pgid)
                os.kill(os.getpid(),signal.SIGUSR1)
            return members
        old=signal.signal(signal.SIGUSR1,r.stopped);started=time.monotonic()
        try:
            with patch.object(r,'live_group',side_effect=signal_inside_cleanup):
                with self.assertRaises(r.Interrupted):r.stage([sys.executable,leader],attempt,'normal-exit-first-signal')
        finally:signal.signal(signal.SIGUSR1,old)
        self.assertEqual(len(seen),1);self.assertLess(time.monotonic()-started,8)
        self.assertEqual(real_group(seen[0]),[])
        self.assertFalse(r.MANAGING_CHILD)

    def wrapper_fixture(self,early=False):
        started=self.home/'started';requeued=self.home/'requeued'
        child=self.home/'signal_child.py'
        child.write_text('''import os,signal,time
from pathlib import Path
stop=False
def signal_stop(*args):
 global stop
 stop=True
time.sleep(.05)
signal.signal(signal.SIGUSR1,signal_stop);signal.signal(signal.SIGTERM,signal_stop)
Path(os.environ['NB32_DYNAMIC_REFRESH_READY_FILE']).write_text('ready')
Path(os.environ['TEST_STARTED']).write_text(str(os.getpid()))
if Path(os.environ['NB32_DYNAMIC_REFRESH_STOP_FILE']).stat().st_size:stop=True
while not stop:time.sleep(.01)
time.sleep(.4)
raise SystemExit(75)
''')
        text=(r.HERE/'refresh_dynamic_worker.sh').read_text()
        text=text.replace(str(r.PYTHON),sys.executable).replace('scripts/agensh_network_behavior32_presentation/refresh_dynamic.py',str(child))
        if early:text=text.replace('trap refresh_stop USR1 TERM','trap refresh_stop USR1 TERM\nkill -USR1 "$$"')
        worker=self.home/'worker.sh';worker.write_text(text)
        binhome=self.home/'bin';binhome.mkdir();ctl=binhome/'scontrol'
        ctl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TEST_REQUEUE"\n');ctl.chmod(0o755)
        env=os.environ.copy();env.update(PATH=str(binhome)+':'+env['PATH'],SLURM_JOB_ID='999999',NB32_DYNAMIC_REFRESH_SELF_REQUEUE='1',
             TEST_STARTED=str(started),TEST_REQUEUE=str(requeued));env.pop('SLURM_ARRAY_JOB_ID',None)
        return worker,env,started,requeued

    def test_worker_signal_before_python_handlers_requeues_once(self):
        worker,env,started,requeued=self.wrapper_fixture(early=True)
        p=subprocess.run(['bash',str(worker)],env=env,capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(requeued.read_text().splitlines(),['requeue 999999'])

    def test_worker_multiple_signals_waits_for_actual_exit75(self):
        worker,env,started,requeued=self.wrapper_fixture()
        p=subprocess.Popen(['bash',str(worker)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.time()+5
            while not started.exists() and time.time()<end:time.sleep(.01)
            self.assertTrue(started.exists())
            for sig in [signal.SIGUSR1,signal.SIGTERM,signal.SIGUSR1]:os.kill(p.pid,sig);time.sleep(.06)
            out,err=p.communicate(timeout=8)
            self.assertEqual(p.returncode,0,err);self.assertEqual(requeued.read_text().splitlines(),['requeue 999999'])
            self.assertFalse((Path('/proc')/started.read_text()).exists())
        finally:
            if p.poll() is None:p.kill();p.wait()

    def test_dynamic_attempt_generates_both_snapshots_and_requires_defense_argument(self):
        out=self.home/'dynamic-root'
        args=SimpleNamespace(source_pin=self.home/'pin',expected_source_fingerprint='synthetic',out=out)
        stages=[]
        def generated(command,attempt,name):
            stages.append((name,list(map(str,command))))
            if name=='snapshot':
                script=Path(command[1]);snap=script.parent/'snapshot-new';snap.mkdir()
                (snap/'snapshot_manifest.json').write_text('{}')
                replica=script.resolve().parents[3]
                r.write(script.parent/'latest.json',dict(snapshot=str(snap.relative_to(replica)),manifest_sha256=r.sha(snap/'snapshot_manifest.json')))
            elif name=='defense-snapshot':
                destination=Path(command[command.index('--out')+1]);destination.mkdir()
                (destination/'manifest.json').write_text('{}')
            elif name=='whole-density-snapshot':
                destination=Path(command[command.index('--out')+1]);destination.mkdir()
                (destination/'manifest.json').write_text('{}')
            elif name=='build':
                self.assertIn('--defense-data',command)
                self.assertEqual(Path(command[command.index('--defense-data')+1]),attempt/'defense-snapshot')
                self.assertIn('--broad-data',command)
                self.assertEqual(Path(command[command.index('--broad-data')+1]),attempt/'whole-density-snapshot')
                (attempt/'deck').mkdir();(attempt/'deck/synthetic.txt').write_text('fixture')
            elif name=='render':
                (attempt/'rendered/agent_network_brief.pdf').write_text('synthetic render fixture')
        checked=dict(snapshot={'cutoff':{'utc':'2026-12-01T11:02:01+00:00'}},defense_snapshot=self.defense,broad_snapshot=self.broad,
                     deck={'notes':10},pdf={'human_visual_review':'pending'})
        with patch.object(r,'OUT',out),patch.object(r.time,'time',return_value=r.BEGIN_EPOCH+1),\
             patch.object(r,'verify_pin',return_value={'fingerprint':'synthetic'}),\
             patch.object(r,'stage',side_effect=generated),patch.object(r,'verify_snapshot'),\
             patch.object(r,'verify_deck'),patch.object(r,'outputs',return_value=checked):
            done=r.execute(args)
        self.assertEqual([name for name,cmd in stages],['snapshot','defense-snapshot','whole-density-snapshot','build','render'])
        self.assertEqual(stages[1][1][1],str(r.DEFENSE_PRODUCER))
        self.assertEqual(stages[2][1][1],str(r.WHOLE_PRODUCER))
        self.assertEqual(stages[3][1][1],str(r.BUILDER))
        latest=r.read(out/'latest.json')
        self.assertEqual(latest['defense_snapshot'],done['defense_snapshot'])
        self.assertNotEqual(latest['data_freshness']['behavior']['cutoff']['utc'],latest['data_freshness']['defense']['cutoff_utc'])
        self.assertTrue(all(latest['data_freshness'][k]['updated_by_this_refresh'] for k in ('behavior','defense','whole_trajectory','density')))
        self.assertEqual(latest['human_visual_review'],'pending')

    def test_zero_support_does_not_become_a_fixed_historical_denominator(self):
        defense={**self.defense,'cohort':{'unique_episodes':0,'joint_blocks':0}}
        actual=r.freshness(dict(snapshot={'cutoff':{'utc':'one'}},defense_snapshot=defense,broad_snapshot=self.broad))
        self.assertEqual(actual['defense']['unique_episodes'],0)
        self.assertEqual(actual['defense']['matched_blocks'],0)
        self.assertTrue(actual['defense']['updated_by_this_refresh'])

    def test_dual_completion_rejects_defense_outside_owned_attempt(self):
        attempt,snapshot=self.fixture()
        done=dict(fingerprint='p',runtime_freeze=r.FREEZE,attempt=str(attempt),snapshot=str(snapshot),
                  defense_snapshot=str(self.home/'unrelated-defense'),verified_outputs={},artifact_sha256={},completed_at=1,**r.delivery_status(1))
        with patch.object(r,'outputs') as output:
            with self.assertRaisesRegex(ValueError,'Defense outside'):r.completion_ok(done,{'fingerprint':'p'},attempt.parent)
        output.assert_not_called()

    def test_source_closure_contains_dynamic_producers_tests_and_no_fixed_snapshot(self):
        with patch.object(r,'core_sources',return_value={'source_sha256':{}}):names={p.name for p in r.source_paths()}
        self.assertTrue({'refresh_dynamic.py','refresh_dynamic_worker.sh','test_refresh_dynamic.py',
                         'build_story.py','test_build_story.py','whole_snapshot.py','test_whole_snapshot.py','WHOLE_SNAPSHOT.md',
                         'build_revision.py','revision_model_type.py','build_dynamic.py','test_build_dynamic.py','defense_snapshot.py','test_defense_snapshot.py',
                         'DEFENSE_SNAPSHOT.md','build_snapshot.py'}<=names)
        self.assertTrue({'refresh.py','refresh_worker.sh','build.py','method_outcomes.csv','COHORT_SEALED.json'}.isdisjoint(names))


class DynamicDefenseBindingTests(unittest.TestCase):
    """Driver boundaries; producer replay itself is tested by its own full fixtures."""
    def test_replay_gate_binds_arbitrary_support_and_refuses_changed_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);source=home/'producer.py';source.write_text('# synthetic verifier fixture\n')
            data=home/'defense';data.mkdir()
            seal=dict(unique_episodes=40,joint_blocks=5,unique_bases=4,both_repetitions_complete_bases=1,
                      snapshot_cutoff_utc='2026-12-01T11:04:03+00:00',case_ids=[],block_ids=[])
            r.write(data/'COHORT_SEALED.json',seal);(data/'method_outcomes.csv').write_text('synthetic\n')
            meta=dict(artifact='interim_matched_defense_summary',complete_registered_study=False,
                      runtime_freeze=r.FREEZE,analysis_source_fingerprint=r.CORE,
                      cohort={k:v for k,v in seal.items() if k not in ('case_ids','block_ids')},
                      output_sha256={n:r.sha(data/n) for n in ('COHORT_SEALED.json','method_outcomes.csv')})
            r.write(data/'manifest.json',meta)
            def replay(root,destination):
                self.assertEqual(root,data)
                return dict(passed=True,source_manifest_sha256=r.sha(data/'manifest.json'))
            module=SimpleNamespace(replay=replay)
            spec=SimpleNamespace(loader=SimpleNamespace(exec_module=lambda module:None))
            with patch.object(r,'DEFENSE_PRODUCER',source),\
                 patch.object(r.importlib.util,'spec_from_file_location',return_value=spec),\
                 patch.object(r.importlib.util,'module_from_spec',return_value=module):
                proof=r.verify_defense(data)
                self.assertEqual(proof['cohort']['unique_episodes'],40)
                self.assertEqual(proof['snapshot_cutoff_pittsburgh'],'2026-12-01T06:04:03-05:00')
                self.assertTrue(proof['binding']['offline_replay_passed'])
                (data/'foreign.txt').write_text('extra')
                with self.assertRaisesRegex(ValueError,'inventory'):r.verify_defense(data)
                (data/'foreign.txt').unlink()
                def changed(root,destination):
                    source.write_text('# changed while executing\n')
                    return replay(root,destination)
                module.replay=changed
                with self.assertRaisesRegex(ValueError,'verifier/input changed'):r.verify_defense(data)


class DynamicBroadBindingTests(unittest.TestCase):
    """The driver authenticates a new whole/density capture before any deck use."""
    def test_replay_source_inventory_cutoff_and_zero_support_boundaries(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);data=root/'broad';data.mkdir();source=root/'producer.py'
            source.write_text('# synthetic replay implementation\n')
            needed=['whole_behavior_m1_overall.csv','density_matched_summary.csv','whole_reach_m1.csv',
                    'inputs/agents.csv','publication_input_bindings.json']
            for name in needed:
                p=data/name;p.parent.mkdir(exist_ok=True);p.write_text('synthetic\n')
            r.write(data/'summary.json',dict(m1_whole_trajectory_episodes=0,density_bases=0,density_five_arm_blocks=0))
            meta=dict(analysis='interim_whole_trajectory_and_matched_density',preliminary=True,cohort_complete=False,
                runtime_freezes=[r.FREEZE],analysis_source_fingerprint=r.CORE,
                input_cohort_complete=False,input_completed_episodes=0,input_registered_episodes=12060,
                snapshot_cutoff_utc='2026-12-01T11:05:06+00:00',
                output_sha256={str(p.relative_to(data)):r.sha(p) for p in data.rglob('*') if p.is_file()})
            r.write(data/'manifest.json',meta)
            def replay(path,out):
                self.assertEqual(path,data)
                return dict(passed=True,source_manifest_sha256=r.sha(data/'manifest.json'))
            module=SimpleNamespace(replay=replay)
            spec=SimpleNamespace(loader=SimpleNamespace(exec_module=lambda m:None))
            with patch.object(r,'WHOLE_PRODUCER',source),\
                 patch.object(r.importlib.util,'spec_from_file_location',return_value=spec),\
                 patch.object(r.importlib.util,'module_from_spec',return_value=module):
                proof=r.verify_broad(data)
                self.assertEqual(proof['whole_trajectory']['episodes'],0)
                self.assertEqual(proof['density']['matched_blocks'],0)
                self.assertEqual(proof['snapshot_cutoff_pittsburgh'],'2026-12-01T06:05:06-05:00')
                self.assertEqual(set(proof['binding']['input_sha256']),set(needed))
                # Complete input coverage is accepted without calling the
                # presentation a formally completed scientific report.
                meta.update(input_cohort_complete=True,input_completed_episodes=12060)
                (data/'manifest.json').write_text(json.dumps(meta))
                complete=r.verify_broad(data)
                self.assertTrue(complete['input_coverage']['complete'])
                self.assertFalse(complete['report_complete'])
                meta.update(input_cohort_complete=False,input_completed_episodes=0)
                (data/'manifest.json').write_text(json.dumps(meta))
                (data/'foreign.txt').write_text('not declared')
                with self.assertRaisesRegex(ValueError,'inventory'):r.verify_broad(data)
                (data/'foreign.txt').unlink()
                meta['snapshot_cutoff_utc']='2026-12-01T11:05:06'
                (data/'manifest.json').write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError,'UTC timezone'):r.verify_broad(data)
                meta['snapshot_cutoff_utc']='2026-12-01T11:05:06+00:00'
                (data/'manifest.json').write_text(json.dumps(meta))
                def changed(path,out):
                    source.write_text('# changed during replay\n');return replay(path,out)
                module.replay=changed
                with self.assertRaisesRegex(ValueError,'verifier/input changed'):r.verify_broad(data)



if __name__=='__main__': unittest.main()
