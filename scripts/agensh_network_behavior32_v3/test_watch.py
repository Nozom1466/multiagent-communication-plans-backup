"""External-controller tests; all files and scheduler actions are isolated fakes."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import main_submit
from watch import Controller,scheduler_fingerprint


class Backend:
    def __init__(self,out):
        self.OUT=out;self.valid_calls=0;self.certify_calls=0;self.final_calls=0
        self.gate_fails=False;self.source_fails=False
    @staticmethod
    def read(path):return json.loads(Path(path).read_text())
    @staticmethod
    def write(path,value):
        path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(value,sort_keys=True))
    @staticmethod
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def verify_freeze(self):
        if self.source_fails:raise ValueError('Frozen source mismatch')
        return self.sha(self.OUT/'freeze.json')
    def verify_model_certificate(self):pass
    def valid_done(self,home,frozen):
        self.valid_calls+=1
        if not self.read(home/'DONE.json').get('valid'):raise ValueError('Evidence corrupted')
        return True
    def certify(self):
        self.certify_calls+=1
        if self.gate_fails:
            self.write(self.OUT/'pilot_diagnostic_failure.json',{'passed':False})
            raise ValueError('Pilot interface gate failed')
        self.write(self.OUT/'pilot_certificate.json',dict(passed=True,freeze=self.verify_freeze()))
        return {'passed':True}
    def verify_pilot_certificate(self,frozen):
        cert=self.read(self.OUT/'pilot_certificate.json')
        if not cert.get('passed') or cert.get('freeze')!=frozen:raise ValueError('Stale pilot certificate')
    def status(self,mode):
        self.final_calls+=1
        return dict(mode=mode,complete=2,registered=2)


class Submitter:
    def __init__(self):
        self.snapshot=dict(at=0,jobs=[],arrays={});self.calls=[];self.failure=None;self.last_plan=None
    def scheduler_snapshot(self):
        if self.failure:raise self.failure
        return self.snapshot
    def build_plan(self,*args):
        self.last_plan=main_submit.build_plan(*args)
        return self.last_plan
    def submit(self,mode,cap,execute=False):
        self.calls.append(dict(mode=mode,execute=execute,arrays=self.last_plan['arrays']))
        return dict(read_only=False,records=self.last_plan['arrays'])


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.out=Path(self.temp.name)/'study';self.out.mkdir()
        self.backend=Backend(self.out);self.submitter=Submitter();self.now=1000
        self.backend.write(self.out/'freeze.json',{'frozen':True})
        plan={}
        for mode,prefix in [('pilot','p'),('main','m')]:
            cases=[dict(id=prefix+str(i)) for i in range(2)]
            self.backend.write(self.out/(mode+'_manifest.json'),{'cases':cases})
            plan[mode]=[dict(id=i,composition_index=0,K=1,models=['qwen'],case_ids=[c['id']]) for i,c in enumerate(cases)]
        self.backend.write(self.out/'allocation_plan.json',plan)
        self.controller=Controller(self.out,backend=self.backend,submitter=self.submitter,clock=lambda:self.now)
    def done(self,mode,index):
        prefix='p' if mode=='pilot' else 'm'
        self.backend.write(self.out/mode/'episodes'/(prefix+str(index))/'DONE.json',{'valid':True})
    def certificate(self):self.backend.certify()

    def test_default_observation_never_submits_or_certifies(self):
        self.controller.step()
        self.assertFalse(self.submitter.calls)
        self.done('pilot',0);self.done('pilot',1)
        self.controller.step()
        self.assertEqual(self.backend.certify_calls,0)
        self.assertFalse(self.controller.state_dir.exists())

    def test_unchanged_marker_cache_avoids_rehashing_raw_evidence(self):
        self.done('pilot',0)
        self.controller.step();calls=self.backend.valid_calls
        self.controller.step()
        self.assertEqual(self.backend.valid_calls,calls)
        path=self.out/'pilot/episodes/p0/DONE.json'
        self.backend.write(path,dict(valid=True,changed=True))
        self.controller.step()
        self.assertEqual(self.backend.valid_calls,calls+1)

    def test_submit_is_throttled_until_fingerprint_change_or15minutes(self):
        self.controller.step(execute=True)
        self.now+=60;self.controller.step(execute=True)
        self.assertEqual(len(self.submitter.calls),1)
        self.now+=900;self.controller.step(execute=True)
        self.assertEqual(len(self.submitter.calls),2)
        self.submitter.snapshot['jobs']=[dict(id='other',name='untouched',state='RUNNING',gpu=1,own=False)]
        self.now+=1;self.controller.step(execute=True)
        self.assertEqual(len(self.submitter.calls),3)

    def test_no_expensive_submit_when_cached_plan_has_no_capacity(self):
        self.submitter.snapshot['jobs']=[dict(id='tau3',name='untouched',state='RUNNING',gpu=24,own=False)]
        self.controller.step(execute=True)
        self.assertFalse(self.submitter.calls)
        self.assertEqual(self.submitter.snapshot['jobs'][0]['id'],'tau3')

    def test_pilot_failure_is_persistent_hold_not_repeated_certification(self):
        self.done('pilot',0);self.done('pilot',1);self.backend.gate_fails=True
        self.controller.step(execute=True)
        self.now+=1800
        result=self.controller.step(execute=True)
        self.assertEqual(result['status'],'hold_pilot_diagnostics')
        self.assertEqual(self.backend.certify_calls,1)
        self.assertFalse(self.submitter.calls)

    def test_successful_pilot_certificate_enables_main_only_after_validation(self):
        self.done('pilot',0);self.done('pilot',1)
        self.assertEqual(self.controller.step(execute=True)['status'],'pilot_certified')
        self.controller.step(execute=True)
        self.assertEqual(self.submitter.calls[-1]['mode'],'main')

    def test_existing_stale_certificate_cannot_authorize_main(self):
        self.backend.write(self.out/'pilot_certificate.json',dict(passed=True,freeze='stale'))
        result=self.controller.step(execute=True)
        self.assertEqual(result['status'],'submission_diagnosis')
        self.assertFalse(self.submitter.calls)

    def test_diagnosed_shard_is_preserved_while_other_shard_can_run(self):
        diagnosis=self.out/'pilot/shards/0/diagnosis_required.json'
        self.backend.write(diagnosis,{'error':'observed runtime failure'})
        self.controller.step(execute=True)
        self.assertTrue(diagnosis.exists())
        self.assertEqual(len(self.submitter.calls),1)
        submitted=[s for a in self.submitter.calls[0]['arrays'] for s in a['shards']]
        self.assertEqual(submitted,[1])

    def test_duplicate_observation_exception_is_logged_once(self):
        self.submitter.failure=RuntimeError('scheduler query failed')
        self.controller.step(execute=True);self.controller.step(execute=True)
        errors=self.controller.state['errors']
        self.assertEqual(len(errors),1)
        self.assertEqual(next(iter(errors.values()))['count'],2)
        lines=(self.controller.state_dir/'events.jsonl').read_text().splitlines()
        self.assertEqual(sum(json.loads(line)['kind']=='distinct_exception' for line in lines),1)

    def test_same_job_count_with_different_array_task_changes_fingerprint(self):
        a=dict(at=0,jobs=[dict(id='12_1',mode='main',shard=1,state='PENDING')],arrays={})
        b=dict(at=1,jobs=[dict(id='12_2',mode='main',shard=2,state='PENDING')],arrays={})
        self.assertNotEqual(scheduler_fingerprint(a),scheduler_fingerprint(b))

    def test_complete_marker_count_requires_final_authoritative_audit(self):
        self.certificate()
        self.done('main',0);self.done('main',1)
        observed=self.controller.step()
        self.assertEqual(observed['status'],'all_main_markers_present_verification_pending')
        self.assertEqual(self.backend.final_calls,0)
        result=self.controller.step(execute=True)
        self.assertEqual(result['status'],'execution_complete_verified')
        self.assertEqual(self.backend.final_calls,1)

    def test_global_source_failure_never_submits(self):
        self.backend.source_fails=True
        result=self.controller.step(execute=True)
        self.assertEqual(result['status'],'submission_diagnosis')
        self.assertFalse(self.submitter.calls)


if __name__=='__main__':unittest.main()
