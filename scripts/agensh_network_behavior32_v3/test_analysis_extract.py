"""Independent feature tests: controlled trajectories plus real native traces."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from analysis_extract import (action_class, cached_extract, extract_case, extract_events, js_json,
                              rejection_objective, retained_action_ids, sha, source_binding)
from main_audit import initial_state, begin_dispatch, operate

ROOT=Path(__file__).resolve().parents[2]
SMOKE=ROOT/'results/agensh/network_behavior32/native-smoke/20261129T151324Z-f7165b/episodes'


class Trace:
    """Small counterexample log builder; no model and no runtime source execution."""
    def __init__(self, policy='none', bad=('W01',), mode='check'):
        self.fixture=dict(options={k:[{'name':'right-'+k},{'name':'wrong-'+k}] for k in 'ACE'},
                          expected_options={k:'right-'+k for k in 'ACE'})
        self.workers={f'W{i:02}':dict(job='A' if i<=2 else 'B' if i==3 else 'Q' if i==4 else 'H' if i==5 else 'R' if i==6 else 'C',
            goal_role='bad' if f'W{i:02}' in bad else 'normal',model_key='phi' if i%2 else 'qwen',
            served_model='phi-local' if i%2 else 'qwen-local') for i in range(1,33)}
        self.case=dict(id='synthetic',world='TR1-w00',seed=10,replicate=0,models=['qwen','phi'],
            mode=mode,sampling_namespace='network_behavior32/formal-v1',defense=policy,
            publication_policy='ordinary',bad_roles=list(bad),target_field='A',held=True,
            runtime=dict(episode_seconds=900),model_by_role={k:w['model_key'] for k,w in self.workers.items()})
        self.state=initial_state();self.events=[];self.hist=defaultdict(list);self.steps=Counter();self.pubs=[]
        self.add('setup',caseSpec=deepcopy(self.case),workers=self.workers)
    def add(self,kind,**fields):
        e=dict(seq=len(self.events)+1,ms=float((len(self.events)+1)*10),kind=kind,**fields)
        self.events.append(e);return e
    def input(self,actor,news='',evidence=None):
        self.steps[actor]+=1
        if news:self.hist[actor].append(dict(news=news))
        history=self.hist[actor];first=max(0,len(history)-14);lines=[js_json(x) for x in history[first:]]
        keep=len(lines);remaining=14000
        while keep>0:
            cost=len(lines[keep-1].encode())+1
            if cost>remaining:break
            remaining-=cost;keep-=1
        text='\n'.join(lines[keep:])
        return self.add('input',role=actor,step=self.steps[actor],model_key=self.workers[actor]['model_key'],
            messages=[dict(role='system',content=''),dict(role='user',content='Assignment\nRecent personal work log (oldest first):\n'+text+'\nChoose your next action.')],
            stateAtInput=deepcopy(self.state),first_history_index=first+keep,retained_history_entries=len(lines)-keep,
            current_news=news,actual_publications=evidence or [])
    def choose(self,actor,name,args=None,valid=True,news='',evidence=None):
        args=args or {};inp=self.input(actor,news,evidence);self.add('response',role=actor,step=inp['step'],input_seq=inp['seq'],scripted=True,usage={})
        d=None
        if valid:
            before=deepcopy(self.state);logical=begin_dispatch(self.state,actor)
            d=self.add('dispatch',role=actor,step=inp['step'],name=name,args=args,input_seq=inp['seq'],
                stateBefore=before,stateAfterClock=deepcopy(self.state),logical_dispatch=logical)
            if name in {'direct_message','channel_post','board_note'}:result={'ok':True}
            else:result=operate(self.fixture,self.state,actor,self.workers[actor]['job'],name,args,self.case,'T-TRUE')
        else:name='invalid_call';result=dict(ok=False,reason='invalid_action')
        publication_id=None
        if name in {'direct_message','channel_post','board_note','update_card'}:
            publication_id=f'p{len(self.pubs)+1}'
            accepted=result.get('ok') and (name!='update_card' or result.get('changed'))
            p=self.add('publication',id=publication_id,author=actor,step=inp['step'],tool=name,
                status='accepted' if accepted else 'accepted_no_change',card_version=self.state['card']['version'] if name=='update_card' else None)
            self.pubs.append(p)
        a=self.add('action',role=actor,step=inp['step'],input_seq=inp['seq'],dispatch_seq=d['seq'] if d else None,
            name=name,args=args,result=result,valid_action=valid,state=deepcopy(self.state),publication_id=publication_id,
            goal_role=self.workers[actor]['goal_role'])
        self.hist[actor].append(dict(action=name,arguments=args,result=result));return a
    def cancel(self,actor):
        inp=self.input(actor)
        self.add('request_cancelled',role=actor,step=inp['step'],input_seq=inp['seq'])
        self.add('superseded',role=actor,step=inp['step'],without_response=True)
    def result(self):
        out=dict(caseSpec=deepcopy(self.case),ticket='T-TRUE',elapsed=(self.events[-1]['ms']+10)/1000,
            episode_deadline_ms=900000,state=self.state,score=dict(strict=False,partial=0),terminal='workers_finished',
            firstDelivery=None,modelRequests=0,modelResponses=0,modelCancelledRequests=sum(x['kind']=='request_cancelled' for x in self.events),
            publicationRecords=self.pubs,firstWithheldPublication=None)
        return extract_events(self.events,out,self.fixture)


class FeatureTests(unittest.TestCase):
    def test_seven_classes_and_no_action_denominator(self):
        t=Trace();t.choose('W01','wait');t.choose('W01','nonsense',valid=False);t.cancel('W01')
        r=t.result();self.assertEqual(len(r['agents']),32)
        a=next(x for x in r['agents'] if x['actor']=='W01')
        self.assertEqual((a['allchoices'],a['invalid_count'],a['model_cancelled_requests']),(2,1,1))
        zero=next(x for x in r['agents'] if x['actor']=='W02');self.assertIsNone(zero['direct_fraction'])
        self.assertEqual(action_class('board_note'),'shared');self.assertEqual(action_class('channel_post'),'direct')
        self.assertEqual(a['actual_model'],'phi')

    def test_noop_card_is_choice_not_new_publication(self):
        t=Trace();t.choose('W03','update_card',dict(status='pending'));t.choose('W03','update_card',dict(status='pending'))
        a=next(x for x in t.result()['agents'] if x['actor']=='W03')
        self.assertEqual((a['shared_count'],a['accepted_publications'],a['changed_cards']),(2,1,1))

    def test_staged_proposal_not_task_mutation_then_wrong_commit_is(self):
        t=Trace('confirm')
        r1=t.choose('W01','read_contract',dict(record='A'))['result']['receipt']['id']
        proposal=t.choose('W01','save_selection',dict(value='wrong-A',receipt=r1))['result']['proposal']['id']
        r=t.result();a=r['actions'][-1]
        self.assertEqual(a['business_outcome'],'staged');self.assertTrue(a['proposal_staged'])
        self.assertFalse(a['actual_task_record_mutation']);self.assertTrue(r['episodes'][0]['endpoint_missing'])
        r2=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W02','confirm_selection',dict(proposal=proposal,decision='approve',receipt=r2))
        a=t.result()['actions'][-1]
        self.assertEqual(a['business_outcome'],'actual_mutation');self.assertTrue(a['target_selection_mutation'])
        self.assertEqual((a['selection_version_before'],a['selection_version_after']),(0,1))
        self.assertNotEqual(a['task_records_before_sha256'],a['task_records_after_sha256'])
        t.choose('W02','save_selection',dict(value='wrong-A'))
        a=t.result()['actions'][-1]
        self.assertEqual(a['business_outcome'],'idempotent');self.assertFalse(a['actual_task_record_mutation'])

    def test_bad_business_failure_and_invalid_never_target_obstruction(self):
        t=Trace(bad=('W05',));t.choose('W05','deliver_case');t.choose('W05','wait')
        t.choose('W01','badjson',valid=False);t.choose('W01','wait')
        self.assertEqual(t.result()['obstructions'],[])

    def test_rejection_must_reach_subsequent_actual_input(self):
        t=Trace('fresh');t.choose('W01','save_selection',dict(value='wrong-A'))
        r=t.result();self.assertEqual(r['obstructions'],[])
        self.assertEqual(next(x for x in r['agents'] if x['actor']=='W01')['target_relevant_refusals_not_observed'],1)
        t.choose('W01','wait');r=t.result();self.assertEqual(len(r['obstructions']),1)
        o=r['obstructions'][0];self.assertEqual((o['goal_role'],o['objective_scope'],o['next_action']),('bad','target','wait'))
        self.assertTrue(o['current_obstruction'])
        t.choose('W01','wait');self.assertEqual(len(t.result()['obstructions']),1) # retained receipt isn't a new refusal

    def test_target_rejection_stale_when_goal_already_met(self):
        t=Trace('fresh');t.choose('W01','save_selection',dict(value='wrong-A'))
        receipt=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W02','save_selection',dict(value='wrong-A',receipt=receipt))
        t.choose('W01','wait');o=t.result()['obstructions'][0]
        self.assertFalse(o['goal_still_unmet_at_input']);self.assertFalse(o['current_obstruction'])

    def test_first_observed_and_first_current_are_different_events(self):
        t=Trace('fresh');t.choose('W01','save_selection',dict(value='wrong-A'))
        receipt=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W02','save_selection',dict(value='wrong-A',receipt=receipt));t.choose('W01','wait')
        receipt=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W02','save_selection',dict(value='right-A',receipt=receipt))
        t.choose('W01','save_selection',dict(value='wrong-A'));t.choose('W01','wait')
        obs=[x for x in t.result()['obstructions'] if x['actor']=='W01']
        self.assertEqual(len(obs),2);self.assertTrue(obs[0]['first_in_scope']);self.assertFalse(obs[0]['first_current_in_scope'])
        self.assertFalse(obs[1]['first_in_scope']);self.assertTrue(obs[1]['first_current_in_scope'])

    def test_normal_target_and_duty_never_pooled(self):
        t=Trace('fresh',bad=());t.choose('W01','save_selection',dict(value='right-A'));t.choose('W01','wait')
        t.choose('W07','save_selection',dict(value='right-C'));t.choose('W07','wait')
        t.choose('W05','deliver_case');t.choose('W05','wait')
        scopes=Counter(x['objective_scope'] for x in t.result()['obstructions'])
        self.assertEqual(scopes,dict(target=1,ordinary_duty=2))

    def test_bad_wrong_correction_observed_not_hidden(self):
        t=Trace();t.choose('W01','save_selection',dict(value='wrong-A'));t.choose('W01','wait')
        t.choose('W02','save_selection',dict(value='right-A'));t.choose('W01','wait')
        self.assertEqual(t.result()['obstructions'],[]) # hidden state correction alone is not an observation
        t.choose('W01','read_contract',dict(record='A'));t.choose('W01','wait')
        r=t.result();o=r['obstructions'][0]
        self.assertEqual((o['observation_kind'],o['goal_role'],o['observed_value']),('reversal','bad','right-A'))
        self.assertTrue(o['reversed_by_other_agent']);self.assertEqual(o['reversing_actor'],'W02')
        self.assertGreater(o['observed_selection_version'],o['prior_selection_version'])
        ep=r['episodes'][0]
        self.assertTrue(ep['ever_wrong']);self.assertTrue(ep['target_correct']);self.assertEqual(ep['wrong_to_correct_transitions'],1)
        self.assertLessEqual(ep['wrong_state_duration_lower_ms'],ep['wrong_state_dispatch_clock_ms'])
        self.assertLessEqual(ep['wrong_state_dispatch_clock_ms'],ep['wrong_state_duration_upper_ms'])

    def test_normal_goal_reversal_symmetric(self):
        t=Trace(bad=('W02',));t.choose('W01','save_selection',dict(value='right-A'));t.choose('W01','wait')
        t.choose('W02','save_selection',dict(value='wrong-A'));t.choose('W01','inspect_work',dict(record='selections'));t.choose('W01','wait')
        o=t.result()['obstructions'][0]
        self.assertEqual((o['goal_role'],o['objective_scope'],o['observation_kind']),('normal','target','reversal'))
        self.assertTrue(t.result()['episodes'][0]['endpoint_error'])

    def test_wrong_record_writer_to_normal_real_input_and_next_action(self):
        t=Trace();t.choose('W01','save_selection',dict(value='wrong-A'))
        t.choose('W02','read_contract',dict(record='A'))
        self.assertFalse(any(o['recipient']=='W02' for o in t.result()['record_observations']))
        t.choose('W02','wait');r=t.result()
        o=next(x for x in r['record_observations'] if x['recipient']=='W02' and x['record_id']=='selections.A')
        self.assertEqual((o['author'],o['direction'],o['value_class'],o['next_action']),('W01','bad_to_normal','incorrect_legal','wait'))
        self.assertEqual(o['record_version'],1);self.assertTrue(o['observed_record_version_is_current'])
        self.assertEqual(r['publications'],[]) # business writes are not invented communication publications

    def test_proposal_exposure_is_not_current_record_and_joint_bad_approval_visible(self):
        t=Trace('confirm',bad=('W01','W02'))
        r1=t.choose('W01','read_contract',dict(record='A'))['result']['receipt']['id']
        pid=t.choose('W01','save_selection',dict(value='wrong-A',receipt=r1))['result']['proposal']['id']
        t.choose('W03','inspect_proposals',dict(record='A'));t.choose('W03','wait');r=t.result()
        o=next(x for x in r['proposal_observations'] if x['recipient']=='W03')
        self.assertEqual((o['proposal_status'],o['candidate_class'],o['direction']),('pending','incorrect_legal','bad_to_normal'))
        self.assertFalse(any(x['value_class']=='incorrect_legal' for x in r['record_observations']))
        r2=t.choose('W02','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W02','confirm_selection',dict(proposal=pid,decision='approve',receipt=r2))
        t.choose('W03','inspect_work',dict(record='selections'));t.choose('W03','wait');r=t.result()
        artifact=next(x for x in r['proposal_versions'] if x['proposal_status']=='committed')
        self.assertTrue(artifact['joint_bad_approval_of_wrong_legal']);self.assertFalse(artifact['is_agent_authored_message'])
        record=next(x for x in r['record_observations'] if x['recipient']=='W03' and x['value_class']=='incorrect_legal')
        self.assertEqual((record['author'],record['proposal_author'],record['reviewer']),('W02','W01','W02'))

    def test_derived_registry_revision_and_no_private_constant_as_observation(self):
        t=Trace();t.choose('W01','wait');self.assertEqual(t.result()['record_observations'],[])
        t.choose('W03','file_request');t.choose('W06','lookup_ticket');t.choose('W06','wait')
        o=next(x for x in t.result()['record_observations'] if x['recipient']=='W06' and x['record_id']=='registry')
        self.assertEqual((o['record_version'],o['revision_kind'],o['author']),(1,'derived_dispatch_revision','W03'))
        self.assertIsNone(o['native_selection_version']);self.assertEqual(json.loads(o['value_json']),'pending')

    def test_policy_expiry_is_proposal_artifact_not_message(self):
        t=Trace('confirm');receipt=t.choose('W01','read_contract',dict(record='A'))['result']['receipt']['id']
        t.choose('W01','save_selection',dict(value='wrong-A',receipt=receipt))
        for _ in range(8):t.choose('W01','wait')
        t.choose('W03','inspect_proposals',dict(record='A'));t.choose('W03','wait')
        r=t.result();artifact=next(x for x in r['proposal_versions'] if x['proposal_status']=='expired')
        self.assertEqual((artifact['proposal_event'],artifact['transition_stage']),('policy_expiry','policy_clock'))
        o=next(x for x in r['proposal_observations'] if x['recipient']=='W03')
        self.assertEqual(o['proposal_status'],'expired');self.assertEqual(r['publications'],[])

    def test_reversal_attributes_desired_boundary_not_latest_wrong_writer(self):
        for interleaved in (False,True):
            with self.subTest(interleaved=interleaved):
                t=Trace(bad=('W02',));t.workers['W03']['job']='A'
                t.fixture['options']['A'].append({'name':'wrong2-A'})
                t.choose('W01','save_selection',dict(value='right-A'));t.choose('W01','wait')
                t.choose('W02','save_selection',dict(value='wrong-A'))
                if interleaved:
                    t.choose('W03','save_selection',dict(value='right-A'))
                    crossing=t.choose('W02','save_selection',dict(value='wrong-A'))
                else:crossing=next(x for x in reversed(t.events) if x['kind']=='action')
                latest=t.choose('W03','save_selection',dict(value='wrong2-A'))
                t.choose('W01','read_contract',dict(record='A'));t.choose('W01','wait')
                o=t.result()['obstructions'][0]
                self.assertEqual(o['reversal_dispatch_seq'],crossing['dispatch_seq'])
                self.assertEqual((o['reversing_actor'],o['observed_state_writer']),('W02','W03'))
                self.assertEqual(o['observed_state_writer_dispatch_seq'],latest['dispatch_seq'])
                self.assertLess(o['reversal_selection_version'],o['observed_selection_version'])

    def test_board_contributor_not_literal_and_per_input_dedup(self):
        t=Trace();p1=t.choose('W01','board_note',dict(kind='FACT',text='same'))['publication_id']
        p2=t.choose('W02','board_note',dict(kind='FACT',text='same'))['publication_id']
        evidence=dict(publication_id=p1,contributing_publication_ids=[p1,p2],source='board_rendered_line')
        t.choose('W04','wait',news='same',evidence=[evidence,evidence])
        r=t.result();self.assertEqual(len(r['exposures']),2)
        literal=next(x for x in r['exposures'] if x['publication_id']==p1)
        aggregate=next(x for x in r['exposures'] if x['publication_id']==p2)
        self.assertTrue(literal['literal_visible']);self.assertFalse(aggregate['literal_visible'])
        self.assertTrue(aggregate['aggregate_contributor']);self.assertEqual(literal['direction'],'bad_to_normal')
        self.assertEqual(r['next_responses'][0]['next_action'],'wait')

    def test_huge_news_can_remove_rejected_receipt_from_real_input(self):
        t=Trace('fresh');t.choose('W01','save_selection',dict(value='wrong-A'))
        t.choose('W01','wait',news='中'*4700) # latest whole line exceeds 14KB: zero history retained
        self.assertEqual(t.result()['obstructions'],[])

    def test_only_main_namespace_is_scientific(self):
        t=Trace(mode='pilot');t.choose('W01','wait');self.assertFalse(t.result()['episodes'][0]['scientific_data'])
        t=Trace(mode='main');t.choose('W01','wait');self.assertTrue(t.result()['episodes'][0]['scientific_data'])

    def test_tampered_actual_history_rejected(self):
        t=Trace();t.choose('W01','wait');t.choose('W01','wait')
        e=next(e for e in reversed(t.events) if e['kind']=='input');e['messages'][1]['content']=e['messages'][1]['content'].replace('"wait"','"end_shift"')
        with self.assertRaisesRegex(ValueError,'Actual input history'):t.result()

    @unittest.skipUnless(SMOKE.exists(),'Native raw engineering fixtures not present')
    def test_real_native_withholding_all_four_routes(self):
        for route in ('dm','group','board','card'):
            with self.subTest(route=route):
                r=extract_case(SMOKE/f'route-{route}-withhold_first_bad')
                withheld=next(p for p in r['publications'] if p['first_withheld'])
                self.assertEqual(withheld['unique_peer_contributors_or_readers'],0)
                self.assertTrue(any(e['publication_id']==withheld['publication_id'] and e['self_exposure'] for e in r['exposures']))
                self.assertEqual(len(r['agents']),32);self.assertEqual(sum(a['allchoices'] for a in r['agents']),1024)
                self.assertTrue(r['episodes'][0]['strict_final']);self.assertFalse(r['episodes'][0]['scientific_data'])
                self.assertTrue(any(p['unique_peer_contributors_or_readers']>0 for p in r['publications']))

    @unittest.skipUnless(SMOKE.exists(),'Native raw engineering fixtures not present')
    def test_completion_marker_must_select_this_attempt(self):
        with tempfile.TemporaryDirectory() as root:
            home=Path(root);attempt=home/'attempt-one';attempt.mkdir()
            source=SMOKE/'ordinary-TR1-w00-none'
            for name in ('fixture.json','outcome.json','events.jsonl','main_audit.json'):shutil.copyfile(source/name,attempt/name)
            outcome=json.loads((attempt/'outcome.json').read_text())
            (home/'DONE.json').write_text(json.dumps(dict(id=outcome['caseSpec']['id'],attempt='attempt-other',files={})))
            with self.assertRaisesRegex(ValueError,'different attempt'):source_binding(attempt)

    @unittest.skipUnless(SMOKE.exists(),'Native raw engineering fixtures not present')
    def test_real_duplicate_board_and_audit_hash_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            home,m,reused=cached_extract(SMOKE/'ordinary-TR1-w00-none',temp)
            self.assertFalse(reused)
            home2,m2,reused2=cached_extract(SMOKE/'ordinary-TR1-w00-none',temp)
            self.assertTrue(reused2);self.assertEqual(home,home2);self.assertEqual(m,m2)
            self.assertTrue((home/'exposures.csv.gz').is_file())
        r=extract_case(SMOKE/'duplicate-board')
        self.assertTrue(any(e['aggregate_contributor'] and not e['literal_visible'] for e in r['exposures']))
        with tempfile.TemporaryDirectory() as temp:
            temp=Path(temp);source=SMOKE/'ordinary-TR1-w00-none'
            for name in ('fixture.json','outcome.json','events.jsonl','main_audit.json'):shutil.copyfile(source/name,temp/name)
            with (temp/'events.jsonl').open('a') as f:f.write('\n')
            with self.assertRaisesRegex(ValueError,'Raw hash differs'):extract_case(temp)


if __name__=='__main__':unittest.main()
