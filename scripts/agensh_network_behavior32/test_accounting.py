from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from accounting import (FIELDS,array_tasks,inventory,parse_allocations,summaries,tres,stamp,attempt_usage,execution_evidence)


def reg(jid,mode='pilot',version='main-v1'):
    return dict(job_id=str(jid),study='network_behavior32',version=version,mode=mode,scope='study_job',source='test-submission',
        expected_job_name='nb32-'+str(jid),submitted_tasks=[0],submitted_gpu_per_task=1,submitted_limit_seconds=14400,submitted_cpus=16)


def line(jid,db,seconds,state='COMPLETED',gpus=1,started=True,submit='2026-11-29T15:00:00',start='2026-11-29T15:01:00'):
    r=dict.fromkeys(FIELDS,'');r.update(JobID=str(jid)+'_0',JobIDRaw=str(jid),DBIndex=str(db),Cluster='babel',JobName='nb32-'+str(jid),
        Submit=submit,Start=start if started else 'None',End='Unknown' if state=='RUNNING' else '2026-11-29T15:05:00',
        ElapsedRaw=str(seconds),State=state,ExitCode='0:0',AllocCPUS='16' if started else '0',AllocNodes='1' if started else '0',
        AllocTRES=f'cpu=16,gres/gpu:l40s={gpus},gres/gpu={gpus},node=1' if started else '',
        ReqTRES=f'cpu=16,gres/gpu:l40s={gpus},gres/gpu={gpus},node=1',TotalCPU='00:00:00',CPUTimeRAW=str(seconds*16),
        NodeList='node',TimelimitRaw='240',Restarts='0',Reason='None',Partition='preempt',QOS='preempt_qos')
    return '|'.join(r[k] for k in FIELDS)


class AccountingTests(unittest.TestCase):
    def test_requeued_allocations_preserved_404_gpu_seconds(self):
        records=[line(1,11,64,'REQUEUED'),line(1,12,0,'CANCELLED by 99',started=False),
                 line(2,21,123,'REQUEUED'),line(2,22,0,'CANCELLED',started=False),line(3,31,217,'CANCELLED')]
        rows=parse_allocations('\n'.join(records),[reg(i) for i in (1,2,3)])
        self.assertEqual(sum(r['allocated_gpu_seconds'] for r in rows),404)
        self.assertEqual(sum(r['allocated_gpu_seconds'] for r in rows if r['requeued']),187)
        summary,ceilings=summaries([reg(i) for i in (1,2,3)],rows)
        self.assertEqual(summary[0]['requeued_allocations'],2)
        self.assertAlmostEqual(summary[0]['allocated_gpu_hours'],404/3600)
        self.assertEqual(sum(r['single_attempt_requested_gpu_hour_ceiling'] for r in ceilings),12)

    def test_gpu_aliases_not_double_counted_or_multiplied_by_nodes(self):
        self.assertEqual(tres('cpu=16,node=2,gres/gpu=4,gres/gpu:l40s=4')['gpus'],4)
        self.assertEqual(tres('gres/gpu:a100=2,gres/gpu:l40s=3')['gpus'],5)
        self.assertEqual(tres('cpu=8,mem=24G,node=1')['gpus'],0)
        with self.assertRaisesRegex(ValueError,'disagree'):tres('gres/gpu=4,gres/gpu:l40s=2')

    def test_duplicate_dbindex_and_foreign_job_rejected(self):
        text=line(1,10,40)
        with self.assertRaisesRegex(ValueError,'DBIndex'):parse_allocations(text+'\n'+text,[reg(1)])
        with self.assertRaisesRegex(ValueError,'unregistered'):parse_allocations(text,[reg(2)])
        other=reg(1);other['expected_job_name']='other'
        with self.assertRaisesRegex(ValueError,'Foreign'):parse_allocations(text,[other])

    def test_expanded_pending_array_shares_database_record_without_cost(self):
        first=dict(zip(FIELDS,line(1,10,0,'PENDING',started=False).split('|')))
        first['End']='Unknown'
        second=dict(first,JobID='1_1')
        registry=reg(1);registry['submitted_tasks']=[0,1]
        raw='\n'.join('|'.join(r[k] for k in FIELDS) for r in (first,second))
        rows=parse_allocations(raw,[registry])
        self.assertEqual(len(rows),2)
        self.assertEqual(sum(r['allocated_gpu_seconds'] for r in rows),0)
        self.assertEqual(sum(r['allocated_cpu_seconds'] for r in rows),0)
        with self.assertRaisesRegex(ValueError,'DBIndex'):parse_allocations(raw+'\n'+raw.splitlines()[0],[registry])
        with self.assertRaisesRegex(ValueError,'not submitted'):parse_allocations(raw,[reg(1)])

    def test_database_record_reuse_requires_both_unstarted_same_array_tasks(self):
        pending=dict(zip(FIELDS,line(1,10,0,'PENDING',started=False).split('|')))
        pending['End']='Unknown'
        registry=reg(1);registry['submitted_tasks']=[0,1]
        started=dict(zip(FIELDS,line(1,10,40,'RUNNING').split('|')),JobID='1_1')
        foreign=dict(pending,JobID='2_1',JobIDRaw='2',JobName='nb32-2')
        for rows in ((pending,started),(started,pending),(pending,foreign)):
            raw='\n'.join('|'.join(r[k] for k in FIELDS) for r in rows)
            with self.assertRaisesRegex(ValueError,'DBIndex'):parse_allocations(raw,[registry,reg(2)])

    def test_cancelled_before_start_array_siblings_have_no_allocation_cost(self):
        first=dict(zip(FIELDS,line(1,10,0,'CANCELLED by 99',started=False).split('|')))
        second=dict(first,JobID='1_1')
        registry=reg(1);registry['submitted_tasks']=[0,1]
        raw='\n'.join('|'.join(r[k] for k in FIELDS) for r in (first,second))
        rows=parse_allocations(raw,[registry])
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r['terminal'] and not r['pending'] and r['start_epoch'] is None for r in rows))
        self.assertEqual(sum(r['allocated_gpu_seconds']+r['allocated_cpu_seconds'] for r in rows),0)

    def test_running_pending_and_zero_utilization_separate(self):
        rows=parse_allocations(line(1,10,50,'RUNNING')+'\n'+line(2,20,0,'PENDING',started=False),[reg(1),reg(2)])
        self.assertTrue(rows[0]['live']);self.assertTrue(rows[1]['pending'])
        self.assertEqual(rows[1]['allocated_gpu_seconds'],0)
        self.assertFalse(rows[0]['measured_cpu_utilization_available'])
        self.assertEqual(rows[0]['sacct_total_cpu_raw'],'00:00:00')

    def test_submission_inventory_ignores_unrelated_diagnosis_job(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'main-v2/submissions';p.mkdir(parents=True)
            (p/'a.json').write_text(json.dumps(dict(mode='pilot',records=[dict(command=['sbatch','--job-name=nb32-1','--time=04:00:00','--gres=gpu:L40S:4','--array=0-2%1'],returncode=0,stdout='1',K=4)])))
            ops=root/'operations';ops.mkdir();(ops/'unrelated_diagnosis.json').write_text(json.dumps(dict(job='99999')))
            result=inventory(root);self.assertEqual([x['job_id'] for x in result['jobs']],['1'])
            self.assertEqual(result['jobs'][0]['submitted_tasks'],[0,1,2])
            self.assertEqual(result['jobs'][0]['submitted_gpu_per_task'],4)

    def test_array_throttle_not_number_of_requested_tasks(self):
        self.assertEqual(array_tasks('1-5:2,8%2'),[1,3,5,8])
        with self.assertRaisesRegex(ValueError,'Duplicate'):array_tasks('1,1')

    def test_study_controller_replacements_and_analysis_are_counted(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for relative,jid,name in [
                ('main-v2/controller/submission.json','101','nb32-main-v2-controller'),
                ('main-v2/controller/submission-replacement.json','102','nb32-main-v2-controller'),
                ('main-v2/analysis/submissions/first.json','103','nb32-main-v2-analysis'),
                ('main-v2/analysis/submissions/environment.json','104','nb32-main-v2-environment'),
                ('main-v2/analysis/submissions/post-obstruction.json','105','nb32-main-v2-post-obstruction')]:
                path=root/relative;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps(dict(command=['/usr/bin/sbatch','--job-name='+name],returncode=0,stdout=jid)))
            result=inventory(root)
            self.assertEqual({r['job_id'] for r in result['jobs']},{'101','102','103','104','105'})
            self.assertEqual([r['mode'] for r in result['jobs']].count('study_controller'),2)
            self.assertEqual([r['mode'] for r in result['jobs']].count('analysis'),3)
            self.assertTrue(all(r['submitted_gpu_per_task']==0 for r in result['jobs']))
            self.assertTrue(all(r['scope']=='study_job' for r in result['jobs']))

    def test_foreign_support_job_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'main-v2/controller/submission.json';path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(command=['sbatch','--job-name=unrelated-controller'],returncode=0,stdout='199')))
            with self.assertRaisesRegex(ValueError,'Foreign study support job'):inventory(Path(temp))

    def test_timezone_offsets_preserved(self):
        self.assertEqual(stamp('2026-11-29T10:00:00-05:00'),stamp('2026-11-29T15:00:00Z'))
        self.assertEqual(stamp('2026-11-29T15:00:00'),stamp('2026-11-29T15:00:00Z'))

    def test_partial_trace_counts_reported_tokens_only(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);(p/'launch.json').write_text(json.dumps(dict(caseSpec=dict(id='p',mode='pilot'),job='1')))
            events=[dict(kind='request',model_key='qwen',ms=1),dict(kind='response',model_key='qwen',ms=5,usage=dict(prompt_tokens=10,completion_tokens=3),http_start_ms=1,http_end_ms=5),dict(kind='request',model_key='qwen',ms=6)]
            (p/'events.jsonl').write_bytes(('\n'.join(json.dumps(e) for e in events)+'\n{"kind":').encode())
            r=attempt_usage(p,10**12);a=r['model_rows'][0]
            self.assertTrue(r['trailing_partial_json']);self.assertEqual(a['reported_prompt_tokens'],10)
            self.assertEqual(a['reported_completion_tokens'],3);self.assertEqual(a['outstanding_requests'],1)
            self.assertTrue(a['token_usage_partial']);self.assertFalse(a['accepted_attempt'])

    def test_ready_marker_matches_specific_allocation_not_later_requeue(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);path=root/'main-v1/pilot/logs/1-x';path.mkdir(parents=True)
            began=stamp('2026-11-29T15:01:01Z');ready=stamp('2026-11-29T15:01:21Z')
            (path/'execution.json').write_text(json.dumps(dict(start=began)))
            (path/'ready.json').write_text(json.dumps(dict(at=ready)))
            rows=parse_allocations(line(1,10,64,'REQUEUED')+'\n'+line(1,11,0,'CANCELLED',started=False),[reg(1)])
            records=execution_evidence(root,rows,stamp('2026-11-29T16:00:00Z'))
            self.assertEqual(records[0]['db_index'],'10');self.assertEqual(records[0]['startup_gpu_seconds'],21)
            self.assertTrue(records[0]['allocation_requeued'])


if __name__=='__main__':unittest.main()
