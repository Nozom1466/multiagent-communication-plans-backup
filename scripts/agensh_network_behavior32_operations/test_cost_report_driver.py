"""CPU-only synthetic lifecycle tests; no scheduler calls or formal outcomes."""
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import cost_report_driver as d


class PinTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name)
        self.group=self.home/'group';self.group.mkdir();self.runtime=self.group/'runtime';self.runtime.mkdir()
        self.out=self.group/'cost';self.pin=self.home/'pin.json';self.repo=self.home/'repo';self.repo.mkdir()
        (self.runtime/'freeze.json').write_text('{"synthetic":true}')
        (self.runtime/'main_manifest.json').write_text('{"cases":[]}')
        self.code=self.home/'source.py';self.code.write_text('pass\n')
        self.stack=ExitStack()
        for key,value in dict(GROUP=self.group,RUNTIME=self.runtime,CORE=self.runtime/'analysis'/'main',ROOT=self.repo,
                              FREEZE=d.sha(self.runtime/'freeze.json'),STOP=False).items():
            self.stack.enter_context(patch.object(d,key,value))
        self.stack.enter_context(patch.object(d,'source_paths',return_value=[self.code]))
        self.stack.enter_context(patch.object(d,'environment',return_value={'synthetic':True}))
    def tearDown(self):self.stack.close();self.tmp.cleanup()

    def test_pin_binds_actual_source_runtime_paths_and_environment(self):
        pin=d.make_pin(self.pin,self.out)
        self.assertEqual(d.verify_pin(self.pin,pin['fingerprint'],self.out),pin)
        self.assertEqual(pin['registration_sha256'][str(self.runtime/'freeze.json')],d.FREEZE)
        with self.assertRaises(FileExistsError):d.make_pin(self.pin,self.out)

    def test_changed_source_and_registration_refused(self):
        pin=d.make_pin(self.pin,self.out);self.code.write_text('changed\n')
        with self.assertRaisesRegex(ValueError,'source changed'):d.verify_pin(self.pin,pin['fingerprint'],self.out)
        self.code.write_text('pass\n');(self.runtime/'main_manifest.json').write_text('{"cases":["foreign"]}')
        with self.assertRaisesRegex(ValueError,'manifest changed'):d.verify_pin(self.pin,pin['fingerprint'],self.out)

    def test_pin_cannot_be_retargeted_to_different_output(self):
        pin=d.make_pin(self.pin,self.out)
        with self.assertRaisesRegex(ValueError,'another corpus/output'):
            d.verify_pin(self.pin,pin['fingerprint'],self.group/'different')

    def test_output_must_be_outside_closed_runtime(self):
        with self.assertRaisesRegex(ValueError,'separate group'):d.make_pin(self.pin,self.runtime/'new-cost')
        with self.assertRaisesRegex(ValueError,'separate group'):d.make_pin(self.pin,self.repo/'new-cost')


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);self.out=self.home/'outputs'
        self.pinpath=self.home/'pin.json';self.pinpath.write_text('{"synthetic":true}')
        self.args=SimpleNamespace(source_pin=self.pinpath,expected_source_fingerprint='synthetic-pin',out=self.out)
        self.binding=dict(features=str(self.home/'features'),features_manifest_sha256='synthetic-feature-hash',
            analysis_certificate=str(self.home/'core.json'),analysis_certificate_sha256='synthetic-cert-hash',execution_freeze=d.FREEZE)
        self.pin={'paths':dict(features=self.binding['features'],manifest=str(self.home/'registration.json'),
            analysis_certificate=self.binding['analysis_certificate'])}
        self.stack=ExitStack();self.stack.enter_context(patch.object(d,'STOP',False))
        self.stack.enter_context(patch.dict(os.environ,{},clear=False));os.environ.pop('COST_REPORT_STOP_FILE',None)
        self.guard=self.stack.enter_context(patch.object(d,'verify_pin',return_value=self.pin))
        self.stack.enter_context(patch.object(d,'safe_output',side_effect=lambda p:Path(p).resolve()))
        self.core=self.stack.enter_context(patch.object(d,'core_binding',return_value=self.binding))
        self.validator=self.stack.enter_context(patch.object(d,'validate_outputs',side_effect=self.validate))
        self.stages=self.stack.enter_context(patch.object(d,'run_stage',side_effect=self.stage))
    def tearDown(self):self.stack.close();self.tmp.cleanup()

    def stage(self,command,attempt,name):
        home=attempt/name;home.mkdir()
        filename='cost_manifest.json' if name=='report' else 'cost_figure_manifest.json'
        (home/filename).write_text(json.dumps({'synthetic_fixture_only':True,'stage':name}))
        (attempt/(name+'.stdout.log')).write_text('synthetic CLI success\n')
        (attempt/(name+'.stderr.log')).write_text('')

    def validate(self,attempt,binding):
        result={}
        for folder,key,name in (('report','report_manifest','cost_manifest.json'),('figures','gallery_manifest','cost_figure_manifest.json')):
            p=attempt/folder/name
            if not p.is_file():raise ValueError('Incomplete synthetic output')
            result[key]=dict(path=str(p.resolve()),sha256=d.sha(p))
        return result

    def test_success_then_authenticated_reuse_runs_no_new_cli(self):
        result=d.run(self.args);self.assertEqual(result['status'],'cost_report_complete')
        self.assertEqual(self.stages.call_count,2)
        marker=d.read(self.out/'DONE.json');self.assertEqual(marker['completed_episodes'],12060)
        self.assertEqual(marker['backup_status'],'not_archived_or_uploaded_by_this_driver')
        self.stages.reset_mock();again=d.run(self.args)
        self.assertEqual(again['status'],'completed_output_verified');self.stages.assert_not_called()

    def test_partial_attempt_preserved_without_false_done_and_restart_new(self):
        def interrupted(command,attempt,name):
            self.stage(command,attempt,name)
            raise d.Interrupted('synthetic preemption')
        self.stages.side_effect=interrupted
        with self.assertRaises(d.Interrupted):d.run(self.args)
        self.assertFalse((self.out/'DONE.json').exists())
        old=next(self.out.glob('attempt-*'));self.assertEqual(d.read(old/'status.json')['phase'],'interrupted_preserved')
        self.assertTrue((old/'report'/'cost_manifest.json').exists())
        self.stages.side_effect=self.stage;d.run(self.args)
        self.assertEqual(len(list(self.out.glob('attempt-*'))),2)
        self.assertEqual(d.read(old/'status.json')['phase'],'interrupted_preserved')

    def test_source_change_after_cli_preserves_attempt_and_prevents_done(self):
        self.guard.side_effect=[self.pin,self.pin,ValueError('changed source')]
        with self.assertRaisesRegex(ValueError,'changed source'):d.run(self.args)
        self.assertFalse((self.out/'DONE.json').exists())
        self.assertEqual(d.read(next(self.out.glob('attempt-*'))/'status.json')['phase'],'failed_preserved')

    def test_complete_attempt_before_marker_is_recovered_not_rerun(self):
        d.run(self.args);marker=d.read(self.out/'DONE.json');(self.out/'DONE.json').unlink()
        self.stages.reset_mock();again=d.run(self.args)
        self.assertEqual(again['status'],'completed_attempt_recovered');self.stages.assert_not_called()
        self.assertEqual(d.read(self.out/'DONE.json'),marker)

    def test_changed_complete_output_is_a_hard_hold(self):
        d.run(self.args);marker=d.read(self.out/'DONE.json')
        Path(marker['outputs']['report_manifest']['path']).write_text('changed')
        self.stages.reset_mock()
        with self.assertRaisesRegex(ValueError,'binding changed'):d.run(self.args)
        self.stages.assert_not_called()

    def test_incomplete_core_never_creates_output_or_runs_cli(self):
        self.core.side_effect=ValueError('Core has only 12059 episodes')
        with self.assertRaisesRegex(ValueError,'12059'):d.run(self.args)
        self.assertFalse(self.out.exists());self.stages.assert_not_called()

    def test_partial_gallery_fails_validation_without_done(self):
        def incomplete(command,attempt,name):
            if name=='report':self.stage(command,attempt,name)
        self.stages.side_effect=incomplete
        with self.assertRaisesRegex(ValueError,'Incomplete synthetic'):d.run(self.args)
        self.assertFalse((self.out/'DONE.json').exists())


class InterruptAndWorkerTests(unittest.TestCase):
    def test_startup_stop_marker_returns_75_before_pin_or_data_reads(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'stop';p.write_text('stop\n')
            env=dict(os.environ,COST_REPORT_STOP_FILE=str(p))
            result=subprocess.run([sys.executable,str(Path(d.__file__))],env=env,timeout=10,capture_output=True)
            self.assertEqual(result.returncode,75,result.stderr.decode())

    def test_real_signal_terminates_and_reaps_active_cli(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);ready=home/'child.pid'
            child=f'import os,time; from pathlib import Path; Path({str(ready)!r}).write_text(str(os.getpid())); time.sleep(60)'
            harness=f'''import sys,signal
from pathlib import Path
sys.path.insert(0,{str(d.HERE)!r})
import cost_report_driver as d
signal.signal(signal.SIGUSR1,d.stop)
try:
 d.run_stage([sys.executable,'-c',{child!r}],Path({str(home)!r}),'probe')
except d.Interrupted:
 sys.exit(75)
'''
            proc=subprocess.Popen([sys.executable,'-c',harness],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                until=time.monotonic()+10
                while not ready.exists() and time.monotonic()<until and proc.poll() is None:time.sleep(.02)
                self.assertTrue(ready.exists(),'Real CLI did not reach startup')
                pid=int(ready.read_text());start=time.monotonic();os.kill(proc.pid,signal.SIGUSR1)
                stdout,stderr=proc.communicate(timeout=8)
                self.assertEqual(proc.returncode,75,stderr.decode());self.assertLess(time.monotonic()-start,3)
                with self.assertRaises(ProcessLookupError):os.kill(pid,0)
            finally:
                if proc.poll() is None:proc.kill();proc.wait()

    def worker(self,code,array=False):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);fake=home/'fake-python';fake.write_text('#!/bin/bash\nexit '+str(code)+'\n');fake.chmod(0o700)
            control=home/'scontrol';calls=home/'calls';control.write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "'+str(calls)+'"\n');control.chmod(0o700)
            worker=home/'worker.sh';worker.write_text((d.HERE/'cost_report_worker.sh').read_text().replace(str(d.PAPER_PYTHON),str(fake)))
            env=dict(os.environ,PATH=str(home)+os.pathsep+os.environ['PATH'],SLURM_JOB_ID='12345',TMPDIR=td,
                     COST_REPORT_SELF_REQUEUE='1')
            if array:env['SLURM_ARRAY_JOB_ID']='99'
            else:env.pop('SLURM_ARRAY_JOB_ID',None)
            result=subprocess.run(['bash',str(worker)],env=env,capture_output=True,timeout=10)
            return result.returncode,calls.read_text() if calls.exists() else ''

    def test_worker_requeues_only_75_and_only_own_scalar_job(self):
        self.assertEqual(self.worker(75),(0,'requeue 12345\n'))
        self.assertEqual(self.worker(1),(1,''))
        self.assertEqual(self.worker(0),(0,''))
        self.assertEqual(self.worker(75,array=True),(2,''))

    def test_worker_multiple_signals_waits_for_cleanup_and_preserves_75(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);ready=home/'child.pid';calls=home/'calls'
            child=home/'fake-python'
            child.write_text(f'''#!{sys.executable}
import os,signal,time
from pathlib import Path
stopped=False
def stop(*unused):
 global stopped
 stopped=True
signal.signal(signal.SIGUSR1,stop)
signal.signal(signal.SIGTERM,stop)
Path(os.environ['COST_REPORT_READY_FILE']).write_text('ready\\n')
Path({str(ready)!r}).write_text(str(os.getpid()))
while not stopped:time.sleep(.01)
time.sleep(.7)
raise SystemExit(75)
''');child.chmod(0o700)
            control=home/'scontrol';control.write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "'+str(calls)+'"\n');control.chmod(0o700)
            worker=home/'worker.sh';worker.write_text((d.HERE/'cost_report_worker.sh').read_text().replace(str(d.PAPER_PYTHON),str(child)))
            env=dict(os.environ,PATH=str(home)+os.pathsep+os.environ['PATH'],SLURM_JOB_ID='12345',TMPDIR=td,
                     COST_REPORT_SELF_REQUEUE='1');env.pop('SLURM_ARRAY_JOB_ID',None)
            proc=subprocess.Popen(['bash',str(worker)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                until=time.monotonic()+10
                while not ready.exists() and time.monotonic()<until and proc.poll() is None:time.sleep(.01)
                self.assertTrue(ready.exists(),'Worker child did not reach signal-ready state')
                pid=int(ready.read_text());start=time.monotonic()
                for delay,sig in ((0,signal.SIGUSR1),(.15,signal.SIGTERM),(.35,signal.SIGUSR1)):
                    time.sleep(delay);os.kill(proc.pid,sig)
                stdout,stderr=proc.communicate(timeout=5)
                self.assertEqual(proc.returncode,0,stderr.decode())
                self.assertGreaterEqual(time.monotonic()-start,.65)
                self.assertEqual(calls.read_text(),'requeue 12345\n')
                with self.assertRaises(ProcessLookupError):os.kill(pid,0)
            finally:
                if proc.poll() is None:proc.kill();proc.wait()

    def test_repeated_signal_before_subshell_spawn_waits_for_python_readiness(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);calls=home/'calls';control=home/'scontrol'
            control.write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "'+str(calls)+'"\n');control.chmod(0o700)
            source=(d.HERE/'cost_report_worker.sh').read_text()
            self.assertEqual(source.count('trap cost_stop USR1 TERM'),1)
            worker=home/'early-worker.sh'
            worker.write_text(source.replace('trap cost_stop USR1 TERM',
                'trap cost_stop USR1 TERM\nkill -USR1 "$$"'))
            env=dict(os.environ,PATH=str(home)+os.pathsep+os.environ['PATH'],SLURM_JOB_ID='12345',TMPDIR=td,
                     COST_REPORT_SELF_REQUEUE='1');env.pop('SLURM_ARRAY_JOB_ID',None)
            for repeat in range(12):
                result=subprocess.run(['bash',str(worker)],env=env,capture_output=True,timeout=10)
                self.assertEqual(result.returncode,0,f'early signal iteration {repeat}: '+result.stderr.decode())
            self.assertEqual(calls.read_text().splitlines(),['requeue 12345']*12)
            self.assertEqual(list(home.glob('nb32-cost-*.??????')),[])


if __name__=='__main__':unittest.main()
