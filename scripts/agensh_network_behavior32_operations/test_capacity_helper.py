import copy
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import os
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import capacity_helper as m


def job(aid,sid,k=1,state='PENDING',ci=0):
    return dict(id=f'{aid}_{sid}',name=f'nb32-main-v3-main-c{ci}',state=state,gpu=k,qos=m.QOS,
        user='tester',account='cx',own=True,mode='main',array_id=str(aid),shard=sid,composition_index=ci)


def fixture(n=12,throttle=1,k=1):
    spec=dict(main=[dict(id=i,composition_index=0,K=k,case_ids=[str(i)]) for i in range(n)])
    snap=dict(at=1,jobs=[job(1,i,k) for i in range(n)],arrays={'1':dict(throttle=throttle,K=k,composition_index=0)},
        qos_limits=dict(running_jobs=24,submitted_jobs=100,gpus=24))
    return spec,snap


class PlanningTests(unittest.TestCase):
    def test_real_v2_underfill_and_qos_scoped_new_array_priority(self):
        proof=m.ROOT/'results/agensh/network_behavior32/main-v2/operations/array-concurrency-rebalance-20261129T1738Z.json'
        old=json.loads(proof.read_text())['before'];snap=copy.deepcopy(old)
        for j in snap['jobs']:
            j['qos']=m.QOS if j['gpu'] else 'brisket_qos'
        for aid,a in snap['arrays'].items():
            member=next(j for j in snap['jobs'] if j.get('array_id')==aid)
            a.update(K=member['gpu'],composition_index=member['composition_index'])
        snap['qos_limits']=dict(running_jobs=24,submitted_jobs=100,gpus=24)
        spec=json.loads((m.OUT/'allocation_plan.json').read_text())
        plan=m.plan_capacity(spec,snap)
        self.assertEqual(plan['own_committed_gpu'],12);self.assertEqual(plan['other_running_gpu'],1)
        self.assertEqual(plan['gpu_headroom'],11)
        self.assertEqual(plan['status'],'raise_existing_array')
        self.assertEqual(plan['unsubmitted_eligible_shards'],96)
        # CPU jobs in another QoS must not falsely trigger the100-task gate.
        for j in snap['jobs']:
            if not j['own'] and j['state']=='PENDING': j['qos']='brisket_qos'
        plan=m.plan_capacity(spec,snap)
        self.assertEqual(plan['status'],'defer_to_frozen_submitter');self.assertIsNone(plan['change'])

    def test_already_queued_tail_has_capacity_without_new_arrays(self):
        spec,snap=fixture();plan=m.plan_capacity(spec,snap)
        self.assertEqual(plan['status'],'raise_existing_array')
        self.assertEqual(plan['reason'],'all_remaining_eligible_shards_already_queued')
        self.assertEqual(plan['change']['command'],['scontrol','update','JobId=1','ArrayTaskThrottle=2'])

    def test_running_above_throttle_is_reserved_and_increment_uses_actual_count(self):
        spec,snap=fixture()
        for j in snap['jobs'][:3]:j['state']='RUNNING'
        p=m.plan_capacity(spec,snap);self.assertEqual(p['own_committed_gpu'],3);self.assertEqual(p['change']['new'],4)
        snap['jobs'].append(dict(id='other',own=False,gpu=21,state='RUNNING',qos=m.QOS))
        p=m.plan_capacity(spec,snap);self.assertEqual(p['gpu_headroom'],0);self.assertIsNone(p['change'])

    def test_cpu_preempt_jobs_consume_running_job_cap_other_qos_does_not(self):
        spec,snap=fixture()
        snap['jobs'] += [dict(id=str(100+i),own=False,gpu=0,state='RUNNING',qos=m.QOS) for i in range(23)]
        p=m.plan_capacity(spec,snap);self.assertEqual(p['gpu_headroom'],23);self.assertEqual(p['running_job_headroom'],0);self.assertIsNone(p['change'])
        for j in snap['jobs'][-23:]:j['qos']='brisket_qos'
        self.assertEqual(m.plan_capacity(spec,snap)['status'],'raise_existing_array')

    def test_new_array_with_job_room_but_not_gpu_room_keeps_capacity(self):
        spec,snap=fixture();spec['main'].append(dict(id=20,composition_index=1,K=4,case_ids=['20']))
        snap['jobs'].append(dict(id='other',own=False,gpu=22,state='RUNNING',qos=m.QOS))
        self.assertEqual(m.plan_capacity(spec,snap)['status'],'retain_capacity_for_new_array')

    def test_no_boost_unlimited_or_diagnosed_array(self):
        spec,snap=fixture(throttle=0);self.assertIsNone(m.plan_capacity(spec,snap)['change'])
        spec,snap=fixture();self.assertIsNone(m.plan_capacity(spec,snap,diagnosed=[0])['change'])

    def test_pending_tasks_count_toward_submission_limit(self):
        spec,snap=fixture();spec['main'] += [dict(id=30+i,composition_index=1,K=1,case_ids=[str(30+i)]) for i in range(12)]
        snap['jobs'] += [dict(id=str(100+i),own=False,gpu=0,state='PENDING',qos=m.QOS) for i in range(85)]
        p=m.plan_capacity(spec,snap);self.assertEqual(p['qos_submitted_tasks'],97);self.assertEqual(p['status'],'raise_existing_array')


class OwnershipTests(unittest.TestCase):
    def metadata(self):
        return ('JobId=1 ArrayJobId=1 ArrayTaskThrottle=1 JobName=nb32-main-v3-main-c0 '
            'Comment=nb32-main-v3/main/'+ 'f'*64 +' UserId=tester(1) Account=cx QOS=preempt_qos '
            'Command='+str(m.VERSION/'main_worker.sh')+' WorkDir='+str(m.ROOT)+' Partition=preempt TimeLimit=04:00:00 '
            'NumNodes=1 NumCPUs=16 ReqTRES=cpu=16,mem=160G,node=1,gres/gpu=1,gres/gpu:l40s=1 TresPerNode=gres/gpu:L40S:1')

    def test_exact_owner_freeze_worker_ledger_and_shards(self):
        spec,snap=fixture();shards={s['id']:s for s in spec['main']};reg=dict(composition_index=0,K=1,shards=list(shards))
        raw=self.metadata();self.assertEqual(m.authenticate_array('1',raw,snap['jobs'],reg,shards,'f'*64,'tester')['throttle'],1)
        for wrong in [raw.replace('f'*64,'e'*64),raw.replace('UserId=tester','UserId=other'),raw.replace('main_worker.sh','wrong.sh'),raw.replace('160G','80G')]:
            with self.assertRaises(ValueError):m.authenticate_array('1',wrong,snap['jobs'],reg,shards,'f'*64,'tester')
        with self.assertRaises(ValueError):m.authenticate_array('1',raw,snap['jobs'],None,shards,'f'*64,'tester')
        bad=copy.deepcopy(snap['jobs']);bad[0]['shard']=99
        with self.assertRaises(ValueError):m.authenticate_array('1',raw,bad,reg,shards,'f'*64,'tester')

    def test_qos_caps_and_expanded_identity_fail_closed(self):
        self.assertEqual(m.qos_limits('preempt_qos|24|100|gres/gpu=24\n')['submitted_jobs'],100)
        with self.assertRaises(ValueError):m.qos_limits('preempt_qos|24|90|gres/gpu=24')
        with self.assertRaises(ValueError):m.parse_jobs('1_[0-11]|foreign|PENDING|gpu:1|1|preempt_qos|cx|tester','tester')

    def test_journals_cannot_pollute_sbatch_ledgers_or_raw_evidence(self):
        self.assertEqual(m.validate_records_path(m.OUT/'operations/capacity/test'),(m.OUT/'operations/capacity/test').resolve())
        for bad in [m.OUT/'submissions',m.OUT/'controller',m.OUT/'main/episodes',m.OUT/'analysis/submissions']:
            with self.assertRaises(ValueError):m.validate_records_path(bad)

    def test_unrelated_total_job_gpus_override_null_per_node_without_node_multiplier(self):
        j=m.parse_jobs('77|other|RUNNING|N/A|2|preempt_qos|cx|tester','tester')[0]
        self.assertEqual(j['gpu'],0)
        raw='JobId=77 UserId=tester(1) QOS=preempt_qos AllocTRES=cpu=8,node=2,gres/gpu=3,gres/gpu:l40s=3 ReqTRES=cpu=8,gres/gpu=3'
        m.bind_other_allocation(j,raw,'tester');self.assertEqual(j['gpu'],3)
        self.assertEqual(j['gpu_count_source'],'total_job_AllocTRES')
        with self.assertRaises(ValueError):m.total_tres_gpu('gres/gpu=3,gres/gpu:l40s=2')
        with self.assertRaises(ValueError):m.bind_other_allocation(j,raw.replace('UserId=tester','UserId=other'),'tester')

    def test_captured_root_allocation_with_six_submitline_continuations(self):
        proof=json.loads((m.OUT/'operations/capacity-parser-failure-20261129T1948Z.json').read_text())
        captured=proof['ambiguous_rows'][0];job=copy.deepcopy(captured['queried_job'])
        safe=captured['returned_allocation_fields'][0]
        self.assertEqual(len(captured['returned_allocation_fields']),7)
        header=' '.join(k+'='+v for k,v in safe.items())
        raw=header+' SubmitLine=python - <<EOF\n'+'\n'.join(['# command continuation']*6)
        m.bind_other_allocation(job,raw,'tianshim')
        self.assertEqual(job['gpu'],0);self.assertEqual(job['gpu_count_source'],'total_job_AllocTRES')

    def test_submitline_tokens_never_replace_other_allocation_fields(self):
        j=m.parse_jobs('77|other|RUNNING|N/A|1|preempt_qos|cx|tester','tester')[0]
        header='JobId=77 UserId=tester(1) QOS=preempt_qos AllocTRES=cpu=8,gres/gpu=3 ReqTRES=cpu=8,gres/gpu=3'
        text=header+' SubmitLine=echo UserId=attacker(9) AllocTRES=gres/gpu=0\nUserId=attacker(9) AllocTRES=gres/gpu=0'
        m.bind_other_allocation(j,text,'tester');self.assertEqual(j['gpu'],3)
        with self.assertRaises(ValueError):m.bind_other_allocation(j,header+'\n'+header,'tester')
        with self.assertRaises(ValueError):m.bind_other_allocation(j,header+' UserId=attacker(9)','tester')

    def test_main_array_retains_metadata_after_submitline_but_refuses_duplicate_keys(self):
        spec,snap=fixture();shards={s['id']:s for s in spec['main']};reg=dict(composition_index=0,K=1,shards=list(shards))
        raw=self.metadata().replace(' WorkDir=',' SubmitLine=sbatch --comment=safe WorkDir=')
        self.assertEqual(m.authenticate_array('1',raw,snap['jobs'],reg,shards,'f'*64,'tester')['throttle'],1)
        with self.assertRaises(ValueError):m.authenticate_array('1',raw+' UserId=other(2)',snap['jobs'],reg,shards,'f'*64,'tester')
        with self.assertRaises(ValueError):m.authenticate_array('1',raw+'\n'+raw,snap['jobs'],reg,shards,'f'*64,'tester')


class CycleTests(unittest.TestCase):
    @contextmanager
    def acquired(self):yield True

    def test_dry_run_never_mutates_and_failed_update_is_recorded_once(self):
        spec,snap=fixture(180)
        guard=Mock(expected_freeze='f'*64,expected_source='s'*64);guard.ready.return_value=True;guard.completed_shards.return_value=[]
        with tempfile.TemporaryDirectory() as t:
            with patch.object(m,'submission_lock',self.acquired),patch.object(m,'successful_arrays',return_value={}),patch.object(m,'scheduler_snapshot',return_value=snap),patch.object(m.subprocess,'run') as action:
                r=m.cycle(guard,spec,Path(t),False);self.assertEqual(r['status'],'raise_existing_array');action.assert_not_called()
                action.return_value=subprocess.CompletedProcess([],1,'','array disappeared')
                r=m.cycle(guard,spec,Path(t),True);self.assertEqual(r['status'],'update_failed_preserved_no_retry_this_cycle');self.assertEqual(action.call_count,1)
                self.assertEqual(len(list(Path(t).glob('*-intent.json'))),1);self.assertEqual(len(list(Path(t).glob('*-result.json'))),1)

    def test_post_update_race_stops_further_increases_without_rollback(self):
        spec,snap=fixture(180);after=copy.deepcopy(snap);after['arrays']['1']['throttle']=2
        after['jobs'].append(dict(id='other',own=False,gpu=23,state='RUNNING',qos=m.QOS))
        guard=Mock(expected_freeze='f'*64,expected_source='s'*64);guard.ready.return_value=True;guard.completed_shards.return_value=[]
        with tempfile.TemporaryDirectory() as t:
            with patch.object(m,'submission_lock',self.acquired),patch.object(m,'successful_arrays',return_value={}),patch.object(m,'scheduler_snapshot',side_effect=[snap,snap,after]),patch.object(m.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'','')) as action:
                r=m.cycle(guard,spec,Path(t),True)
                self.assertEqual(r['status'],'observed_capacity_race_stop_cycle_no_rollback');self.assertEqual(action.call_count,1)
                self.assertEqual(action.call_args.args[0],['scontrol','update','JobId=1','ArrayTaskThrottle=2'])

    def test_fresh_higher_throttle_never_overwritten_by_stale_plan(self):
        spec,snap=fixture(180);fresh=copy.deepcopy(snap);fresh['arrays']['1']['throttle']=5
        guard=Mock(expected_freeze='f'*64,expected_source='s'*64);guard.ready.return_value=True;guard.completed_shards.return_value=[]
        with tempfile.TemporaryDirectory() as t:
            with patch.object(m,'submission_lock',self.acquired),patch.object(m,'successful_arrays',return_value={}),patch.object(m,'scheduler_snapshot',side_effect=[snap,fresh]),patch.object(m.subprocess,'run') as action:
                r=m.cycle(guard,spec,Path(t),True)
                self.assertEqual(r['status'],'fresh_scheduler_or_diagnosis_changed_no_update');action.assert_not_called()

    def test_shared_lock_contention_stops_before_scheduler_queries(self):
        @contextmanager
        def busy():yield False
        spec,snap=fixture(180);guard=Mock();guard.ready.return_value=True
        with patch.object(m,'submission_lock',busy),patch.object(m,'scheduler_snapshot') as query:
            r=m.cycle(guard,spec,Path('/unused'),True)
            self.assertEqual(r['status'],'submission_lock_busy');query.assert_not_called()

    def test_signal_during_fresh_queries_prevents_next_update(self):
        spec,snap=fixture(180);guard=Mock(expected_freeze='f'*64,expected_source='s'*64)
        guard.ready.return_value=True;guard.completed_shards.return_value=[]
        calls=[]
        def snapshot(*args):
            calls.append(1)
            if len(calls)==2:m.STOP=True
            return snap
        try:
            with tempfile.TemporaryDirectory() as t:
                with patch.object(m,'submission_lock',self.acquired),patch.object(m,'successful_arrays',return_value={}),patch.object(m,'scheduler_snapshot',side_effect=snapshot),patch.object(m.subprocess,'run') as action:
                    r=m.cycle(guard,spec,Path(t),True)
                    self.assertEqual(r['status'],'shutdown_before_update');action.assert_not_called()
        finally:m.STOP=False

    def test_pilot_validation_once_per_process_then_stat_bound_guard(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);out=root/'out';out.mkdir();source=root/'helper.py';source.write_text('same')
            (out/'freeze.json').write_text(json.dumps(dict(files={},metric_runtime_sources={})))
            (out/'pilot_certificate.json').write_text('{}')
            backend=Mock();backend.verify_freeze.return_value='f'*64
            backend.verify_pilot_certificate.return_value=dict(markers={})
            with patch.object(m,'OUT',out),patch.object(m,'ROOT',root),patch.object(m,'__file__',str(source)):
                guard=m.Guard(backend,'f'*64,m.sha(source))
                self.assertTrue(guard.ready());self.assertTrue(guard.ready())
                self.assertEqual(backend.verify_freeze.call_count,1)
                self.assertEqual(backend.verify_pilot_certificate.call_count,1)
                before=source.stat();source.write_text('edit');os.utime(source,ns=(before.st_atime_ns,before.st_mtime_ns))
                with self.assertRaisesRegex(ValueError,'changed'):guard.ready()


if __name__=='__main__':unittest.main()
