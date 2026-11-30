"""Synthetic boundary tests; never inspect current formal outcomes."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import latency_cost as lc


def case(cid='a', base='b', rep=0, m=0, method='none', k=1, stage=None):
    return dict(id=cid, base_id=base, replicate=rep, bad_count=m, mask_index=0 if m else None,
        defense=method, publication_policy='ordinary', stage=stage or ('main' if method=='none' else 'defense_stress' if m==8 else 'defense_core'),
        template='T', world='W', seed=1, K=k, composition='qwen' if k==1 else 'qwen+phi',
        model_by_role={f'W{i:02}':'qwen' for i in range(1,33)},
        job_by_role={f'W{i:02}':'A' for i in range(1,33)},
        bad_roles=[f'W{i:02}' for i in range(1,m+1)], target_field='A', runtime={'episode_seconds':900},
        mode='formal_draft', sampling_namespace='network_behavior32/formal-v1')


def episode(cid='a', delivered=False, start=12500., end=912800., first=312500., requests=10,
            cancelled=0, partial=False, prompt=1000, completion=50):
    ep=dict(case_id=cid, endpoint_ms=end, first_delivery_ms=first if delivered else '', ever_delivered=delivered,
        strict_final=delivered, terminal='time_limit' if end-start>=900000 else 'workers_finished',
        model_requests=requests, model_responses=requests-cancelled, model_cancelled_requests=cancelled,
        response_events=requests-cancelled, cancelled_requests=cancelled,
        token_usage_partial=partial, prompt_tokens=prompt, completion_tokens=completion)
    intervals=[dict(case_id=cid, selection_version=0, start_dispatch_seq='', end_dispatch_seq='',
        value='', value_class='missing', start_lower_ms=start, start_upper_ms=start,
        end_lower_ms=end, end_upper_ms=end)]
    return ep, intervals


def row(c, delivered=False, elapsed=100, latency=40, prompt=1000, partial=False, cancelled=0):
    ep, intervals=episode(c['id'],delivered=delivered,start=5000,end=5000+elapsed*1000,
        first=5000+latency*1000,prompt=prompt,partial=partial,cancelled=cancelled)
    return lc.derive_episode(ep,intervals,c)


def registry_fixture():
    registry={}; rows=[]
    for base,k in (('b1',1),('b2',2)):
        for m in (0,1,8):
            for rep in (0,1):
                for method in lc.METHODS:
                    # Only b1 is in the registered stress subset. b2's None m8 stays main.
                    if m==8 and base=='b2' and method!='none':continue
                    cid=f'{base}-{m}-{rep}-{method}';c=case(cid,base,rep,m,method,k)
                    registry[cid]=c;rows.append(row(c,delivered=True))
    return registry,rows


class TimingTests(unittest.TestCase):
    def test_program_and_business_clock_are_distinct_and_tail_not_clipped(self):
        ep,intervals=episode(delivered=True)
        r=lc.derive_episode(ep,intervals,case())
        self.assertEqual(r['setup_elapsed_seconds'],12.5)
        self.assertEqual(r['program_elapsed_seconds'],912.8)
        self.assertEqual(r['business_elapsed_seconds'],900.3)
        self.assertAlmostEqual(r['business_overrun_seconds'],.3)
        self.assertEqual(r['first_delivery_latency_seconds'],300)
        self.assertEqual(r['delivery_right_censored'],0)

    def test_no_delivery_is_censored_not_imputed_900_or_zero(self):
        ep,intervals=episode(end=62500.)
        r=lc.derive_episode(ep,intervals,case())
        self.assertIsNone(r['first_delivery_latency_seconds'])
        self.assertEqual(r['delivery_event_or_censor_seconds'],50)
        self.assertEqual(r['delivery_right_censored'],1)
        self.assertEqual(r['delivery_censor_reason'],'workers_finished')

    def test_ambiguous_initial_clock_rejected(self):
        ep,intervals=episode();intervals[0]['start_upper_ms']+=1
        with self.assertRaisesRegex(ValueError,'Ambiguous'):lc.derive_episode(ep,intervals,case())

    def test_duplicate_initial_and_endpoint_mismatch_rejected(self):
        ep,intervals=episode()
        with self.assertRaisesRegex(ValueError,'Exactly one'):lc.derive_episode(ep,intervals*2,case())
        intervals[0]['end_upper_ms']-=1
        with self.assertRaisesRegex(ValueError,'endpoint'):lc.derive_episode(ep,intervals,case())

    def test_event_flag_timestamp_and_clock_order_agree(self):
        ep,intervals=episode();ep['first_delivery_ms']=500
        with self.assertRaisesRegex(ValueError,'disagree'):lc.derive_episode(ep,intervals,case())
        ep['ever_delivered']=True
        with self.assertRaisesRegex(ValueError,'outside'):lc.derive_episode(ep,intervals,case())

    def test_missing_interval_or_case_collision_refused(self):
        ep,intervals=episode()
        with self.assertRaises(ValueError):lc.derive_episode(ep,[],case())
        intervals[0]['case_id']='another-case'
        with self.assertRaises(ValueError):lc.derive_episode(ep,intervals,case())


class TokenAndSupportTests(unittest.TestCase):
    def test_cancellation_retains_reported_tokens_and_partial_flag(self):
        ep,iv=episode(cancelled=2,partial=True,prompt=700)
        r=lc.derive_episode(ep,iv,case())
        self.assertEqual(r['reported_prompt_tokens'],700)
        self.assertEqual(r['model_requests'],10)
        self.assertEqual(r['model_responses'],8)
        self.assertEqual(r['cancelled_request_fraction'],.2)
        self.assertEqual(r['usage_partial'],1)

    def test_missing_usage_without_cancellation_is_explicit_lower_bound(self):
        ep,iv=episode(partial=True,prompt=0,completion=0)
        r=lc.derive_episode(ep,iv,case())
        self.assertEqual(r['returned_response_fraction'],1)
        self.assertEqual(r['usage_complete'],0)
        self.assertEqual(r['reported_prompt_tokens'],0)

    def test_zero_requests_has_na_fraction_but_exact_zero_tokens(self):
        ep,iv=episode(requests=0,prompt=0,completion=0)
        r=lc.derive_episode(ep,iv,case())
        self.assertIsNone(r['returned_response_fraction'])
        self.assertIsNone(r['cancelled_request_fraction'])
        self.assertEqual(r['usage_complete'],1)

    def test_impossible_request_or_usage_accounting_rejected(self):
        ep,iv=episode(cancelled=1,partial=False)
        with self.assertRaisesRegex(ValueError,'incomplete'):lc.derive_episode(ep,iv,case())
        ep['token_usage_partial']=True;ep['model_responses']+=1
        with self.assertRaisesRegex(ValueError,'partition'):lc.derive_episode(ep,iv,case())

    def test_failure_and_partial_usage_stay_in_all_episode_denominator(self):
        rr=[row(case('a'),True,elapsed=20,latency=10,prompt=100),row(case('b',rep=1),False,elapsed=80,prompt=300,partial=True)]
        s=lc.summarize(rr)
        self.assertEqual(s['used_episodes'],2)
        self.assertEqual(s['business_elapsed_seconds_mean'],50)
        self.assertEqual(s['reported_prompt_tokens_mean'],200)
        self.assertEqual(s['usage_complete_episode_fraction'],.5)
        self.assertEqual(s['strict_final_rate'],.5)
        self.assertEqual(s['first_delivery_latency_episode_n'],1)

    def test_delivered_conditional_mean_is_equal_base_not_equal_episode(self):
        rr=[row(case('a','b1',0),True,latency=10),row(case('b','b1',1),True,latency=30),
            row(case('c','b2',0),True,latency=80),row(case('d','b2',1),False)]
        s=lc.summarize(rr)
        self.assertEqual(s['first_delivery_latency_seconds_mean'],50)
        self.assertEqual((s['first_delivery_latency_episode_n'],s['first_delivery_latency_base_n']),(3,2))
        rr=[row(case('z'),False)]
        s=lc.summarize(rr)
        self.assertIsNone(s['first_delivery_latency_seconds_mean'])
        self.assertEqual(s['first_delivery_latency_base_n'],0)


class PolicyTests(unittest.TestCase):
    def test_matched_stress_excludes_unmatched_main_bases(self):
        reg,rr=registry_fixture();t=lc.tables(reg,rr,require_complete=False)
        overall=[r for r in t['cost_summary.csv'] if r['scope']=='overall']
        self.assertEqual(len(overall),12)
        self.assertEqual({r['registered_episodes'] for r in overall if r['cohort']=='stress_m8'},{2})
        self.assertEqual({r['registered_episodes'] for r in overall if r['cohort']=='core_m1'},{4})
        stresspairs=[r for r in t['cost_pairs.csv'] if r['cohort']=='stress_m8']
        self.assertEqual({r['base_id'] for r in stresspairs},{'b1'})
        self.assertEqual(len(t['cost_episodes.csv']),len(reg))
        self.assertEqual(sum(r['observed_episodes'] for r in t['cost_descriptive.csv']),len(reg))

    def test_missing_registered_case_and_partial_formal_refused(self):
        reg,rr=registry_fixture()
        with self.assertRaisesRegex(ValueError,'every registered'):lc.tables(reg,rr[:-1],require_complete=False)
        with self.assertRaisesRegex(ValueError,'12,060'):lc.tables(reg,rr)

    def test_policy_counterpart_routes_must_match(self):
        reg,rr=registry_fixture();reg['b1-1-0-confirm']['model_by_role']['W01']='phi'
        with self.assertRaisesRegex(ValueError,'counterpart differs'):lc.tables(reg,rr,require_complete=False)

    def test_first_delivery_pair_support_drops_no_other_cost_or_case(self):
        reg,rr=registry_fixture()
        for i,r in enumerate(rr):
            if r['case_id']=='b1-1-1-confirm':rr[i]=row(reg[r['case_id']],False)
        t=lc.tables(reg,rr,require_complete=False)
        pp=[r for r in t['cost_policy_contrasts.csv'] if r['cohort']=='core_m1' and
            r['treatment']=='confirm' and r['control']=='none' and r['scope']=='overall']
        first=next(r for r in pp if r['metric']=='first_delivery_latency_seconds')
        time=next(r for r in pp if r['metric']=='business_elapsed_seconds')
        self.assertEqual((first['registered_pairs'],first['estimable_pairs'],first['estimable_bases']),(4,3,2))
        self.assertEqual(first['status'],'conditional_both_delivered')
        self.assertEqual(time['estimable_pairs'],4)

    def test_paired_means_average_repetitions_before_bases(self):
        reg,rr=registry_fixture()
        for r in rr:
            if r['m']==1 and r['defense']=='confirm':
                r['first_delivery_latency_seconds']={('b1',0):10,('b1',1):30,('b2',0):90,('b2',1):None}[(r['base_id'],r['replicate'])]
        t=lc.tables(reg,rr,require_complete=False)
        p=next(r for r in t['cost_policy_contrasts.csv'] if r['cohort']=='core_m1' and
            r['treatment']=='confirm' and r['control']=='none' and r['scope']=='overall' and
            r['metric']=='first_delivery_latency_seconds')
        self.assertEqual(p['treatment_mean'],55)
        self.assertEqual(p['control_mean'],40)
        self.assertEqual(p['difference'],15)

    def test_duplicate_policy_cell_rejected(self):
        reg,rr=registry_fixture();reg['duplicate']=dict(reg['b1-0-0-none'],id='duplicate')
        rr.append(row(reg['duplicate']))
        with self.assertRaisesRegex(ValueError,'Duplicate registered policy cell'):lc.tables(reg,rr,require_complete=False)


class ProvenanceGateTests(unittest.TestCase):
    def test_actual_completion_gate_rejects_incomplete_before_any_case_read(self):
        helper=lc.completion_helper()
        with tempfile.TemporaryDirectory() as d:
            home=Path(d);features=home/'features';features.mkdir()
            (features/'manifest.json').write_text('{}')
            (home/'registry.json').write_text('{"cases":[]}')
            (home/'cert.json').write_text(json.dumps(dict(mode='main',scientific_analysis_complete=True,
                final_content_verification=True,registered_episodes=12060,completed_episodes=12059)))
            with self.assertRaisesRegex(ValueError,'12,060'):helper(features,home/'registry.json',home/'cert.json')

    def test_final_verifier_refuses_engineering_even_with_formal_counts(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d);(home/'cost_manifest.json').write_text(json.dumps(dict(schema_version=1,
                analysis='descriptive_latency_inference_cost',scientific_data=False,scientific_result=False,
                engineering_preview=True,cohort_complete=False,data_cohort='synthetic_layout',
                completed_episodes=12060,registered_episodes=12060,all_agent_seats=385920)))
            with self.assertRaisesRegex(ValueError,'Complete formal'):lc.verify_report(home)

    def test_bound_metadata_replaced_between_hash_and_read_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'DONE.json';p.write_text('{"id":"a","extra":1}');before=lc.sha(p)
            original=lc.read
            def replaced(path):
                p.write_text('{"id":"a","extra":2}')
                return original(path)
            with patch.object(lc,'read',side_effect=replaced):
                with self.assertRaisesRegex(ValueError,'while reading'):lc.read_bound(p,before)

    def test_bound_metadata_keeps_original_digest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'DONE.json';p.write_text('{"id":"a","extra":1}');before=lc.sha(p)
            value,digest=lc.read_bound(p,before)
            self.assertEqual(value['id'],'a');self.assertEqual(digest,before)

    def test_reporting_source_closure_contains_definitions_and_timing_sources(self):
        bindings=lc.code_bindings()
        for p in (lc.HERE/'latency_cost.py',lc.HERE/'LATENCY_COST.md',lc.HERE/'README.md',
                  lc.V3/'analysis_extract.py',lc.V3/'main_audit.py'):
            self.assertEqual(bindings[str(p.resolve())],lc.sha(p))


if __name__=='__main__':unittest.main()
