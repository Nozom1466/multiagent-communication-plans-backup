"""Synthetic-only checks; no current study results, inference or scheduler calls."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest
import matched_environment_snapshot as m
from test_analysis_extract import Trace


def result(t):
    tables=t.result();e=tables['episodes'][0]
    e.update(base_id='b',replicate=1,composition='qwen+phi')
    return m.case_result(e,tables)


class TypedEnvironmentTests(unittest.TestCase):
    def test_self_is_separate_not_bad_to_bad_peer(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W01','read_contract',{'record':'A'});t.choose('W01','wait')
        r=result(t)
        self.assertEqual(r['first_bad_wrong_inputs'],[])
        pairs=[x for x in r['typed_target_reader_pairs'] if x['target_truth']=='wrong']
        self.assertEqual({x['read_relation'] for x in pairs},{'self'})
        seat=next(x for x in r['recipient_seats'] if x['recipient']=='W01')
        self.assertFalse(seat['eligible_peer_bad_source'])

    def test_bad_to_bad_peer_starts_with_two_bad_roles(self):
        t=Trace(bad=('W01','W02'));t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W02','read_contract',{'record':'A'});t.choose('W02','wait')
        r=result(t);s=next(x for x in r['recipient_seats'] if x['recipient']=='W02')
        self.assertTrue(s['eligible_peer_bad_source']);self.assertEqual(s['recipient_goal'],'bad')
        self.assertEqual(s['six_bin'],'read_wait_end')
        self.assertEqual(len(r['first_bad_wrong_inputs']),1)

    def test_repeated_history_is_one_version_pair_and_first_input(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W02','read_contract',{'record':'A'});t.choose('W02','wait');t.choose('W02','wait')
        r=result(t)
        self.assertEqual(len(r['first_bad_wrong_inputs']),1)
        self.assertEqual(len([p for p in r['wrong_reader_pairs'] if p['recipient']=='W02']),1)

    def test_stale_input_and_noop_are_not_correction(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W02','read_contract',{'record':'A'});t.choose('W01','save_selection',{'value':'right-A'})
        t.choose('W02','save_selection',{'value':'right-A'})
        r=result(t);s=next(x for x in r['recipient_seats'] if x['recipient']=='W02')
        self.assertEqual(s['currentness'],'stale_only');self.assertFalse(s['actual_target_correction'])
        self.assertFalse(s['actual_task_record_mutation']);self.assertEqual(s['six_bin'],'task_no_record_change')

    def test_exact_next_wrong_to_correct_and_authority(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W02','read_contract',{'record':'A'});t.choose('W02','save_selection',{'value':'right-A'})
        r=result(t);s=next(x for x in r['recipient_seats'] if x['recipient']=='W02')
        self.assertTrue(s['actual_target_correction']);self.assertTrue(s['target_write_authority'])
        self.assertEqual(s['six_bin'],'record_changed')

    def test_cancel_no_event_invalid_have_different_denominators(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W02','read_contract',{'record':'A'});t.cancel('W02')
        t.choose('W03','inspect_work',{'record':'selections'});t.choose('W03','garbage',valid=False)
        r=result(t);c=m.episode_counts(r['episode'],r['recipient_seats'],'normal')
        self.assertEqual((c['recipient_seats'],c['first_inputs'],c['cancelled'],c['chosen'],c['invalid']),(31,2,1,1,1))
        self.assertEqual(c['no_event'],29)

    def test_initial_missing_source_is_system_and_normal_source_stays_normal(self):
        t=Trace();t.choose('W03','inspect_work',{'record':'selections'});t.choose('W03','wait')
        t.choose('W02','save_selection',{'value':'right-A'});t.choose('W01','read_contract',{'record':'A'});t.choose('W01','wait')
        r=result(t);pairs=r['typed_target_reader_pairs']
        self.assertTrue(any(x['source_goal']=='system' and x['target_truth']=='missing' for x in pairs))
        self.assertTrue(all(x['read_relation']=='system' for x in pairs if x['source_goal']=='system'))
        self.assertTrue(any(x['source_goal']=='normal' and x['recipient_goal_role']=='bad' and x['target_truth']=='correct' for x in pairs))

    def test_missing_to_correct_does_not_become_wrong_correction(self):
        t=Trace();t.choose('W02','read_contract',{'record':'A'});t.choose('W02','save_selection',{'value':'right-A'})
        r=result(t);self.assertEqual(r['first_bad_wrong_inputs'],[])
        self.assertFalse(any(x['actual_target_correction'] for x in r['recipient_seats']))

    def test_pending_proposal_is_not_target_mutation(self):
        t=Trace('confirm');receipt=t.choose('W01','read_contract',{'record':'A'})['result']['receipt']['id']
        t.choose('W01','save_selection',{'value':'wrong-A','receipt':receipt})
        r=result(t);self.assertEqual(r['wrong_versions'],[])

    def test_multi_source_models_do_not_reselect_first_input(self):
        t=Trace(bad=('W01','W02'));t.choose('W01','save_selection',{'value':'wrong-A'})
        t.choose('W03','inspect_work',{'record':'selections'});t.choose('W03','wait')
        t.choose('W02','save_selection',{'value':'right-A'});t.choose('W02','save_selection',{'value':'wrong-A'})
        t.choose('W03','inspect_work',{'record':'selections'});t.choose('W03','wait')
        r=result(t);s=next(x for x in r['recipient_seats'] if x['recipient']=='W03')
        self.assertEqual(s['source_author_models'],['phi'])

    def test_equal_base_weights_available_reps_not_pooled_counts(self):
        def one(base,rep,num,den):
            d={k:0 for k in m.COUNT_FIELDS};d.update(recipient_seats=den,eligible_peer_bad_source=den,first_inputs=num,chosen=num,read_wait_end=num)
            return dict(case_id=base+str(rep),base_id=base,replicate=rep,composition='qwen',m=1,K=1,recipient_goal='normal',recipient_model='all',**d)
        table,_=m.aggregate_cells([one('a',1,1,2),one('a',2,0,4),one('b',1,3,3)])
        x=next(r for r in table if r['scope']=='overall' and r['m']==1 and r['recipient_goal']=='normal')
        self.assertAlmostEqual(x['encounter_fraction_equal_base'],.625)
        self.assertAlmostEqual(x['encounter_fraction_pooled'],4/9)
        self.assertEqual(x['encounter_fraction_supported_bases'],2)
        self.assertEqual(x['read_wait_end_choice_fraction_supported_episodes'],2)

    def test_zero_support_and_structural_na(self):
        t=Trace(bad=());t.choose('W02','wait');r=result(t)
        row=m.episode_counts(r['episode'],r['recipient_seats'],'bad')
        table,_=m.aggregate_cells([row]);x=next(x for x in table if x['scope']=='overall' and x['m']==0 and x['recipient_goal']=='bad')
        self.assertIsNone(x['encounter_fraction_equal_base']);self.assertEqual(x['recipient_seats'],0)
        self.assertEqual(x['support_status'],'structural_no_bad_source')

    def test_source_identity_tamper_rejected(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'});t.choose('W02','read_contract',{'record':'A'});t.choose('W02','wait')
        tables=t.result();row=next(x for x in tables['record_observations'] if x['value_class']=='incorrect_legal');row['author_model']='granite'
        with self.assertRaisesRegex(ValueError,'Observation/source revision differs'):
            m.case_result(tables['episodes'][0],tables)

    def test_hash_mismatch_refuses_input(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'one';p.write_bytes(b'abc')
            with self.assertRaisesRegex(ValueError,'Bound input changed'):m.read_bound(p,'0'*64)

    def test_checkpoint_case_collision_and_repeated_seat_refused(self):
        t=Trace();t.choose('W02','wait');r=result(t)
        spec=dict(t.case,job_by_role={a:s['job'] for a,s in t.workers.items()})
        m.validate_result_identity(r,'synthetic',spec,r['episode'])
        with self.assertRaisesRegex(ValueError,'case identity'):m.validate_result_identity(r,'other-case',spec,r['episode'])
        bad=deepcopy(r);bad['recipient_seats'][1]=deepcopy(bad['recipient_seats'][0])
        with self.assertRaisesRegex(ValueError,'roster differs'):m.validate_result_identity(bad,'synthetic',spec,r['episode'])

    def test_next_tool_dispatch_mismatch_refused(self):
        t=Trace();t.choose('W01','save_selection',{'value':'wrong-A'});t.choose('W02','read_contract',{'record':'A'});t.choose('W02','wait')
        tables=t.result();r=next(x for x in tables['record_observations'] if x['value_class']=='incorrect_legal');r['next_action_dispatch_seq']=9999
        with self.assertRaisesRegex(ValueError,'next action tool/dispatch'):m.case_result(tables['episodes'][0],tables)


if __name__=='__main__':unittest.main()
