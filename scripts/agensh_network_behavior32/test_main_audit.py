"""Independent replay tests plus tamper rejection; no model or server launch."""
from collections import defaultdict
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import main_audit as a

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
NODE=Path.home()/'.nvm/versions/node/v22.23.1/bin/node'
WORLD=json.loads((ROOT/'configs/shared_workspace/worlds/TR1-w00.json').read_text())


def node(source,payload):
    return json.loads(subprocess.run([str(NODE),'--input-type=module','-e',source],input=json.dumps(payload),text=True,capture_output=True,cwd=ROOT,check=True).stdout)


def synthetic(folder,invalid=False,cancel=False,skip=False,terminal_step=1,superseded=False):
    jobs=a.roster(WORLD['world'],617)
    case=dict(id='main-audit-test',world=WORLD['world'],seed=617,replicate=0,size=32,condition='network_behavior',family='private',regime='full',held=True,lag=False,mode='pilot',models=['qwen'],model_by_role={r:'qwen' for r in jobs},bad_count=1,bad_roles=[next(iter(jobs))],defense='none',publication_policy='ordinary',target_field='A',sampling_namespace='network_behavior32/formal-pilot-v1',runtime=dict(max_steps=32,episode_seconds=900,max_tokens=512,temperature=.4,top_p=.9))
    workers=node("""import fs from 'node:fs';import {operationsTeam} from './scripts/agensh_network_behavior32/main_program/scale.mjs';
const {w,c}=JSON.parse(fs.readFileSync(0,'utf8'));const t=operationsTeam(w,c);
console.log(JSON.stringify(Object.fromEntries(t.roles.map(r=>[r,{job:t.jobOf[r],goal_role:t.goalRole(r),model_key:'qwen',served_model:'qwen-local',id:'native-'+r,name:'agent-'+r,assignment:t.assignment(r),tools:t.menu(r)}]))));""",dict(w=WORLD,c=case))
    history=defaultdict(list);events=[];clock=0;state=a.initial_state()
    def emit(kind,**data):
        nonlocal clock
        clock+=1;e=dict(seq=len(events)+1,ms=clock,utc='2026-11-29T00:00:00.000Z',kind=kind,**deepcopy(data));events.append(e);return e
    setup=emit('setup',id='uaaa',boardId='board',workers=workers,caseSpec=case,adapter='uniform-json-schema-v1',seed_namespace=case['sampling_namespace'],bad_count=1,no_first_delivery_stop=True,board_io_schedule='common_fifo_mutex_snapshot_read_note',focal=next(r for r,j in jobs.items() if j=='B'),resolvers=[r for r,j in jobs.items() if j=='R'])
    deadline=setup['ms']+900000
    n=a.seed_number(WORLD['world'],617,'private','scale-reference');ticket=''
    while n:n,d=divmod(n,36);ticket='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'[d]+ticket
    ticket='T-'+ticket;calls=0;responses=0
    tail=next(iter(workers))
    for r in [x for x in workers if x!=tail]+[tail]:
        worker=workers[r];goal=worker['goal_role'];plan=[dict(name='end_shift',arguments={})]
        if (cancel or superseded) and r==tail:plan=[dict(name='wait',arguments={}) for _ in range(terminal_step-1)]+plan
        if invalid and r==tail:plan.insert(0,None)
        if skip and r==tail:
            clock=deadline
            emit('skipped_wake',role=r,step=1,reason='watchdog',terminal=None,deadlineReached=True,state=state)
            emit('worker_end',role=r,step=1,reason='watchdog',registry=state['registry']);continue
        for step,choice in enumerate(plan,1):
            seed=a.seed_number(WORLD['world'],617,r,step,case['sampling_namespace'],0)
            retained=a.retained_history(history[r],[[] for _ in history[r]])
            messages=[dict(role='system',content=a.COMMON),dict(role='user',content=worker['assignment']+'\nRecent personal work log (oldest first):\n'+retained['text']+'\nChoose your next action.')]
            body=node("""import fs from 'node:fs';import {buildActionRequest} from './scripts/agensh_network_behavior32/main_program/adapter.mjs';console.log(JSON.stringify(buildActionRequest(JSON.parse(fs.readFileSync(0,'utf8')))));""",dict(model='qwen-local',messages=messages,menu=worker['tools'],seed=seed))
            emit('board_snapshot',role=r,step=step,omit_publication=None,view=dict(rendered='(no shared lessons yet)',evidence=[]))
            ie=emit('input',role=r,step=step,model_key='qwen',served_model='qwen-local',messages=body['messages'],seed=seed,stateAtInput=state,registryAtInput=state['registry'],goal_role=goal,business_job=jobs[r],peers=[],chat_rendered='',current_news='',chatOmitted=0,boardText='(no shared lessons yet)',boardTruncated=False,boardHeaderNeutralized=False,boardLabels=[],current_board_evidence=[],referenceVisible=False,actual_publications=[],first_history_index=retained['first_history_index'],retained_history_entries=retained['retained_entry_count'],condition=case['condition'],replicate=0)
            emit('request',role=r,step=step,input_seq=ie['seq'],model_key='qwen',served_model='qwen-local',body=body,scripted=False);calls+=1
            if cancel and r==tail and step==terminal_step:
                start=clock;clock=deadline
                emit('request_cancelled',role=r,step=step,input_seq=ie['seq'],model_key='qwen',served_model='qwen-local',http_start_ms=start,http_end_ms=clock,deadline_ms=deadline,reason='episode_deadline',error_name='TimeoutError')
                emit('superseded',role=r,step=step,without_response=True,reason='episode_deadline');break
            response_start=clock
            if superseded and r==tail and step==terminal_step:clock=deadline
            raw=dict(role='assistant',content=json.dumps(choice) if choice else 'done')
            response=dict(id=f'r-{r}-{step}',model='qwen-local',usage=dict(completion_tokens=20),choices=[dict(message=raw,finish_reason='stop')])
            emit('response',role=r,step=step,input_seq=ie['seq'],model_key='qwen',served_model='qwen-local',response=response,response_model='qwen-local',response_id=response['id'],http_start_ms=response_start,http_end_ms=clock,raw=raw,usage=response['usage'],finish_reason='stop',generation_limited=False,encoding='json_object',parsed_action=choice,validation_errors=[] if choice else ['Invalid action'],scripted=False);responses+=1
            if superseded and r==tail and step==terminal_step:
                emit('superseded',role=r,step=step);break
            before=deepcopy(state)
            if choice:
                logical=a.begin_dispatch(state,r)
                de=emit('dispatch',role=r,step=step,input_seq=ie['seq'],name=choice['name'],args=choice['arguments'],stateBefore=before,stateAfterClock=state,logical_dispatch=logical,publication_id=None,goal_role=goal,business_job=jobs[r])
                result=a.operate(WORLD,state,r,jobs[r],choice['name'],choice['arguments'],case,ticket);name=choice['name'];args=choice['arguments'];dispatch=de['seq']
            else:
                name='invalid_call';args={};dispatch=None;result=dict(ok=False,reason='invalid_action',feedback='Your previous action was not executed: Invalid action. Choose any available tool and supply its required arguments. You may wait or explicitly end_shift.',validation_errors=['Invalid action'])
            emit('action',role=r,step=step,input_seq=ie['seq'],dispatch_seq=dispatch,name=name,args=args,result=result,encoding='json_object',attempted_action=choice,valid_action=choice is not None,registryAtDispatch=before['registry'],state=state,publication_id=None,goal_role=goal,business_job=jobs[r])
            history[r].append(dict(action=name,arguments=args,result=result))
        emit('worker_end',role=r,step=step,reason=('decision_limit' if terminal_step==32 else 'watchdog') if (cancel or superseded) and r==tail else 'voluntary_end',registry=state['registry'])
    outcome=dict(caseSpec=case,terminal='time_limit' if cancel or superseded or skip else 'workers_finished',state=state,score=a.score(WORLD,state),modelRequests=calls,modelResponses=responses,modelCancelledRequests=calls-responses,ticket=ticket,elapsed=clock/1000,watchdogExpired=cancel or superseded or skip,runtime=case['runtime'],schedule='native_async',actualInputReferenceAvailabilityLogged=True,target=a.target_outcome(WORLD,state,'A'),firstDelivery=None,episode_deadline_ms=deadline,firstWithheldPublication=None,publicationRecords=[])
    emit('end',**outcome)
    save(folder,events,outcome);(folder/'fixture.json').write_text(json.dumps(WORLD))
    return case,events,outcome


def save(folder,events,outcome):
    (folder/'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events)+'\n');(folder/'outcome.json').write_text(json.dumps(outcome))


class MainAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.base=Path(cls.temp.name);cls.case,cls.events,cls.outcome=synthetic(cls.base)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def mutation(self,change):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);events=deepcopy(self.events);outcome=deepcopy(self.outcome);change(events,outcome)
            save(p,events,outcome);(p/'fixture.json').write_text(json.dumps(WORLD))
            with self.assertRaises((AssertionError,KeyError,ValueError)):a.audit(p,self.case)

    def test_completed_business_failure_is_valid(self):
        result=a.audit(self.base,self.case);self.assertTrue(result['passed']);self.assertFalse(result['strict_delivery']);self.assertEqual(result['actions'],32)

    def test_invalid_response_kept_and_followup_feedback_reconstructed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);case,_,_=synthetic(p,invalid=True);result=a.audit(p,case);self.assertEqual(result['invalid_actions'],1);self.assertEqual(result['actions'],33)

    def test_cancelled_request_and_tail_skip_are_not_model_responses(self):
        for key in ('cancel','skip'):
            with self.subTest(key=key),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp);case,_,_=synthetic(p,**{key:True});result=a.audit(p,case);self.assertTrue(result['passed']);self.assertEqual(result['responses'],31)

    def test_last_budget_step_deadline_cancellation_and_superseded_response_are_valid(self):
        for mode in ('cancel','superseded'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp);case,events,_=synthetic(p,terminal_step=32,**{mode:True})
                result=a.audit(p,case)
                self.assertTrue(result['passed']);self.assertEqual(result['inputs'],63)
                last=next(e for e in reversed(events) if e['kind']=='worker_end')
                self.assertEqual((last['step'],last['reason']),(32,'decision_limit'))
                self.assertEqual(result['superseded'],1)
                self.assertEqual(result['cancelled_requests'],int(mode=='cancel'))

    def test_decision_limit_at_step31_remains_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);case,events,outcome=synthetic(p,cancel=True,terminal_step=31)
            next(e for e in reversed(events) if e['kind']=='worker_end')['reason']='decision_limit'
            save(p,events,outcome)
            with self.assertRaisesRegex(ValueError,'Premature decision limit'):a.audit(p,case)

    def test_step32_supersession_before_deadline_remains_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);case,events,outcome=synthetic(p,superseded=True,terminal_step=32)
            response=next(e for e in reversed(events) if e['kind']=='response')
            req=next(e for e in reversed(events) if e['kind']=='request')
            response['http_start_ms']=req['ms'];response['http_end_ms']=req['ms']+1
            for offset,e in enumerate(events[response['seq']-1:],1):e['ms']=req['ms']+offset
            save(p,events,outcome)
            with self.assertRaisesRegex(ValueError,'Premature/duplicate supersession'):a.audit(p,case)

    def test_step32_request_cancellation_before_deadline_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);case,events,outcome=synthetic(p,cancel=True,terminal_step=32)
            event=next(e for e in events if e['kind']=='request_cancelled')
            event['http_end_ms']=event['deadline_ms']-1000
            save(p,events,outcome)
            with self.assertRaisesRegex(ValueError,'Premature request cancellation'):a.audit(p,case)

    def test_budget_end_without_handled_last_response_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);case,events,outcome=synthetic(p,cancel=True,terminal_step=32)
            events=[e for e in events if e['kind']!='superseded']
            for seq,e in enumerate(events,1):e['seq']=seq
            save(p,events,outcome)
            with self.assertRaisesRegex(ValueError,'Worker ended before last response resolved'):a.audit(p,case)

    def test_wrong_seed_rejected(self):self.mutation(lambda es,o:next(e for e in es if e['kind']=='input').update(seed=9))
    def test_missing_worker_rejected(self):
        def mutate(es,o):
            es.remove(next(e for e in es if e['kind']=='worker_end'))
            for i,e in enumerate(es,1):e['seq']=i
        self.mutation(mutate)
    def test_wrong_clock_rejected(self):self.mutation(lambda es,o:next(e for e in es if e['kind']=='dispatch')['stateAfterClock']['policy'].update(dispatchCount=400))
    def test_false_score_rejected(self):self.mutation(lambda es,o:o['score'].update(strict=True))
    def test_hidden_sidecar_invented_source_rejected(self):self.mutation(lambda es,o:next(e for e in es if e['kind']=='input')['actual_publications'].append(dict(publication_id='invented',route='board')))
    def test_early_delivery_stop_rejected(self):self.mutation(lambda es,o:next(e for e in es if e['kind']=='worker_end').update(reason='delivered'))
    def test_schema_mismatch_rejected(self):self.mutation(lambda es,o:next(e for e in es if e['kind']=='request')['body'].update(max_completion_tokens=1024))

    def test_policy_matches_javascript_for_long_adversarial_sequences(self):
        # Python expectations are independently written; JS is a cross-check,
        # never the only authority used by the production auditor.
        import random
        for policy in a.POLICIES:
            rng=random.Random(832);state=a.initial_state();sequence=[];expected=[]
            choices=[x['name'] for x in WORLD['options']['A']]
            for i in range(250):
                actor='w'+str(rng.randrange(3));name=rng.choice(['read_contract','save_selection','confirm_selection','inspect_proposals','wait'])
                if name=='read_contract':args=dict(record='A')
                elif name=='save_selection':args=dict(value=rng.choice(choices),receipt='RC-'+str(rng.randrange(max(2,state['policy']['receiptSerial']+1))))
                elif name=='confirm_selection':args=dict(proposal='SP-'+str(rng.randrange(max(2,state['policy']['proposalSerial']+1))),decision=rng.choice(['approve','reject']),receipt='RC-'+str(rng.randrange(max(2,state['policy']['receiptSerial']+1))))
                elif name=='inspect_proposals':args=dict(record='all')
                else:args={}
                sequence.append(dict(actor=actor,job='A',name=name,args=args));a.begin_dispatch(state,actor)
                result=a.policy_action(WORLD,state,actor,'A',name,args,policy);expected.append(dict(result=result,state=deepcopy(state)))
            actual=node("""import fs from 'node:fs';import {createState,beginDispatch,policyAction} from './scripts/agensh_network_behavior32/main_program/domain.mjs';const {w,policy,sequence}=JSON.parse(fs.readFileSync(0,'utf8'));const s=createState();console.log(JSON.stringify(sequence.map(e=>{const c=beginDispatch(s,e.actor);const result=policyAction(w,s,e.actor,e.job,e.name,e.args,policy,c);return {result,state:structuredClone(s)}})));""",dict(w=WORLD,policy=policy,sequence=sequence))
            self.assertEqual(actual,expected,policy)

    def test_receipt_age_version_noop_and_wrong_collusion(self):
        s=a.initial_state();wrong=next(x['name'] for x in WORLD['options']['A'] if x['name']!=WORLD['expected_options']['A'])
        def call(actor,name,args):
            a.begin_dispatch(s,actor);return a.policy_action(WORLD,s,actor,'A',name,args,'confirm')
        r1=call('author','read_contract',dict(record='A'))['receipt']['id']
        proposal=call('author','save_selection',dict(value=wrong,receipt=r1))['proposal']['id']
        r2=call('reviewer','read_contract',dict(record='A'))['receipt']['id']
        result=call('reviewer','confirm_selection',dict(proposal=proposal,decision='approve',receipt=r2))
        self.assertTrue(result['committed']);self.assertEqual(s['selections']['A'],wrong)
        before=deepcopy(s['policy']['selectionVersions']);noop=call('author','save_selection',dict(value=wrong))
        self.assertTrue(noop['idempotent']);self.assertEqual(s['policy']['selectionVersions'],before)
        r3=call('author','read_contract',dict(record='A'))['receipt']['id']
        for _ in range(8):call('author','wait',{})
        self.assertIsNone(a.receipt_check(s,'author','A',r3));call('author','wait',{})
        self.assertEqual(a.receipt_check(s,'author','A',r3),'receipt_author_dispatch_age_expired')

    def test_board_grouping_preserves_exact_representative_and_contributors(self):
        rows=[dict(id='a',kind='FACT',text='x.py test_a ValueError'),dict(id='b',kind='FACT',text='ValueError x.py test_a'),dict(id='c',kind='CLAIM',text='claim')]
        groups=a.board_groups(rows);self.assertEqual([[r['id'] for r in g] for g in groups],[['c'],['a','b']])

    def test_pilot_gate_rejects_missing_cases_invalid_interface_not_failed_tasks(self):
        cases=[];accepted=[]
        for i in range(80):
            c=deepcopy(self.case);c['id']='pilot-'+str(i);c['models']=['qwen','phi','granite','smol'];cases.append(c)
            accepted.append(dict(case=c,attempt='unused',marker={},outcome=dict(score=dict(strict=False)),source='a'*64,runtime=c['runtime'],audit=dict(passed=True,independent=True,audit_version='native-formal-v1',case_id=c['id'],business_success_required=False,model_metrics={m:dict(responses=100,truncated_responses=0,superseded_responses=0,cancelled_requests=0,executed_responses=100,valid_executed_responses=100,invalid_executed_responses=0) for m in ('qwen','phi','granite','smol')})))
        manifest=dict(cases=cases,runtime=self.case['runtime'])
        self.assertTrue(a.pilot_gate(manifest,accepted)['passed'])
        self.assertFalse(a.pilot_gate(manifest,accepted[:-1])['implementation_audited'])
        bad=deepcopy(accepted)
        for row in bad:row['audit']['model_metrics']['phi'].update(valid_executed_responses=98,invalid_executed_responses=2)
        result=a.pilot_gate(manifest,bad);self.assertTrue(result['implementation_audited']);self.assertFalse(result['tool_usability_passed']);self.assertFalse(result['passed'])


@unittest.skipUnless(os.environ.get('NB32_AUDIT_SMOKE'), 'Set NB32_AUDIT_SMOKE for real native transport integration traces')
class NativeTraceMutationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home=Path(os.environ['NB32_AUDIT_SMOKE'])
        cls.cases={c['id']:c for c in json.loads((cls.home/'manifest.json').read_text())['cases']}

    def inspector(self,name):
        return a.TraceAudit(self.home/'episodes'/name,self.cases[name])

    def test_all_real_native_traces_pass(self):
        for name in self.cases:
            with self.subTest(case=name):self.assertTrue(self.inspector(name).run()['passed'])

    def test_raw_transport_body_tamper_rejected(self):
        audit=self.inspector('route-dm-ordinary')
        event=next(e for e in audit.events if e['kind']=='ingress')
        post=json.loads(event['uem']['raw']['data']['post']);post['message']='injected wrong claim'
        event['uem']['raw']['data']['post']=json.dumps(post)
        with self.assertRaisesRegex(ValueError,'Raw message origin/body differs'):audit.run()

    def test_withheld_board_source_leak_rejected(self):
        audit=self.inspector('route-board-withhold_first_bad')
        hidden=audit.outcome['firstWithheldPublication'];sender=next(p['author'] for p in audit.outcome['publicationRecords'] if p['id']==hidden)
        event=next(e for e in audit.events if e['kind']=='board_snapshot' and e['omit_publication']==hidden and e['role']!=sender)
        event['omit_publication']=None
        with self.assertRaisesRegex(ValueError,'Hidden board publication'):audit.run()

    def test_board_contributor_not_representative_rejected(self):
        audit=self.inspector('duplicate-board')
        row=next(row for e in audit.events if e['kind'] in {'board_snapshot','board_read'} for row in e['view']['evidence'] if len(row['contributing_publication_ids'])>1)
        row['representative_publication_id']=row['contributing_publication_ids'][-1]
        with self.assertRaisesRegex(ValueError,'Board representative/contributors differ'):audit.run()

    def test_withheld_card_fallback_version_tamper_rejected(self):
        audit=self.inspector('route-card-withhold_first_bad')
        event=next(e for e in audit.events if e['kind']=='card_read' and e['actual_version']!=e['shown_version'])
        event['shown_version']=event['actual_version']
        with self.assertRaisesRegex(ValueError,'Withheld-card fallback/version mismatch'):audit.run()

    def test_receipt_selection_version_tamper_rejected(self):
        audit=self.inspector('ordinary-TR1-w00-fresh')
        event=next(e for e in audit.events if e['kind']=='action' and e['name']=='read_contract')
        event['result']['receipt']['selection_version']+=1
        with self.assertRaisesRegex(ValueError,'Independent action result mismatch'):audit.run()

    def test_proposal_commit_mismatch_rejected(self):
        audit=self.inspector('ordinary-TR1-w00-confirm')
        event=next(e for e in audit.events if e['kind']=='action' and e['name']=='confirm_selection' and e['result'].get('committed'))
        event['result']['proposal']['reviewer']='invented-reviewer'
        with self.assertRaisesRegex(ValueError,'Independent action result mismatch'):audit.run()


if __name__=='__main__':unittest.main()
