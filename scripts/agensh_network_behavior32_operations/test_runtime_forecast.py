import copy
from pathlib import Path
import sys
import json
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime_forecast as m


def pilot_fixture():
    case = dict(id='p', models=['qwen'], K=1, world='w', bad_count=1, defense='none')
    marker = dict(id='p', accepted_at=1011, freeze='f'*64)
    execution_case = {**case, 'runnable': True, 'runtime_status': 'frozen', 'execution_source_freeze': marker['freeze']}
    launch = dict(caseSpec=execution_case, freeze=marker['freeze'], began=1000, job='3_0', numeric_job_id='4', host='h')
    # Legitimate deadline + cancellation/cleanup overhead is retained.
    outcome = dict(caseSpec=execution_case, elapsed=901.1, runtime=dict(episode_seconds=900), episode_deadline_ms=900100,
        modelRequests=10, modelResponses=9, modelCancelledRequests=1, watchdogExpired=True,
        state={'FORBIDDEN_SCIENCE': True}, score={'FORBIDDEN_SCIENCE': True})
    marker['accepted_at'] = 1902
    audit = dict(case_id='p', passed=True, independent=True, partial_score='FORBIDDEN_SCIENCE')
    return case, marker, launch, outcome, audit, {}


def forecast_fixture():
    rows = []
    starts = []
    for models in [(x,) for x in m.MODELS] + [m.MODELS]:
        starts.append(dict(models=list(models), allocation_to_ready_seconds=100))
        for policy in m.POLICIES:
            for i in range(4):
                rows.append(dict(case_id='-'.join(models)+'-'+policy+'-'+str(i), models=list(models), defense=policy, active_seconds=50 if len(models)==1 else 25,
                    episode_setup_seconds=1, external_prepare_metrics_audit_seconds=1,
                    accepted_evidence_bytes=1000))
    snap = dict(accepted_pilots=80, complete=True, pilots=rows, starts=starts,
        scheduler=dict(cap_gpu=24, max_study_slots_if_other_jobs_persist=23),
        cutoff_utc='fixed', coverage=[], limitations=[])
    main = dict(cases=[dict(id=str(i), models=['qwen'], K=1, defense='none',
        model_by_role={str(j): 'qwen' for j in range(32)}) for i in range(12060)])
    plan = dict(main=[dict(id=0, models=['qwen'], K=1, case_ids=[c['id'] for c in main['cases']])])
    return snap, main, plan


class OperationalTests(unittest.TestCase):
    def test_only_operational_fields_and_cancelled_tokens_not_invented(self):
        result = m.timing_row(*pilot_fixture())
        self.assertNotIn('state', result)
        self.assertNotIn('score', result)
        self.assertNotIn('FORBIDDEN_SCIENCE', str(result))
        self.assertEqual(result['cancelled'], 1)
        self.assertGreater(result['active_seconds'], 900)
        self.assertIsNone(result['operational_metrics'][0]['server_counter_deltas']['prompt_tokens_total'])

    def test_invalid_registration_or_request_accounting_refused(self):
        f = list(pilot_fixture())
        f[2]['caseSpec'] = {**f[0], 'bad_count': 0}
        with self.assertRaisesRegex(ValueError, 'Registered'): m.timing_row(*f)
        f = list(pilot_fixture()); f[3]['modelRequests'] = 11
        with self.assertRaisesRegex(ValueError, 'request accounting'): m.timing_row(*f)

    def test_metric_exact_names_not_histogram_buckets(self):
        before = 'vllm:prompt_tokens_total{engine="0"} 100\nvllm:request_queue_time_seconds_sum{} 5\nvllm:request_queue_time_seconds_count{} 2'
        after = 'vllm:prompt_tokens_total{engine="0"} 120\nvllm:request_queue_time_seconds_sum{} 11\nvllm:request_queue_time_seconds_count{} 5\nvllm:request_queue_time_seconds_bucket{le="1"} 99'
        data = dict(before={'qwen': dict(available=True, selected_prometheus_text=before)},
            after={'qwen': dict(available=True, selected_prometheus_text=after)})
        row = m.metric_deltas(data, ['qwen'])[0]
        self.assertEqual(row['server_counter_deltas']['prompt_tokens_total'], 20)
        self.assertEqual(row['mean_observed_server_queue_seconds'], 2)
        self.assertIsNone(row['server_counter_deltas']['generation_tokens_total'])
        self.assertEqual(m.metric_values('vllm:e2e_request_latency_seconds_sum{} 4')['e2e_request_latency_seconds_sum'], 4)

    def test_counter_reset_null_not_negative_or_zero(self):
        data = dict(before={'phi': dict(available=True, selected_prometheus_text='vllm:prompt_tokens_total{} 50')},
            after={'phi': dict(available=True, selected_prometheus_text='vllm:prompt_tokens_total{} 4')})
        self.assertIsNone(m.metric_deltas(data, ['phi'])[0]['server_counter_deltas']['prompt_tokens_total'])

    def test_running_other_jobs_reduce_user_cap_without_gpu_double_count(self):
        raw = '1_0|ours|RUNNING|gpu:4,gpu:l40s:4|1|preempt_qos\n2|other|RUNNING|gpu:l40s:1|1|preempt_qos\n3|wait|PENDING|gpu:l40s:8|1|preempt_qos'
        q = m.user_queue(raw, {'1'})
        self.assertEqual(q['study_running_gpu_estimate'], 4)
        self.assertEqual(q['other_user_owned_running_gpu_estimate'], 1)
        self.assertEqual(q['max_study_slots_if_other_jobs_persist'], 23)

    def test_resume_query_keeps_original_output_without_scheduler_call(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root)/'source'; source.mkdir(); dest = Path(root)/'dest'; dest.mkdir()
            (source/'q.stdout').write_text('closed\n'); (source/'q.stderr').write_text('')
            record = dict(command=['read-only'], returncode=0, stdout_sha256=m.sha(source/'q.stdout'))
            (source/'q.query.json').write_text(json.dumps(record))
            with patch.object(m.subprocess, 'run', side_effect=AssertionError('No new query')):
                raw, actual = m.capture_query(['read-only'], dest, 'q', source)
                self.assertEqual(raw, 'closed\n'); self.assertEqual(actual, record)
                with self.assertRaisesRegex(ValueError, 'Different'):
                    m.capture_query(['different'], dest, 'q', source)


class ForecastTests(unittest.TestCase):
    def test_partial_refused_without_explicit_ack_and_missing_cells_never_imputed(self):
        s, main, plan = forecast_fixture(); s['accepted_pilots'] = 79; s['complete'] = False
        with self.assertRaisesRegex(ValueError, 'Incomplete'): m.forecast(s, main, plan)
        s['pilots'] = [r for r in s['pilots'] if not (r['models'] == ['phi'] and r['defense'] == 'none')]
        s['accepted_pilots'] = len(s['pilots'])
        with self.assertRaisesRegex(ValueError, 'Missing composition'): m.forecast(s, main, plan, True)

    def test_startup_consumes_each_allocation_and_critical_path(self):
        s, main, plan = forecast_fixture()
        result = m.forecast(s, main, plan)
        sh = result['shards'][0]['scenarios']['central']
        import math
        self.assertEqual(sh['minimum_allocations_ignoring_interrupted_current_case_loss'], math.ceil(12060*52/(14280-100)))
        self.assertEqual(sh['occupied_seconds_with_starts'], sh['work_seconds']+100*sh['minimum_allocations_ignoring_interrupted_current_case_loss'])
        self.assertTrue(all(r['ideal_hours_lower_bound'] >= sh['occupied_seconds_with_starts']/3600 for r in result['calendar_scenarios']))
        self.assertEqual({r['sustained_slots'] for r in result['calendar_scenarios']}, {16,23,24})

    def test_plan_duplicate_cannot_understate_compute(self):
        s, main, plan = forecast_fixture(); plan['main'][0]['case_ids'][0] = '1'
        with self.assertRaisesRegex(ValueError, 'exactly cover'): m.forecast(s, main, plan)

    def test_missing_startup_not_silently_zero(self):
        s, main, plan = forecast_fixture(); s['starts'] = s['starts'][1:]
        with self.assertRaisesRegex(ValueError, 'Missing measured'): m.forecast(s, main, plan)

    def test_duplicate_pilot_cannot_claim_complete_support(self):
        s, main, plan = forecast_fixture(); s['pilots'][0] = copy.deepcopy(s['pilots'][1])
        with self.assertRaisesRegex(ValueError, 'identity'): m.forecast(s, main, plan)

    def test_impossible_startup_refused(self):
        s, main, plan = forecast_fixture(); s['starts'][0]['allocation_to_ready_seconds'] = 14280
        with self.assertRaisesRegex(ValueError, 'Startup exceeds'): m.forecast(s, main, plan)


if __name__ == '__main__':
    unittest.main()
