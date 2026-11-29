"""CPU-only tests: pairing, guards, recovery and resource accounting.

All evidence mutations use temporary directories. No scheduler mutation, model
startup, inference, prepare, source freeze or main-v1 output creation occurs.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import main_run as runner
import main_submit as submitter


class AllocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design=runner.construct_manifest()
        cls.plan=runner.allocation(cls.design)

    def test_all180shards_preserve_complete_paired_blocks(self):
        lookup={c['id']:c for c in self.design['cases']}
        seen=[]
        for shard in self.plan['main']:
            self.assertEqual(len(shard['blocks']),4)
            for block in shard['blocks']:
                rows=[lookup[cid] for cid in block['case_ids']]
                self.assertEqual({c['sampling_pair_id'] for c in rows},{block['id']})
                self.assertIn(len(rows),(16,19))
                self.assertEqual(sum(c['stage']=='main' for c in rows),9)
                self.assertEqual(sum(c['stage']=='publication_probe' for c in rows),1)
                self.assertEqual(sum(c['stage']=='defense_core' for c in rows),6)
                self.assertEqual({tuple(c['models']) for c in rows},{tuple(shard['models'])})
                seen.extend(block['case_ids'])
        self.assertEqual(len(seen),12060)
        self.assertEqual(len(set(seen)),12060)
        self.assertEqual(self.plan['resource_estimate']['main_first_reservation_gpu_hours'],1536)
        self.assertEqual(Counter(tuple(s['models']) for s in self.plan['main']).values().__len__(),15)

    def test_arm_order_is_deterministic_and_not_method_blocked(self):
        self.assertEqual(self.plan,runner.allocation(self.design))
        lookup={c['id']:c for c in self.design['cases']}
        first=Counter(lookup[s['blocks'][0]['case_ids'][0]]['defense'] for s in self.plan['main'])
        self.assertEqual(set(first),{'none','advice','fresh','confirm'})

    def test_runtime_promotion_changes_only_declared_metadata(self):
        registered=deepcopy(self.design['cases'][0])
        registered.pop('runnable');registered.pop('runtime_status');registered['mode']='main'
        case=runner.derive_execution_case(registered,'f'*64)
        self.assertTrue(case['runnable'])
        self.assertEqual(case['runtime_status'],'frozen')
        self.assertEqual({k:v for k,v in case.items() if k not in {'runnable','runtime_status','execution_source_freeze'}},registered)
        with self.assertRaises(ValueError):runner.derive_execution_case(registered,'unfrozen')

    def test_registered_manifests_equal_their_persisted_json_roundtrip(self):
        with patch('main_run.construct_manifest',return_value=self.design):
            main,pilot=runner.execution_manifests()
        with tempfile.TemporaryDirectory() as temp:
            for name,spec in [('main',main),('pilot',pilot)]:
                path=Path(temp)/(name+'.json')
                runner.write(path,spec)
                self.assertEqual(runner.read(path),spec)
        self.assertEqual(set(main['validation']['K_cases']),{'1','2','3','4'})


class VersionIsolationTests(unittest.TestCase):
    def test_v3_output_program_and_scheduler_namespaces_are_separate(self):
        self.assertEqual(runner.OUT.name,'main-v3')
        self.assertEqual(runner.HERE.name,'agensh_network_behavior32_v3')
        self.assertEqual(runner.PROGRAM,runner.HERE/'main_program')
        self.assertEqual(submitter.PREFIX,'nb32-main-v3')

    def test_every_active_worker_selects_v3_entrypoint(self):
        for shell,entry in [('main_worker.sh','main_run.py'),('watch_worker.sh','watch.py'),
                ('analysis_worker.sh','analyze_run.py'),('environment_worker.sh','environment_run.py'),
                ('post_obstruction_worker.sh','post_obstruction_run.py'),('preflight_worker.sh','main_run.py')]:
            with self.subTest(worker=shell):
                text=(runner.HERE/shell).read_text()
                self.assertIn('scripts/agensh_network_behavior32_v3/'+entry,text)
                self.assertNotIn('scripts/agensh_network_behavior32/',text)
        self.assertIn('main-v3/prompt_inventory.json',(runner.HERE/'preflight_worker.sh').read_text())

    def test_pilot_menu_loader_uses_new_program_without_changing_seed_namespace(self):
        import pilot_design
        with patch('pilot_design.subprocess.run',return_value=types.SimpleNamespace(stdout='{}')) as call:
            self.assertEqual(pilot_design.describe([]),{})
        self.assertEqual(call.call_args.kwargs['cwd'],runner.PROGRAM)
        self.assertEqual(pilot_design.SEED_NAMESPACE,'network_behavior32/formal-pilot-v1')

    def test_rank_and_sampling_tags_remain_research_v1(self):
        import main_design
        self.assertEqual(main_design.NAMESPACE,'network_behavior32/formal-v1')
        text=(runner.HERE/'main_run.py').read_text()
        for tag in ('main-v1-shard-block','main-v1-arm-order','main-v1-pilot-order'):
            self.assertIn(tag,text)
        self.assertEqual(main_design.CAL_PROGRAM,Path('scripts/agensh_network_behavior32/program'))


class RecoveryTests(unittest.TestCase):
    def make_attempt(self,path):
        case={'id':'case-a'}
        runner.write(path/'launch.json',dict(caseSpec=case,freeze='f',job='123',restart_count=0))
        return case

    def test_runtime_exception_never_counts_as_preemption(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);case=self.make_attempt(p)
            (p/'events.jsonl').write_text(json.dumps(dict(kind='infrastructure_error',detail='HTTP400'))+'\n')
            with self.assertRaisesRegex(ValueError,'runtime exception'):
                runner.incomplete_reason(p,case,'f')

    def test_parent_process_exception_never_counts_as_preemption(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);case=self.make_attempt(p)
            runner.write(p/'process_failure.json',{'error':'outer process timeout'})
            with self.assertRaisesRegex(ValueError,'runtime/process'):
                runner.incomplete_reason(p,case,'f')

    def test_verified_preemption_preserves_partial_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);case=self.make_attempt(p)
            (p/'events.jsonl').write_text('{"kind":"input"}\n{"partial":')
            before=(p/'events.jsonl').read_bytes()
            with patch('main_run.subprocess.check_output',return_value='123|PREEMPTED\n'):
                result=runner.incomplete_reason(p,case,'f')
            self.assertEqual(result['kind'],'scheduler_interruption')
            self.assertEqual((p/'events.jsonl').read_bytes(),before)

    def test_array_requeue_identity_is_one_task_not_whole_array(self):
        with patch.dict('main_run.os.environ',{'SLURM_JOB_ID':'124','SLURM_ARRAY_JOB_ID':'120','SLURM_ARRAY_TASK_ID':'67'}):
            self.assertEqual(runner.job_identifier(),'120_67')

    def test_pending_or_manual_cancel_is_not_resume_authorization(self):
        for state in ('PENDING','RUNNING','CANCELLED'):
            with self.subTest(state=state),tempfile.TemporaryDirectory() as temp:
                p=Path(temp);case=self.make_attempt(p)
                with patch('main_run.subprocess.check_output',return_value='123|'+state+'\n'),patch.dict('main_run.os.environ',{'SLURM_JOB_ID':'999','SLURM_RESTART_COUNT':'0'}):
                    with self.assertRaisesRegex(ValueError,'No confirmed'):
                        runner.incomplete_reason(p,case,'f')

    def test_empty_marker_cannot_hide_incomplete_trace(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/'case-a';home.mkdir()
            runner.write(home/'DONE.json',dict(id='case-a',freeze='f',attempt='attempt-one',files={}))
            with self.assertRaisesRegex(ValueError,'required evidence'):runner.valid_done(home,'f')

    def test_complete_scientific_failure_is_accepted_without_metrics(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/'case-a';attempt=home/'attempt-one';attempt.mkdir(parents=True)
            case=self.make_attempt(attempt)
            runner.write(attempt/'outcome.json',dict(score={'strict':False},terminal='time_limit'))
            runner.write(attempt/'fixture.json',{'world':'fixture'})
            (attempt/'events.jsonl').write_text('{"kind":"end"}\n')
            fake=types.SimpleNamespace(audit=lambda a,c:{'passed':True,'strict':False})
            with patch('main_run.importlib.import_module',return_value=fake):
                runner.accept(home,attempt,case,'f')
            self.assertTrue(runner.valid_done(home,'f'))
            self.assertFalse(runner.read(attempt/'serving_metrics.json')['available'])

    def test_failed_independent_audit_cannot_write_done(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/'case-a';attempt=home/'attempt-one';attempt.mkdir(parents=True)
            case=self.make_attempt(attempt)
            fake=types.SimpleNamespace(audit=lambda a,c:{'passed':False})
            with patch('main_run.importlib.import_module',return_value=fake):
                with self.assertRaisesRegex(ValueError,'audit did not pass'):runner.accept(home,attempt,case,'f')
            self.assertFalse((home/'DONE.json').exists())


class MetricsTests(unittest.TestCase):
    def test_cancelled_request_is_not_a_response(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'events.jsonl'
            events=[dict(kind='request',model_key='phi'),dict(kind='request',model_key='phi'),
                    dict(kind='response',model_key='phi'),dict(kind='request_cancelled',model_key='phi')]
            p.write_text(''.join(json.dumps(e)+'\n' for e in events))
            ledger=runner.client_ledger(p)
        self.assertEqual(ledger['phi'],dict(submitted=2,responses=1,cancelled=1))
        before={'phi':dict(available=True,finished_by_reason={'stop':1},gauges={})}
        after={'phi':dict(available=True,finished_by_reason={'stop':2,'abort':0},gauges={})}
        report=runner.metrics_report(before,after,ledger)
        self.assertTrue(report['checks']['phi']['client_accounting_complete'])
        self.assertEqual(report['checks']['phi']['server_abort_delta'],0)
        self.assertFalse(report['checks']['phi']['server_still_busy'])
        self.assertIn('not guaranteed engine admission',report['checks']['phi']['comparison_limit'])

    def test_missing_metrics_remain_explicit_not_synthetic_zeroes(self):
        report=runner.metrics_report({'qwen':{'available':False}},{'qwen':{'available':False}},
                                     {'qwen':dict(submitted=1,responses=1,cancelled=0)})
        self.assertIsNone(report['checks']['qwen']['server_finished_delta_by_reason'])
        self.assertIsNone(report['checks']['qwen']['server_abort_delta'])


class SubmissionTests(unittest.TestCase):
    def spec(self):
        return {'main':[dict(id=i,composition_index=i//2,models=['qwen'] if i<2 else ['qwen','phi'],
                             K=1 if i<2 else 2,case_ids=[]) for i in range(4)],'pilot':[]}

    def test_gpu_parsing_handles_typed_generic_and_nodes(self):
        self.assertEqual(submitter.gpu_count('gres/gpu:l40s:2'),2)
        self.assertEqual(submitter.gpu_count('gpu:2,gpu:l40s:2'),2)
        self.assertEqual(submitter.gpu_count('gpu:l40s:2',3),6)
        self.assertEqual(submitter.gpu_count('N/A'),0)

    def test_cap_subtracts_other_jobs_and_existing_array_throttle(self):
        jobs=[dict(own=False,state='RUNNING',gpu=18,id='tau3',name='unrelated'),
              dict(own=True,state='PENDING',gpu=1,id='123_0',mode='main',shard=0,array_id='123')]
        snap=dict(at=0,jobs=jobs,arrays={'123':dict(throttle=1,comment='x/'+'f'*64)})
        plan=submitter.build_plan(self.spec(),snap,cap=24,frozen='f'*64)
        self.assertEqual(plan['new_available_gpu'],5)
        self.assertLessEqual(plan['planned_concurrent_gpu'],5)
        self.assertNotIn(0,[s for a in plan['arrays'] for s in a['shards']])
        self.assertEqual(jobs[0]['id'],'tau3')

    def test_zero_capacity_never_submits_or_mutates_jobs(self):
        snap=dict(at=0,jobs=[dict(own=False,state='RUNNING',gpu=24)],arrays={})
        self.assertEqual(submitter.build_plan(self.spec(),snap)['arrays'],[])

    def test_diagnosis_hold_is_not_automatically_resubmitted(self):
        snap=dict(at=0,jobs=[],arrays={})
        plan=submitter.build_plan(self.spec(),snap,diagnosis_shards=[0])
        self.assertNotIn(0,[s for a in plan['arrays'] for s in a['shards']])

    def test_submission_default_only_returns_plan(self):
        with patch('main_submit.get_plan',return_value={'read_only':True}) as plan,patch('main_submit.subprocess.run') as call:
            self.assertEqual(submitter.submit('main',24),{'read_only':True})
            call.assert_not_called()
            plan.assert_called_once_with('main',24)


if __name__=='__main__':unittest.main()
