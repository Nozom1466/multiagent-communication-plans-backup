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

SPEC=importlib.util.spec_from_file_location('presentation_refresh',Path(__file__).with_name('refresh.py'))
r=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(r)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);r.STOP=False;r.SPAWNING=False;r.MANAGING_CHILD=False
        self.defense=dict(source='synthetic-defense',manifest_sha256='synthetic-manifest',cohort={'unique_episodes':768},method_outcomes_sha256='synthetic-methods',snapshot_cutoff_utc='2026-11-30T06:07:05.727741+00:00',snapshot_cutoff_est='2026-11-30 01:07 EST',refreshed_by_driver=False)
        self.deck_defense={k:self.defense[k] for k in ('manifest_sha256','source','cohort','method_outcomes_sha256')}
        self.defense_patch=patch.object(r,'defense_snapshot',return_value=self.defense);self.defense_patch.start();self.addCleanup(self.defense_patch.stop)
    def tearDown(self):self.tmp.cleanup();r.STOP=False;r.SPAWNING=False;r.MANAGING_CHILD=False

    def fixture(self):
        attempt=self.home/'run'/'attempt-synthetic';attempt.mkdir(parents=True)
        snap=attempt/'snapshot';snap.mkdir();(snap/'source.txt').write_text('synthetic copied input')
        manifest=dict(status='partial_preliminary_snapshot',final_study_complete=False,runtime_freeze=r.FREEZE,
            analysis_source_fingerprint=r.CORE,selected_cases=1,selected_agent_episodes=32,two_event_definition_seat_rows=64,
            selected_case_ids=['synthetic'],source_sha256={},output_sha256={'source.txt':r.sha(snap/'source.txt')},cutoff={'utc':'synthetic'})
        r.write(snap/'snapshot_manifest.json',manifest)
        return attempt,snap

    def test_timezone_exact_epoch(self):
        local=datetime(2026,12,1,6,tzinfo=ZoneInfo('America/New_York'))
        self.assertEqual(int(local.timestamp()),r.BEGIN_EPOCH)
        self.assertEqual(local.astimezone(ZoneInfo('UTC')).hour,11)
        self.assertEqual(r.DEADLINE_EPOCH-r.BEGIN_EPOCH,3600)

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
               builder_sha256=r.sha(r.HERE/'build.py'),defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(p)})
        r.write(deck/'build_manifest.json',m)
        with self.assertRaisesRegex(ValueError,'notes'):r.verify_deck(deck,snap)

    def test_old_nine_slide_manifest_is_not_complete(self):
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        r.write(deck/'build_manifest.json',dict(slides=9,speaker_notes=9,object_bounds='passed'))
        with self.assertRaisesRegex(ValueError,'Incomplete deck'):r.verify_deck(deck,snap)

    def test_deck_cannot_substitute_another_defense_cohort(self):
        attempt,snap=self.fixture();deck=attempt/'deck';deck.mkdir()
        m=dict(slides=10,speaker_notes=10,object_bounds='passed',data_snapshot=str(snap.resolve()),
               snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),builder_sha256=r.sha(r.HERE/'build.py'),
               defense_evidence={**self.deck_defense,'cohort':{'unique_episodes':769}})
        r.write(deck/'build_manifest.json',m)
        with self.assertRaisesRegex(ValueError,'fixed defense binding'):r.verify_deck(deck,snap)

    def test_restart_reuses_only_verified_completion(self):
        attempt,snap=self.fixture();done=dict(fingerprint='pin',runtime_freeze=r.FREEZE,attempt=str(attempt),snapshot=str(snap),
                      verified_outputs={'proof':'same'},artifact_sha256={})
        with patch.object(r,'outputs',return_value={'proof':'same'}) as output:
            self.assertIs(r.completion_ok(done,{'fingerprint':'pin'},attempt.parent),done)
            self.assertEqual(output.call_count,1)
        with patch.object(r,'outputs',return_value={'proof':'changed'}):
            with self.assertRaisesRegex(ValueError,'changed'):r.completion_ok(done,{'fingerprint':'pin'},attempt.parent)

    def test_promotion_keeps_preliminary_and_pending_visual_label(self):
        done=dict(fingerprint='p',attempt='a',snapshot='s',verified_outputs={'checked':True,'snapshot':{'cutoff':{'est':'2026-12-01 06:02 EST'}},'deck':{'defense_snapshot':self.defense}},completed_at=1)
        r.promote(self.home,done);d=r.read(self.home/'latest.json')
        self.assertEqual(d['human_visual_review'],'pending');self.assertIn('preliminary',d['kind'])
        self.assertEqual(d['backup_status'],'not_uploaded_by_refresh')
        self.assertTrue(d['data_freshness']['behavior']['updated_by_this_refresh'])
        self.assertFalse(d['data_freshness']['defense']['updated_by_this_refresh'])
        self.assertEqual(d['data_freshness']['defense']['cutoff_est'],'2026-11-30 01:07 EST')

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
        def save_deck():
            ppt.save(p)
            (deck/'speaker_notes_zh.md').write_text('\n'.join('## '+str(i)+'. note\n'+s.notes_slide.notes_text_frame.text+'\n' for i,s in enumerate(ppt.slides,1)))
            m=dict(slides=10,speaker_notes=10,object_bounds='passed',data_snapshot=str(snap.resolve()),snapshot_sha256=r.sha(snap/'snapshot_manifest.json'),
                builder_sha256=r.sha(r.HERE/'build.py'),defense_evidence=self.deck_defense,input_sha256={},files={'agent_network_brief.pptx':r.sha(p)})
            (deck/'build_manifest.json').write_text(json.dumps(m))
        save_deck()
        with self.assertRaisesRegex(ValueError,'Chinese speaker notes'):r.verify_deck(deck,snap)
        for s in ppt.slides:s.notes_slide.notes_text_frame.text='中文逐页讲稿，合成测试内容。'*12
        save_deck();self.assertEqual(r.verify_deck(deck,snap)['notes'],10)
        note=deck/'speaker_notes_zh.md';note.write_text(note.read_text().replace('合成测试内容','不一致的内容',1))
        with self.assertRaisesRegex(ValueError,'embedded'):r.verify_deck(deck,snap)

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
Path(os.environ['NB32_REFRESH_READY_FILE']).write_text('ready')
Path(os.environ['TEST_STARTED']).write_text(str(os.getpid()))
if Path(os.environ['NB32_REFRESH_STOP_FILE']).stat().st_size:stop=True
while not stop:time.sleep(.01)
time.sleep(.4)
raise SystemExit(75)
''')
        text=(r.HERE/'refresh_worker.sh').read_text()
        text=text.replace(str(r.PYTHON),sys.executable).replace('scripts/agensh_network_behavior32_presentation/refresh.py',str(child))
        if early:text=text.replace('trap refresh_stop USR1 TERM','trap refresh_stop USR1 TERM\nkill -USR1 "$$"')
        worker=self.home/'worker.sh';worker.write_text(text)
        binhome=self.home/'bin';binhome.mkdir();ctl=binhome/'scontrol'
        ctl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TEST_REQUEUE"\n');ctl.chmod(0o755)
        env=os.environ.copy();env.update(PATH=str(binhome)+':'+env['PATH'],SLURM_JOB_ID='999999',NB32_REFRESH_SELF_REQUEUE='1',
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


class DefenseBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);r.STOP=False
        self.seal=dict(selection='synthetic selection',snapshot_cutoff_utc='2026-11-30T06:07:05.727741+00:00',
            joint_blocks=96,unique_bases=83,both_repetitions_complete_bases=13,unique_episodes=768,
            case_ids=['synthetic-'+str(i) for i in range(768)],block_ids=['block-'+str(i) for i in range(96)])
        r.write(self.home/'COHORT_SEALED.json',self.seal)
        (self.home/'method_outcomes.csv').write_text('synthetic,only\n')
        self.meta=dict(complete_registered_study=False,snapshot_cutoff_utc=self.seal['snapshot_cutoff_utc'],
            cohort={k:v for k,v in self.seal.items() if k not in {'case_ids','block_ids'}},
            cohort_seal_sha256=r.sha(self.home/'COHORT_SEALED.json'),
            output_sha256={n:r.sha(self.home/n) for n in ('COHORT_SEALED.json','method_outcomes.csv')})
        r.write(self.home/'manifest.json',self.meta)
    def tearDown(self):self.tmp.cleanup()

    def test_fixed_cohort_and_cutoff_are_preserved(self):
        with patch.object(r,'DEFENSE_MANIFEST_SHA',r.sha(self.home/'manifest.json')):
            proof=r.defense_snapshot(self.home)
        self.assertEqual(proof['cohort']['unique_episodes'],768)
        self.assertEqual(proof['snapshot_cutoff_est'],'2026-11-30 01:07 EST')
        self.assertFalse(proof['refreshed_by_driver'])

    def test_changed_summary_and_seal_are_refused(self):
        digest=r.sha(self.home/'manifest.json')
        with patch.object(r,'DEFENSE_MANIFEST_SHA',digest):
            (self.home/'method_outcomes.csv').write_text('changed')
            with self.assertRaisesRegex(ValueError,'input hash'):r.defense_snapshot(self.home)
            (self.home/'method_outcomes.csv').write_text('synthetic,only\n')
            (self.home/'COHORT_SEALED.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'input hash'):r.defense_snapshot(self.home)

    def test_different_manifest_cannot_silently_update_defense_snapshot(self):
        with self.assertRaisesRegex(ValueError,'Wrong fixed defense'):r.defense_snapshot(self.home)

    def test_pin_source_list_contains_all_three_fixed_defense_files(self):
        with patch.object(r,'core_sources',return_value={'source_sha256':{}}),patch.object(r,'DEFENSE_DATA',self.home):
            sources=set(r.source_paths())
        self.assertTrue({(self.home/n).resolve() for n in ('manifest.json','COHORT_SEALED.json','method_outcomes.csv')}<=sources)


if __name__=='__main__':unittest.main()
