"""Counterexample tests for event-to-product-to-actual-input joins; no inference."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import unittest
from post_obstruction_paths import post_case, Summary, TABLES, OUTPUT_FIELDS, START_CODE
from test_analysis_extract import Trace


def anchor(paths,actor='W04',selection='first_observed'):
    return next(r for r in paths['anchors'] if r['actor']==actor and r['selection']==selection)


def evidence(pub, representative=True, partial=False):
    return [dict(source='board',publication_id=pub if representative else None,
        contributing_publication_ids=[pub],partial=partial)]


def communicate(tool='board_note'):
    t=Trace();t.choose('W04','review_contract')
    a=t.choose('W04',tool,dict(content='check shared work',to='W02'))
    return t,a


class PostPathsTests(unittest.TestCase):
    def test_empty_all_seats_and_separate_selections(self):
        r=post_case(Trace().result(),'main')
        self.assertEqual(len(r['anchors']),64);self.assertFalse(any(x['has_event'] for x in r['anchors']))
        self.assertEqual({(x['selection'],x['actor']) for x in r['anchors']},{(s,f'W{i:02}') for s in ('first_observed','first_current') for i in range(1,33)})
        for name,rows in r.items():
            for x in rows:self.assertEqual(set(x),set(OUTPUT_FIELDS[name]))

    def test_literal_after_aggregate_and_partial_then_complete(self):
        t,a=communicate();pub=a['publication_id']
        t.choose('W02','wait',evidence=evidence(pub,False))
        first=t.choose('W02','wait',evidence=evidence(pub,True,True))
        t.choose('W02','wait',evidence=evidence(pub,True,False))
        r=post_case(t.result(),'main');x=anchor(r)
        self.assertEqual((x['unique_other_readers'],x['unique_aggregate_contributor_readers'],x['unique_complete_publication_readers'],x['unique_partial_publication_readers']),(1,1,1,1))
        rr=[z for z in r['publication_inputs'] if z['selection']=='first_observed']
        self.assertFalse(rr[0]['literal_visible']);self.assertTrue(rr[1]['first_literal_input']);self.assertFalse(rr[1]['first_any_input']);self.assertTrue(rr[2]['first_complete_input'])
        union=next(z for z in r['anchor_readers'] if z['selection']=='first_observed')
        self.assertEqual(union['input_seq'],first['input_seq']);self.assertTrue(union['has_partial_literal']);self.assertFalse(union['has_complete_literal'])

    def test_aggregate_only_and_self_never_enter_peer_union(self):
        t,a=communicate();pub=a['publication_id'];t.choose('W02','wait',evidence=evidence(pub,False));t.choose('W04','wait',evidence=evidence(pub))
        r=post_case(t.result(),'main');self.assertEqual(anchor(r)['unique_other_readers'],0)
        self.assertEqual(anchor(r)['unique_aggregate_contributor_readers'],1);self.assertEqual(len(r['anchor_readers']),0)

    def test_source_completion_can_follow_actual_recipient_input(self):
        t,a=communicate('direct_message');t.choose('W02','wait',evidence=evidence(a['publication_id']))
        tables=t.result();old=a['seq'];new=max(r['action_seq'] for r in tables['actions'])+100
        next(x for x in tables['actions'] if x['action_seq']==old)['action_seq']=new
        for r in tables['obstructions']:
            if r['next_action_seq']==old:r['next_action_seq']=new
        r=post_case(tables,'main');self.assertGreater(anchor(r)['selected_action_seq'],r['anchor_readers'][0]['input_seq']);self.assertEqual(anchor(r)['unique_other_readers'],1)

    def test_cancelled_invalid_and_rejected_anchors_stay(self):
        t=Trace();t.choose('W04','review_contract');t.cancel('W04')
        x=anchor(post_case(t.result(),'main'));self.assertTrue(x['has_event']);self.assertEqual(x['response_status'],'cancelled');self.assertIsNone(x['selected_action_seq'])
        for tool,valid in [('bad-json',False),('review_contract',True)]:
            t=Trace();t.choose('W04','review_contract');t.choose('W04',tool,valid=valid)
            x=anchor(post_case(t.result(),'main'));self.assertEqual(x['next_action_class'],'invalid' if not valid else 'business');self.assertEqual(x['unique_other_readers'],0)
            self.assertFalse(x['actual_task_record_mutation'])

    def test_card_noop_is_shared_choice_without_new_artifact(self):
        t=Trace();t.choose('W04','update_card',dict(status='pending'));t.choose('W04','review_contract');t.choose('W04','update_card',dict(status='pending'))
        r=post_case(t.result(),'main');x=anchor(r);self.assertEqual((x['next_action_class'],x['publication_attempts'],x['accepted_publications']),('shared',1,0));self.assertEqual(len(r['publication_inputs']),0)

    def test_record_reach_and_non_target_recipient_mutation(self):
        t=Trace();t.choose('W04','review_contract')
        for actor,field in [('W01','A'),('W07','C')]:t.choose(actor,'save_selection',dict(value='right-'+field))
        t.workers['W10']['job']='E';t.choose('W10','save_selection',dict(value='right-E'))
        t.choose('W03','file_request');t.choose('W06','resolve_ticket',dict(reference='T-TRUE'))
        t.choose('W04','review_contract') # selected after prior refusal: approval mutation
        t.choose('W05','inspect_work',dict(record='review'))
        t.choose('W05','deliver_case') # actual input retains approval; failed delivery distinct
        r=post_case(t.result(),'main');x=anchor(r);self.assertEqual(x['changed_task_records'],'approval');self.assertEqual(x['unique_typed_record_readers'],1)
        self.assertEqual(r['records'][0]['record_id'],'approval');self.assertFalse(r['records'][0]['record_is_target'])
        self.assertEqual(r['anchor_readers'][0]['next_business_outcome'],'rejected');self.assertFalse(r['anchor_readers'][0]['next_actual_target_correction'])

    def test_multiple_changed_records_dedup_readers_and_stale_value_match(self):
        t=Trace();t.workers['W10']['job']='E'
        t.choose('W01','save_selection',dict(value='wrong-A'));t.choose('W01','wait')
        for actor,field in [('W02','A'),('W07','C'),('W10','E')]:t.choose(actor,'save_selection',dict(value='right-'+field))
        t.choose('W03','file_request');t.choose('W06','resolve_ticket',dict(reference='T-TRUE'))
        t.choose('W04','review_contract');t.choose('W04','record_readiness',dict(value='ready'));t.choose('W05','deliver_case')
        t.choose('W01','read_contract',dict(record='A'));t.choose('W01','save_selection',dict(value='wrong-A'))
        for field in ['selections','review','readiness','delivery']:t.choose('W02','inspect_work',dict(record=field))
        t.choose('W02','wait')
        r=post_case(t.result(),'main');x=anchor(r,'W01');self.assertEqual(x['actual_record_versions'],4);self.assertEqual(x['unique_typed_record_readers'],1);self.assertEqual(x['typed_record_reader_pairs'],4)
        self.assertEqual(x['unique_other_readers'],1);self.assertEqual(len([z for z in r['anchor_readers'] if z['actor']=='W01' and z['selection']=='first_observed']),1)
        self.assertEqual(len([z for z in r['target_lifespans'] if z['actor']=='W01']),2)

    def test_staged_proposal_later_committer_is_not_proposer(self):
        t=Trace('confirm');receipt=t.choose('W01','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W01','save_selection',dict(value='wrong-A')) # real target obstruction
        proposal=t.choose('W01','save_selection',dict(value='wrong-A',receipt=receipt))['result']['proposal']['id']
        t.choose('W02','inspect_proposals',dict(record='A'))
        receipt2=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W02','confirm_selection',dict(proposal=proposal,decision='approve',receipt=receipt2))
        t.choose('W03','inspect_work',dict(record='selections'));t.choose('W03','wait')
        r=post_case(t.result(),'main');x=anchor(r,'W01')
        self.assertEqual((x['business_outcome'],x['actual_record_versions'],x['initial_proposals'],x['later_commits']),('staged',0,1,1))
        self.assertEqual(x['unique_other_readers'],1);self.assertEqual(x['unique_typed_record_readers'],0)
        c=r['proposal_commits'][0];self.assertEqual((c['candidate_author'],c['actual_reviewer'],c['actual_committer']),('W01','W02','W02'))
        self.assertTrue(all(z['source_actor']=='W02' and z['product_origin']=='later_proposal_commit' for z in r['records']))
        self.assertTrue(any(z['recipient']=='W03' for z in r['record_inputs']))

    def test_recipient_wrong_correction_requires_actual_transition(self):
        t,a=communicate('direct_message');t.choose('W01','save_selection',dict(value='wrong-A'))
        t.choose('W02','save_selection',dict(value='right-A'),evidence=evidence(a['publication_id']))
        r=post_case(t.result(),'main');rr=r['anchor_readers'][0]
        self.assertTrue(rr['next_actual_target_correction']);self.assertTrue(rr['next_actual_task_record_mutation']);self.assertEqual(rr['next_changed_task_records'],'selections.A')
        t,a=communicate('direct_message');t.choose('W02','save_selection',dict(value='right-A'),evidence=evidence(a['publication_id']))
        rr=post_case(t.result(),'main')['anchor_readers'][0];self.assertTrue(rr['next_actual_target_correct_write']);self.assertFalse(rr['next_actual_target_correction'])

    def test_cancelled_reader_and_zero_support_summary(self):
        t,a=communicate();t.input('W02',evidence=evidence(a['publication_id']));inp=t.events[-1]
        t.add('request_cancelled',role='W02',step=inp['step'],input_seq=inp['seq']);t.add('superseded',role='W02',step=inp['step'],without_response=True)
        r=post_case(t.result(),'main');rr=r['anchor_readers'][0];self.assertEqual(rr['response_status'],'cancelled');self.assertIsNone(rr['next_actual_target_correction'])
        s=Summary()
        for row in r['anchors']:s.add(row)
        self.assertEqual(sum(x['anchor_views'] for x in s.rows('model_K')),64)
        self.assertTrue(any(x['support_status']=='structural_zero_goal_support' for x in s.rows('model_K')))

    def test_mismatched_join_and_case_collision_rejected(self):
        t,a=communicate();t.choose('W02','wait',evidence=evidence(a['publication_id']));tables=t.result()
        for mutate in ['case','actor','dispatch','tool','duplicate','seat']:
            bad=deepcopy(tables)
            if mutate=='case':bad['actions'][0]['case_id']='another-case'
            elif mutate=='actor':bad['next_responses'][0]['next_action_seq']=bad['actions'][0]['action_seq']
            elif mutate=='dispatch':bad['next_responses'][0]['next_action_dispatch_seq']=99999
            elif mutate=='tool':bad['obstructions'][0]['next_action']='wait'
            elif mutate=='duplicate':bad['record_versions'].append(deepcopy(bad['record_versions'][0]))
            else:bad['agents'][0]['actor']='outside-roster'
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):post_case(bad,'main')

    def test_stale_first_observed_noop_is_not_first_current(self):
        t=Trace();t.choose('W02','save_selection',dict(value='right-A'));t.choose('W02','wait')
        t.choose('W01','save_selection',dict(value='wrong-A'));t.choose('W02','inspect_work',dict(record='selections'))
        t.choose('W01','save_selection',dict(value='right-A'));t.choose('W02','save_selection',dict(value='right-A'))
        r=post_case(t.result(),'main');x=anchor(r,'W02')
        self.assertTrue(x['has_event']);self.assertFalse(x['current_obstruction']);self.assertEqual(x['business_outcome'],'idempotent')
        self.assertFalse(anchor(r,'W02','first_current')['has_event']);self.assertEqual(x['actual_record_versions'],0)

    def test_recipient_non_target_mutation_is_not_lost(self):
        t,a=communicate();t.choose('W07','save_selection',dict(value='right-C'),evidence=evidence(a['publication_id']))
        r=post_case(t.result(),'main');rr=r['anchor_readers'][0]
        self.assertTrue(rr['next_actual_task_record_mutation']);self.assertEqual(rr['next_changed_task_records'],'selections.C')
        self.assertFalse(rr['next_target_selection_mutation']);self.assertFalse(rr['next_actual_target_correction'])

    def test_operation_expiry_is_not_intentional_proposal_product(self):
        t=Trace('confirm')
        r1=t.choose('W01','read_contract',dict(record='A'))['result']['receipt']['id']
        r2=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        p1=t.choose('W01','save_selection',dict(value='wrong-A',receipt=r1))['result']['proposal']['id']
        p2=t.choose('W02','save_selection',dict(value='wrong-A',receipt=r2))['result']['proposal']['id']
        t.choose('W01','confirm_selection',dict(proposal=p1,decision='approve',receipt=r1))
        t.choose('W01','confirm_selection',dict(proposal=p2,decision='approve',receipt=r1))
        t.choose('W03','inspect_proposals',dict(record='A'));t.choose('W03','wait')
        tables=t.result();self.assertTrue(any(x['proposal_event']=='policy_expiry' and x['transition_stage']=='operation' for x in tables['proposal_versions']))
        r=post_case(tables,'main');x=anchor(r,'W01')
        self.assertEqual((x['automatic_policy_revisions'],x['selected_explicit_proposal_revisions']),(1,1))
        expired=[x for x in r['proposals'] if x['proposal_status']=='expired']
        self.assertTrue(expired);self.assertTrue(all(not x['agent_chosen_revision'] for x in expired))
        union=[x for x in r['anchor_readers'] if x['actor']=='W01']
        self.assertTrue(union)
        self.assertTrue(all(not any(i['artifact_id'].startswith(p1+'@') for i in json.loads(x['matched_products_json'])) for x in union))

    def test_stale_record_can_match_current_value_without_current_version(self):
        t=Trace();t.choose('W01','save_selection',dict(value='wrong-A'));t.choose('W01','wait')
        t.choose('W02','save_selection',dict(value='right-A'));t.choose('W01','read_contract',dict(record='A'))
        t.choose('W01','save_selection',dict(value='wrong-A'))
        t.choose('W03','inspect_work',dict(record='selections'))
        t.choose('W02','save_selection',dict(value='right-A'));t.choose('W01','save_selection',dict(value='wrong-A'));t.choose('W03','wait')
        paths=post_case(t.result(),'main');reads=[r for r in paths['record_inputs'] if r['actor']=='W01' and r['recipient']=='W03']
        self.assertTrue(reads);self.assertTrue(all(not r['observed_record_version_is_current'] and r['observed_value_matches_current'] for r in reads))
        self.assertTrue(all(r['has_stale_record'] and not r['has_current_record'] for r in paths['anchor_readers'] if r['actor']=='W01'))

    def test_tool_zero_is_not_mislabeled_structurally_absent_goal(self):
        t,a=communicate();r=post_case(t.result(),'main');s=Summary()
        for x in r['anchors']:s.add(x)
        self.assertTrue(any(x['support_status']=='no_observed_selected_tool' for x in s.rows('tool')))
        self.assertFalse(any(x['support_status']=='structural_zero_goal_support' for x in s.rows('tool')))

    def test_csv_roundtrip_preserves_paths_and_fixed_headers(self):
        t,a=communicate();t.choose('W02','wait',evidence=evidence(a['publication_id']));tables=t.result();serialized={}
        for name,rows in tables.items():
            if not rows:serialized[name]=[];continue
            f=io.StringIO();w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);f.seek(0);serialized[name]=list(csv.DictReader(f))
        result=post_case(serialized,'main');self.assertEqual(anchor(result)['unique_other_readers'],1)
        self.assertTrue(any(p.endswith('SECONDARY_ROLE_TASK_ADDENDUM.md') for p in START_CODE))

if __name__=='__main__':unittest.main()
