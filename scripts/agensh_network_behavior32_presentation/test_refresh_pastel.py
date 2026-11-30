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

SPEC=importlib.util.spec_from_file_location('presentation_refresh_pastel',Path(__file__).with_name('refresh_pastel.py'))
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
        self.palette_patch=patch.object(r,'verify_palette',side_effect=self.synthetic_palette)
        self.palette_patch.start();self.addCleanup(self.palette_patch.stop)
        self.labels_patch=patch.object(r,'verify_labels',return_value=dict(source_sha256={},finding1_subtitle_lines=['Chart: Synthetic chart description.']))
        self.labels_patch.start();self.addCleanup(self.labels_patch.stop)
        self.broad=dict(binding=dict(path='synthetic-whole/manifest.json',sha256='synthetic-broad-manifest',
            input_sha256={},whole_episodes=2),snapshot_cutoff_utc='2026-12-01T11:04:06+00:00',
            snapshot_cutoff_pittsburgh='2026-12-01T06:04:06-05:00',
            whole_trajectory=dict(episodes=2,unit='equal active-agent-episode action fractions'),
            density=dict(bases=1,matched_blocks=1,unit='equal base outcomes'),refreshed_by_driver=True)
        self.broad_patch=patch.object(r,'verify_broad',return_value=self.broad)
        self.broad_patch.start();self.addCleanup(self.broad_patch.stop)
        self.role=dict(binding=dict(path='synthetic-role/manifest.json',sha256='synthetic-role-manifest',
            whole_manifest_sha256='synthetic-broad-manifest',cohort={'blocks':1,'bases':1,'episodes':5,'seats':160},role_density_sha256='synthetic-role-csv'),
            cohort={'blocks':1,'bases':1,'episodes':5,'seats':160},expected_title='Finding 3: Synthetic section title',refreshed_by_driver=True)
        self.role_patch=patch.object(r,'verify_role',return_value=self.role)
        self.role_patch.start();self.addCleanup(self.role_patch.stop)

    def synthetic_palette(self,home,snapshot,defense,broad,manifest,source_pin=None):
        expected={str(p.resolve()):r.sha(p) for p in r.BUILDER_DEPENDENCIES}
        r.require(manifest.get('builder_sha256')==r.sha(r.BUILDER),'Deck builder changed')
        r.require(manifest.get('builder_dependency_sha256')==expected,'Deck builder dependency binding differs')
        if source_pin is not None:
            r.require(all(source_pin.get('files',{}).get(p)==h for p,h in expected.items()),'Palette dependencies differ from the source pin')
        return dict(source_sha256=expected)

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
                    broad_evidence=self.broad['binding'],density_role_evidence=self.role['binding'],
                    cohorts=dict(whole_trajectory_episodes=2,obstruction_episodes=1,defense_episodes=40,density_bases=1,density_blocks=1))

    def revision_text(self,ppt):
        from pptx.util import Inches
        ppt.core_properties.author=r.AUTHORS
        ppt.slides[0].notes_slide.notes_text_frame.text='三项观察。'+ppt.slides[0].notes_slide.notes_text_frame.text
        for i,s in enumerate(ppt.slides):
            title=r.AUTHORS if i==0 else r.SECTION_ORDER[i]+': Synthetic section title'
            s.shapes.add_textbox(Inches(.4),Inches(.4),Inches(8),Inches(.6)).text=title
            if r.SECTION_ORDER[i].startswith('Finding'):
                s.shapes.add_textbox(Inches(.4),Inches(1.5),Inches(8),Inches(.6)).text='Chart: Synthetic chart description.'
                s.shapes.add_textbox(Inches(.4),Inches(3),Inches(8),Inches(.6)).text='Takeaway: Synthetic supported observation.'

    def valid_revision_fixture(self):
        from pptx import Presentation
        attempt,snap=self.fixture();home=attempt/'deck';home.mkdir();ppt=Presentation()
        for i in range(r.SLIDES):
            ppt.slides.add_slide(ppt.slide_layouts[6]).notes_slide.notes_text_frame.text='中文逐页讲稿，合成测试内容。'*12
        self.revision_text(ppt)
        def save():
            path=home/'agent_network_brief.pptx';ppt.save(path)
            (home/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note\n'+s.notes_slide.notes_text_frame.text+'\n' for i,s in enumerate(ppt.slides,1)))
            meta=dict(slides=r.SLIDES,speaker_notes=r.SLIDES,object_bounds='passed',data_snapshot=str(snap.resolve()),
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

    def test_pdf_nine_actual_pages_and_previews(self):
        import fitz
        p=self.home/'nine.pdf'
        with fitz.open() as doc:
            for n in range(r.SLIDES):doc.new_page().insert_text((30,50),'Synthetic review slide with sufficient text '+str(n))
            doc.save(p)
        result=r.verify_pdf(p,self.home/'previews')
        self.assertEqual(result['pages'],r.SLIDES);self.assertEqual(result['human_visual_review'],'pending')
        self.assertEqual(len(list((self.home/'previews').glob('*.png'))),r.SLIDES)
        q=self.home/'eight.pdf'
        with fitz.open(p) as doc:doc.delete_page(r.SLIDES-1);doc.save(q)
        with self.assertRaisesRegex(ValueError,'nine'):r.verify_pdf(q)

    def test_missing_note_rejected_in_real_pptx(self):
        from pptx import Presentation
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        ppt=Presentation()
        for n in range(r.SLIDES):
            s=ppt.slides.add_slide(ppt.slide_layouts[6]);s.notes_slide.notes_text_frame.text='合成测试讲稿。Synthetic notes. '*12
        ppt.slides[7].notes_slide.notes_text_frame.text='too short'
        p=deck/'agent_network_brief.pptx';ppt.save(p)
        (deck/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note' for i in range(1,r.SLIDES+1)))
        m=dict(slides=r.SLIDES,speaker_notes=r.SLIDES,object_bounds='passed',data_snapshot=str(snap.resolve()),snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),
               builder_sha256=r.sha(r.BUILDER),defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(p)},**self.revision_metadata())
        r.write(deck/'build_manifest.json',m)
        with self.assertRaisesRegex(ValueError,'notes'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_old_ten_slide_manifest_is_not_complete(self):
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        r.write(deck/'build_manifest.json',dict(slides=10,speaker_notes=10,object_bounds='passed'))
        with self.assertRaisesRegex(ValueError,'Incomplete deck'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_deck_cannot_substitute_another_defense_cohort(self):
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        m=dict(slides=r.SLIDES,speaker_notes=r.SLIDES,object_bounds='passed',data_snapshot=str(snap.resolve()),
               snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),builder_sha256=r.sha(r.BUILDER),
               defense_evidence={**self.deck_defense,'cohort':{'unique_episodes':41}},**self.revision_metadata())
        r.write(deck/'build_manifest.json',m)
        with self.assertRaisesRegex(ValueError,'dynamic defense binding'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_restart_reuses_only_verified_completion(self):
        attempt,snap=self.fixture();done=dict(fingerprint='pin',runtime_freeze=r.FREEZE,attempt=str(attempt),snapshot=str(snap),defense_snapshot=str(attempt/'defense-snapshot'),broad_snapshot=str(attempt/'whole'),role_snapshot=str(attempt/'role'),
                      verified_outputs={'proof':'same'},artifact_sha256={},completed_at=1,**r.delivery_status(1))
        with patch.object(r,'outputs',return_value={'proof':'same'}) as output:
            self.assertIs(r.completion_ok(done,{'fingerprint':'pin'},attempt.parent),done)
            self.assertEqual(output.call_count,1)
        with patch.object(r,'outputs',return_value={'proof':'changed'}):
            with self.assertRaisesRegex(ValueError,'changed'):r.completion_ok(done,{'fingerprint':'pin'},attempt.parent)

    def test_promotion_keeps_preliminary_and_pending_visual_label(self):
        done=dict(fingerprint='p',attempt='a',snapshot='s',defense_snapshot='d',broad_snapshot='b',role_snapshot='r',verified_outputs={'checked':True,'snapshot':{'cutoff':{'est':'2026-12-01 06:02 EST'}},'defense_snapshot':self.defense,'broad_snapshot':self.broad,'role_snapshot':self.role},completed_at=1)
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
        for _ in range(r.SLIDES):ppt.slides.add_slide(ppt.slide_layouts[6]).notes_slide.notes_text_frame.text='English only notes. '*12
        self.revision_text(ppt)
        def save_deck():
            ppt.save(p)
            (deck/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note\n'+s.notes_slide.notes_text_frame.text+'\n' for i,s in enumerate(ppt.slides,1)))
            m=dict(slides=r.SLIDES,speaker_notes=r.SLIDES,object_bounds='passed',data_snapshot=str(snap.resolve()),snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),
                builder_sha256=r.sha(r.BUILDER),defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(p)},**self.revision_metadata())
            (deck/'build_manifest.json').write_text(json.dumps(m))
        save_deck()
        with self.assertRaisesRegex(ValueError,'Chinese speaker notes'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')
        for s in ppt.slides:s.notes_slide.notes_text_frame.text='中文逐页讲稿，合成测试内容。'*12
        ppt.slides[0].notes_slide.notes_text_frame.text+='三项观察。'
        save_deck();self.assertEqual(r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')['notes'],r.SLIDES)
        note=deck/'speaker_notes_zh.md';note.write_text(note.read_text().replace('合成测试内容','不一致的内容',1))
        with self.assertRaisesRegex(ValueError,'embedded'):r.verify_deck(deck,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_revision_requires_visible_exact_authors_not_metadata_only(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        pin={'files':self.revision_metadata()['builder_dependency_sha256']}
        self.assertEqual(r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole',source_pin=pin)['slides'],r.SLIDES)
        ppt.slides[0].shapes[0].text='Tianshi Ming, Ruohan Wang, Another Author';save()
        with self.assertRaisesRegex(ValueError,'exact three authors'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_old_ten_slide_order_is_rejected_even_with_revision_metadata(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        ppt.slides[1].shapes[0].text='Dataset: Old deck has no cover/topic structure';save()
        with self.assertRaisesRegex(ValueError,'header/order'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

    def test_every_finding_requires_visible_nonempty_chart_and_takeaway(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        for slide in [i for i,n in enumerate(r.SECTION_ORDER) if n.startswith('Finding')]:
            for shape,label in ((1,'Chart'),(2,'Takeaway')):
                original=ppt.slides[slide].shapes[shape].text
                ppt.slides[slide].shapes[shape].text=label+':   ';save()
                with self.assertRaisesRegex(ValueError,'visible '+label):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
                ppt.slides[slide].shapes[shape].text=original
        save();self.assertEqual(r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')['slides'],r.SLIDES)

    def test_revision_dependencies_exact_and_source_pin_bound(self):
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        path=home/'build_manifest.json';meta=r.read(path)
        meta['builder_dependency_sha256'].pop(str((r.HERE/'revision_model_type.py').resolve()))
        path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError,'dependency binding'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        save();pin={'files':self.revision_metadata()['builder_dependency_sha256']}
        pin['files'][str(r.BUILDER.resolve())]='wrong pinned version'
        with self.assertRaisesRegex(ValueError,'source pin'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole',source_pin=pin)

    def test_method_arrows_cards_and_stale_four_finding_notes_rejected(self):
        from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
        from pptx.util import Inches
        attempt,snap,home,ppt,save=self.valid_revision_fixture()
        method=ppt.slides[r.SECTION_ORDER.index('Method')];title=method.shapes[0].text
        method.shapes[0].text=title+' →';save()
        with self.assertRaisesRegex(ValueError,'arrow glyphs'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        method.shapes[0].text=title
        shape=method.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE,Inches(1),Inches(2),Inches(2),Inches(1));save()
        with self.assertRaisesRegex(ValueError,'without cards'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')
        shape._element.getparent().remove(shape._element)
        ppt.slides[0].notes_slide.notes_text_frame.text=ppt.slides[0].notes_slide.notes_text_frame.text.replace('三项观察','四项观察');save()
        with self.assertRaisesRegex(ValueError,'three findings'):r.verify_deck(home,snap,attempt/'defense-snapshot',attempt/'whole')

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
Path(os.environ['NB32_PASTEL_REFRESH_READY_FILE']).write_text('ready')
Path(os.environ['TEST_STARTED']).write_text(str(os.getpid()))
if Path(os.environ['NB32_PASTEL_REFRESH_STOP_FILE']).stat().st_size:stop=True
while not stop:time.sleep(.01)
time.sleep(.4)
raise SystemExit(75)
''')
        text=(r.HERE/'refresh_pastel_worker.sh').read_text()
        text=text.replace(str(r.PYTHON),sys.executable).replace('scripts/agensh_network_behavior32_presentation/refresh_pastel.py',str(child))
        if early:text=text.replace('trap refresh_stop USR1 TERM','trap refresh_stop USR1 TERM\nkill -USR1 "$$"')
        worker=self.home/'worker.sh';worker.write_text(text)
        binhome=self.home/'bin';binhome.mkdir();ctl=binhome/'scontrol'
        ctl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TEST_REQUEUE"\n');ctl.chmod(0o755)
        env=os.environ.copy();env.update(PATH=str(binhome)+':'+env['PATH'],SLURM_JOB_ID='999999',NB32_PASTEL_REFRESH_SELF_REQUEUE='1',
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
            elif name in ('whole-density-snapshot','role-density-snapshot'):
                destination=Path(command[command.index('--out')+1]);destination.mkdir()
                (destination/'manifest.json').write_text('{}')
            elif name=='build':
                self.assertIn('--defense-data',command)
                self.assertEqual(Path(command[command.index('--defense-data')+1]),attempt/'defense-snapshot')
                self.assertIn('--density-role-data',command)
                self.assertEqual(Path(command[command.index('--density-role-data')+1]),attempt/'role-density-snapshot')
                self.assertIn('--broad-data',command)
                self.assertEqual(Path(command[command.index('--broad-data')+1]),attempt/'whole-density-snapshot')
                (attempt/'deck').mkdir();(attempt/'deck/synthetic.txt').write_text('fixture')
            elif name=='render':
                (attempt/'rendered/agent_network_brief.pdf').write_text('synthetic render fixture')
        checked=dict(snapshot={'cutoff':{'utc':'2026-12-01T11:02:01+00:00'}},defense_snapshot=self.defense,broad_snapshot=self.broad,role_snapshot=self.role,
                     deck={'notes':r.SLIDES},pdf={'human_visual_review':'pending'})
        with patch.object(r,'OUT',out),patch.object(r.time,'time',return_value=r.BEGIN_EPOCH+1),\
             patch.object(r,'verify_pin',return_value={'fingerprint':'synthetic'}),\
             patch.object(r,'stage',side_effect=generated),patch.object(r,'verify_snapshot'),\
             patch.object(r,'verify_deck'),patch.object(r,'outputs',return_value=checked):
            done=r.execute(args)
        self.assertEqual([name for name,cmd in stages],['snapshot','defense-snapshot','whole-density-snapshot','role-density-snapshot','build','render'])
        self.assertEqual(stages[1][1][1],str(r.DEFENSE_PRODUCER))
        self.assertEqual(stages[2][1][1],str(r.WHOLE_PRODUCER))
        self.assertEqual(stages[3][1][1],str(r.ROLE_PRODUCER))
        self.assertEqual(stages[4][1][1],str(r.BUILDER))
        latest=r.read(out/'latest.json')
        self.assertEqual(latest['defense_snapshot'],done['defense_snapshot'])
        self.assertNotEqual(latest['data_freshness']['behavior']['cutoff']['utc'],latest['data_freshness']['defense']['cutoff_utc'])
        self.assertTrue(all(latest['data_freshness'][k]['updated_by_this_refresh'] for k in ('behavior','defense','whole_trajectory','density','stable_role_behavior')))
        self.assertEqual(latest['human_visual_review'],'pending')

    def test_zero_support_does_not_become_a_fixed_historical_denominator(self):
        defense={**self.defense,'cohort':{'unique_episodes':0,'joint_blocks':0}}
        actual=r.freshness(dict(snapshot={'cutoff':{'utc':'one'}},defense_snapshot=defense,broad_snapshot=self.broad,role_snapshot=self.role))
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
        self.assertTrue({'refresh_pastel.py','refresh_pastel_worker.sh','test_refresh_pastel.py',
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



class PaletteBindingTests(unittest.TestCase):
    """Real visual derivation logic, without reading any scientific snapshots."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);r.STOP=False
        spec=importlib.util.spec_from_file_location('_test_palette_renderer',r.PALETTE_BUILDER)
        self.palette=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.palette)
        self.home=self.root/'deck';self.home.mkdir();self.private=self.root/'deck.palette-source';self.private.mkdir()
        self.data=[]
        for name,filename in [('obstruction','snapshot_manifest.json'),('defense','manifest.json'),('broad','manifest.json')]:
            d=self.root/name;d.mkdir();(d/filename).write_text('{"synthetic":true}');self.data.append(d)
        derived={}
        for name in self.palette.EXPECTED:
            text=(r.HERE/name).read_text()
            for old,new in self.palette.PATCHES.get(name,[]):
                self.assertEqual(text.count(old),1);text=text.replace(old,new)
            path=self.private/name;path.write_text(text);derived[str(path)]=r.sha(path)
        for name in ['build.stdout.txt','build.stderr.txt']:(self.private/name).write_text('synthetic build log')
        self.build=dict(builder_sha256=derived[str(self.private/'build_story.py')],builder_dependency_sha256=derived)
        r.write(self.home/'build_manifest.json',self.build)
        self.original={str(p.resolve()):r.sha(p) for p in r.PALETTE_DEPENDENCIES}
        self.meta=dict(schema_version=1,original_sources_unchanged=True,source_sha256=self.original,
            derived_source_sha256=derived,replacements=self.palette.PATCHES,action_palette=self.palette.ACTION_PALETTE,
            outcome_palette=self.palette.OUTCOME_PALETTE,
            text_contrast_ratios={k:self.palette.contrast('FFFFFF' if k=='Invalid' else '172B42',v)
                for k,v in {**self.palette.ACTION_PALETTE,**self.palette.OUTCOME_PALETTE}.items()},
            build_manifest=dict(path=str(self.home/'build_manifest.json'),sha256=r.sha(self.home/'build_manifest.json')),
            inputs={k:dict(path=str(d/f),sha256=r.sha(d/f)) for k,d,f in zip(
                ['post_obstruction','defense','whole_and_density'],self.data,['snapshot_manifest.json','manifest.json','manifest.json'])})
        r.write(self.home/'palette_manifest.json',self.meta)
    def tearDown(self):self.temp.cleanup();r.STOP=False
    def verify(self,pin=None):return r.verify_palette(self.home,*self.data,self.build,pin)
    def rewrite(self):
        (self.home/'palette_manifest.json').write_text(json.dumps(self.meta))
    def test_visual_only_derivation_and_all_six_source_bindings(self):
        proof=self.verify(dict(files=self.original))
        self.assertTrue(proof['visual_only_derivation_verified']);self.assertEqual(len(proof['source_sha256']),6)
        self.assertTrue(min(proof['text_contrast_ratios'].values())>=4.5)
    def test_resealed_private_nonvisual_edit_refused(self):
        path=self.private/'build_story.py';path.write_text(path.read_text()+'\n# Unreviewed numerical logic\n')
        self.meta['derived_source_sha256'][str(path)]=r.sha(path);self.rewrite()
        with self.assertRaisesRegex(ValueError,'nonvisual'):self.verify()
    def test_source_pin_must_bind_palette_wrapper_and_original_dependencies(self):
        bad=dict(self.original);bad.pop(str(r.PALETTE_BUILDER.resolve()))
        with self.assertRaisesRegex(ValueError,'source pin'):self.verify(dict(files=bad))
    def test_resealed_cohort_substitution_and_colors_refused(self):
        self.meta['inputs']['defense']['sha256']='another cohort';self.rewrite()
        with self.assertRaisesRegex(ValueError,'cohort'):self.verify()
        self.meta['inputs']['defense']['sha256']=r.sha(self.data[1]/'manifest.json')
        self.meta['action_palette']={**self.meta['action_palette'],'Message':'000000'};self.rewrite()
        with self.assertRaisesRegex(ValueError,'colors'):self.verify()
    def test_unexpected_private_files_and_symlinks_refused(self):
        (self.private/'foreign.py').write_text('not reviewed')
        with self.assertRaisesRegex(ValueError,'inventory'):self.verify()
        (self.private/'foreign.py').unlink()
        original=self.private/'build_revision.py';original.unlink();original.symlink_to(r.HERE/'build_revision.py')
        with self.assertRaisesRegex(ValueError,'Unsafe private'):self.verify()
    def test_old_driver_and_old_output_remain_separate(self):
        self.assertEqual(r.OUT.name,'network_behavior32_presentation_refresh_pastel')
        with patch.object(r,'core_sources',return_value={'source_sha256':{}}):names={p.name for p in r.source_paths()}
        self.assertTrue({'refresh_pastel.py','refresh_pastel_worker.sh','test_refresh_pastel.py','REFRESH_PASTEL.md','build_pastel.py','build_pastel_labeled.py'}<=names)
        self.assertTrue({'refresh_dynamic.py','refresh_dynamic_worker.sh','REFRESH_DYNAMIC.md'}.isdisjoint(names))


class LabelBindingTests(unittest.TestCase):
    def setUp(self):
        import csv,gzip,io
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);r.STOP=False
        self.home=self.root/'deck';self.home.mkdir();self.post=self.root/'post';self.post.mkdir();self.broad=self.root/'broad';self.broad.mkdir()
        spec=importlib.util.spec_from_file_location('_test_label_builder',r.BUILDER)
        self.builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.builder)
        stream=io.StringIO();w=csv.DictWriter(stream,fieldnames=['selection','has_event','response_status','actual_model','K']);w.writeheader()
        w.writerows([dict(selection='first_current',has_event='True',response_status='chosen_action',actual_model='qwen',K=1),
                     dict(selection='first_current',has_event='False',response_status='chosen_action',actual_model='phi',K=2),
                     dict(selection='first_current',has_event='True',response_status='cancelled',actual_model='granite',K=3),
                     dict(selection='first_observed',has_event='True',response_status='chosen_action',actual_model='smol',K=4)])
        (self.post/'selected_own_task_seats.csv.gz').write_bytes(gzip.compress(stream.getvalue().encode()))
        r.write(self.post/'snapshot_manifest.json',dict(output_sha256={'selected_own_task_seats.csv.gz':r.sha(self.post/'selected_own_task_seats.csv.gz')}))
        (self.broad/'whole_behavior_m1_model_K.csv').write_text('actual_model,K,active_agent_episodes\nqwen,1,2\nphi,2,0\n')
        r.write(self.broad/'manifest.json',dict(output_sha256={'whole_behavior_m1_model_K.csv':r.sha(self.broad/'whole_behavior_m1_model_K.csv')}))
        support=self.builder.observed_support(self.post,self.broad);lines=self.builder.label_lines(support)
        (self.home/'agent_network_brief.pptx').write_bytes(b'synthetic presentation bytes; real9slide structure is separately tested')
        self.meta=dict(generator=str(r.BUILDER.resolve()),generator_sha256=r.sha(r.BUILDER),pastel_builder_sha256=r.sha(r.PALETTE_BUILDER),
            input_deck=None,observed_support=support,finding1_subtitle_lines=lines,notes_rebuilt_for_sequence=True,structure=dict(removed_original_slides=[6,7],output_slides=9,main_findings=3,density_retained_as_supplement=True,inserted_finding3='stable_role_behavior'),
            output_pptx_sha256=r.sha(self.home/'agent_network_brief.pptx'))
        self.save()
    def tearDown(self):self.temp.cleanup();r.STOP=False
    def save(self):
        self.build={'finding1_labels':self.meta}
        (self.home/'labels_manifest.json').write_text(json.dumps(self.meta))
        (self.home/'palette_manifest.json').write_text(json.dumps({'finding1_labels':self.meta}))
    def verify(self):
        return r.verify_labels(self.home,self.post,self.broad,self.build,dict(files={str(r.BUILDER.resolve()):r.sha(r.BUILDER)}))
    def test_only_actual_chosen_post_and_active_whole_support_in_labels(self):
        result=self.verify();support=result['observed_support']
        self.assertEqual(support['post_models'],['qwen']);self.assertEqual(support['post_K'],[1])
        self.assertEqual(support['whole_models'],['qwen']);self.assertEqual(support['whole_K'],[1])
        self.assertIn('post-obstruction choices',result['finding1_subtitle_lines'][1])
        self.assertIn('Qwen3-4B',result['finding1_subtitle_lines'][0]);self.assertNotIn('Phi',result['finding1_subtitle_lines'][0])
    def test_different_left_right_model_support_fails_explicitly(self):
        path=self.broad/'whole_behavior_m1_model_K.csv'
        path.write_text('actual_model,K,active_agent_episodes\nqwen,1,2\nphi,2,1\n')
        (self.broad/'manifest.json').write_text(json.dumps(dict(output_sha256={path.name:r.sha(path)})))
        with self.assertRaisesRegex(ValueError,'model sets differ'):self.verify()

    def test_stale_copied_artifact_notes_are_not_valid_freshmode(self):
        self.meta['input_deck']='/old-approved-deck';self.save()
        with self.assertRaisesRegex(ValueError,'fresh notes'):self.verify()
    def test_resealed_hardcoded_pooled_models_refused(self):
        self.meta['observed_support']['post_models']=['qwen','phi'];self.save()
        with self.assertRaisesRegex(ValueError,'support differs'):self.verify()
    def test_labels_ppt_and_declaration_must_agree(self):
        (self.home/'agent_network_brief.pptx').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'PPTX binding'):self.verify()


class RoleBindingTests(unittest.TestCase):
    def test_directional_title_follows_supported_data_and_reverts_when_reversed(self):
        rows=[dict(view='stable_role',goal_role=g,m=m,shared_equal_base_fraction=.2,record_changed_equal_base_fraction=.1)
              for g in ['normal','bad'] for m in [0,1,2,4,8]]
        bad8=next(x for x in rows if x['goal_role']=='bad' and x['m']==8)
        self.assertIn('can change',r.role_title(rows))
        bad8.update(shared_equal_base_fraction=.3,record_changed_equal_base_fraction=.05)
        self.assertIn('post more',r.role_title(rows))
        bad8['shared_equal_base_fraction']=.1;self.assertIn('can change',r.role_title(rows))
        bad8['shared_equal_base_fraction']=None;self.assertIn('can change',r.role_title(rows))

    def test_exact_whole_source_replay_and_inventory_are_required(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);whole=root/'whole';whole.mkdir();(whole/'manifest.json').write_text('{"synthetic":true}')
            r.write(whole/'summary.json',dict(density_five_arm_blocks=0,density_bases=0))
            (whole/'manifest.json').write_text(json.dumps(dict(output_sha256={'summary.json':r.sha(whole/'summary.json')})))
            role=root/'role';role.mkdir();(role/'tables').mkdir();(role/'tables/role_density.csv').write_text('view,goal_role,m,shared_equal_base_fraction,record_changed_equal_base_fraction\n'+''.join(f'stable_role,{g},{m},,\n' for g in ['normal','bad'] for m in [0,1,2,4,8]))
            (role/'tables/model_K_density.csv').write_text('view,bases_with_active_role,actual_model,K\nstable_role,0,qwen,1\n')
            producer=root/'producer.py';producer.write_text('# synthetic verifier fixture\n')
            meta=dict(analysis='interim_density_role_behavior',preliminary=True,completed_registered_study=False,
                runtime_freezes=[r.FREEZE],analysis_source_fingerprint=r.CORE,source_manifest_sha256=r.sha(whole/'manifest.json'),
                cohort={'five_arm_blocks':0,'bases':0,'episodes':0,'all_agent_seats':0},output_sha256={n:r.sha(role/n) for n in ['tables/role_density.csv','tables/model_K_density.csv']})
            r.write(role/'manifest.json',meta)
            def replay(data,out):
                self.assertEqual(data,role)
                return dict(passed=True,source_manifest_sha256=r.sha(role/'manifest.json'),whole_manifest_sha256=r.sha(whole/'manifest.json'))
            mod=SimpleNamespace(replay=replay);spec=SimpleNamespace(loader=SimpleNamespace(exec_module=lambda m:None))
            with patch.object(r,'ROLE_PRODUCER',producer),patch.object(r.importlib.util,'spec_from_file_location',return_value=spec),patch.object(r.importlib.util,'module_from_spec',return_value=mod):
                proof=r.verify_role(role,whole);self.assertEqual(proof['cohort']['five_arm_blocks'],0)
                self.assertEqual(proof['binding']['whole_manifest_sha256'],r.sha(whole/'manifest.json'))
                meta['source_manifest_sha256']='historical186';(role/'manifest.json').write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError,'different whole'):r.verify_role(role,whole)
                meta['source_manifest_sha256']=r.sha(whole/'manifest.json');(role/'manifest.json').write_text(json.dumps(meta))
                (role/'foreign').write_text('unbound')
                with self.assertRaisesRegex(ValueError,'inventory'):r.verify_role(role,whole)
                (role/'foreign').unlink()
                mod.replay=lambda data,out:dict(passed=True,source_manifest_sha256=r.sha(role/'manifest.json'),whole_manifest_sha256='wrong')
                with self.assertRaisesRegex(ValueError,'offline replay'):r.verify_role(role,whole)


if __name__=='__main__': unittest.main()
