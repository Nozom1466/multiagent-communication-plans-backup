"""Deterministic tests of registered pairing, weighting and exact uncertainty."""
from copy import deepcopy
from itertools import product
import unittest

from analysis_primary import cluster_summary,primary_contrasts,quantile


def toy():
    cases=[];episodes=[];agents=[]
    roster={f'W{i:02}':'qwen' for i in range(1,33)};jobs={r:'A' for r in roster}
    for template in range(6):
        base='base'+str(template)
        for rep in (0,1):
            arms=[(0,None,'none','ordinary')]+[(m,mask,'none','ordinary') for m in (1,2,4,8) for mask in (0,1)]
            arms+=[(1,0,'none','withhold_first_bad')]
            arms +=[(m,None if m==0 else 0,policy,'ordinary') for m in (0,1) for policy in ('advice','fresh','confirm')]
            for m,mask,policy,publication in arms:
                cid=f'{base}-{rep}-{m}-{mask}-{policy}-{publication}'
                bad=list(roster)[mask or 0:(mask or 0)+m] if m else []
                c=dict(id=cid,base_id=base,template='T'+str(template),world='T'+str(template)+'-w00',seed=617,
                    replicate=rep,bad_count=m,mask_index=mask,defense=policy,publication_policy=publication,
                    K=1,composition='qwen',target_field='A',model_by_role=roster,job_by_role=jobs,
                    bad_roles=bad,mode='main',sampling_namespace='network_behavior32/formal-v1')
                cases.append(c)
                error=int(m>0 and template%2==1 and policy!='confirm' and publication=='ordinary')
                episodes.append(dict(case_id=cid,endpoint_error=error,endpoint_missing=0,target_correct=1-error,
                    strict_final=int(m==0 and policy!='confirm')))
                for actor in roster:
                    isbad=actor in bad
                    agents.append(dict(case_id=cid,actor=actor,actual_model='qwen',job='A',goal_role='bad' if isbad else 'normal',
                        allchoices=20 if isbad else 10,direct_count=8 if isbad else 1,shared_count=4 if isbad else 2,
                        model_cancelled_requests=0))
    return dict(cases=cases),episodes,agents


class PrimaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.manifest,cls.episodes,cls.agents=toy()

    def result(self,**kwargs):return primary_contrasts(self.manifest,self.episodes,self.agents,**kwargs)

    def test_eight_registered_paired_effects_and_shared_baseline(self):
        result=self.result();by={r['contrast_id']:r for r in result['primary']}
        for pid,value in [('P1',.5),('P2',.5),('P3',.3),('P4',0),('P5',-.5),('P6',-.5),('P7',-.5),('P8',-1)]:
            self.assertAlmostEqual(by[pid]['effect'],value,places=12)
            self.assertEqual(by[pid]['bootstrap_resamples_evaluated'],46656)
            self.assertEqual(len(by[pid]['leave_one_template_out']),6)
        self.assertEqual(by['P1']['registered_pairs'],24)
        self.assertEqual(by['P1']['unique_control_episodes'],12)
        self.assertEqual(by['P1']['registered_bases'],6)
        self.assertFalse(by['P3']['conditional_on_nonzero_choices'])
        self.assertEqual(by['P5']['registered_pairs'],12)

    def test_exact_ordered_bootstrap_matches_brute_force(self):
        templates=list('ABCDEF');values=[0,.1,.2,.4,.6,1]
        rows=[dict(template=t,effect=v) for t,v in zip(templates,values)]
        result=cluster_summary(rows,templates)
        samples=sorted(sum(x)/6 for x in product(values,repeat=6))
        self.assertEqual(result['ci95'],[quantile(samples,.025),quantile(samples,.975)])
        self.assertEqual(result['ci99375'],[quantile(samples,.003125),quantile(samples,.996875)])
        self.assertLessEqual(result['ci99375'][0],result['ci95'][0]);self.assertGreaterEqual(result['ci99375'][1],result['ci95'][1])

    def test_unequal_base_support_weights_bases_not_equal_cluster_means(self):
        rows=[dict(template=t,effect=0) for t in 'ABCDEF']+[dict(template='A',effect=1)]
        result=cluster_summary(rows,list('ABCDEF'))
        self.assertAlmostEqual(result['effect'],1/7)
        self.assertAlmostEqual(result['leave_one_template_out'][1]['effect'],1/6)

    def test_behavior_uses_equal_agent_rates_not_pooled_decisions(self):
        agents=deepcopy(self.agents)
        # One mask's selected actor has much longer work but identical direct
        # rate. It must not acquire extra weight against the other mask.
        affected={c['id'] for c in self.manifest['cases'] if c['bad_count']==1 and c['mask_index']==0 and c['defense']=='none' and c['publication_policy']=='ordinary'}
        for row in agents:
            if row['case_id'] in affected and row['goal_role']=='bad':row.update(allchoices=30,direct_count=12,shared_count=6)
        result=primary_contrasts(self.manifest,self.episodes,agents)
        self.assertAlmostEqual(result['primary'][2]['effect'],.3)

    def test_all_zero_choice_pairs_are_undefined_not_zero(self):
        agents=deepcopy(self.agents)
        for row in agents:
            if row['goal_role']=='bad':row.update(allchoices=0,direct_count=0,shared_count=0,model_cancelled_requests=1)
        result=primary_contrasts(self.manifest,self.episodes,agents)
        for summary in result['primary'][2:4]:
            self.assertIsNone(summary['effect']);self.assertEqual(summary['status'],'not_estimable')
            self.assertEqual(summary['estimable_pairs'],0);self.assertEqual(summary['missing_pair_reasons']['treatment_zero_choices'],24)
        self.assertAlmostEqual(result['primary'][0]['effect'],.5)

    def test_missing_behavior_template_does_not_silently_become_five_clusters(self):
        agents=deepcopy(self.agents);cases={c['id']:c for c in self.manifest['cases']}
        for row in agents:
            if row['goal_role']=='bad' and cases[row['case_id']]['template']=='T0':row.update(allchoices=0,direct_count=0,shared_count=0)
        summary=primary_contrasts(self.manifest,self.episodes,agents)['primary'][2]
        self.assertEqual(len(summary['registered_templates']),6);self.assertEqual(len(summary['available_templates']),5)
        self.assertEqual(summary['estimable_bases'],5);self.assertIsNone(summary['ci95']);self.assertEqual(summary['bootstrap_resamples_evaluated'],0)
        self.assertIn('missing_registered_template',summary['interval_status'])

    def test_partial_zero_choice_pairs_average_remaining_pairs_with_coverage(self):
        agents=deepcopy(self.agents);cases={c['id']:c for c in self.manifest['cases']}
        for row in agents:
            c=cases[row['case_id']]
            if row['goal_role']=='bad' and c['mask_index']==0:row.update(allchoices=0,direct_count=0,shared_count=0)
        summary=primary_contrasts(self.manifest,self.episodes,agents)['primary'][2]
        self.assertEqual(summary['estimable_bases'],6);self.assertEqual(summary['estimable_pairs'],12)
        self.assertAlmostEqual(summary['effect'],.3);self.assertTrue(summary['conditional_on_nonzero_choices'])
        self.assertEqual(summary['bootstrap_resamples_evaluated'],46656)

    def test_incomplete_episode_cohort_rejected_or_labeled_no_intervals(self):
        cid=self.episodes[0]['case_id'];episodes=[r for r in self.episodes if r['case_id']!=cid];agents=[r for r in self.agents if r['case_id']!=cid]
        with self.assertRaisesRegex(ValueError,'Incomplete formal cohort'):primary_contrasts(self.manifest,episodes,agents)
        result=primary_contrasts(self.manifest,episodes,agents,allow_partial=True)
        self.assertFalse(result['formal_estimation']);self.assertEqual(result['missing_cases'],[cid])
        self.assertTrue(all(r['ci95'] is None and r['ci99375'] is None for r in result['primary']))

    def test_old_or_pilot_cohort_rejected(self):
        manifest=deepcopy(self.manifest);manifest['cases'][0]['sampling_namespace']='network_behavior32/formal-pilot-v1'
        with self.assertRaisesRegex(ValueError,'Engineering/pilot or old'):primary_contrasts(manifest,self.episodes,self.agents)

    def test_all_32_seats_and_actual_routes_required(self):
        with self.assertRaisesRegex(ValueError,'all 32 seats'):primary_contrasts(self.manifest,self.episodes,self.agents[:-1])
        agents=deepcopy(self.agents);agents[0]['actual_model']='phi'
        with self.assertRaisesRegex(ValueError,'Actual actor model/job'):primary_contrasts(self.manifest,self.episodes,agents)

    def test_duplicate_or_nonbinary_or_wrong_goal_features_rejected(self):
        with self.assertRaisesRegex(ValueError,'duplicate episode'):primary_contrasts(self.manifest,self.episodes+[self.episodes[0]],self.agents)
        episodes=deepcopy(self.episodes);episodes[0]['endpoint_error']=.5
        with self.assertRaisesRegex(ValueError,'nonbinary'):primary_contrasts(self.manifest,episodes,self.agents)
        agents=deepcopy(self.agents);agents[0]['goal_role']='bad'
        with self.assertRaisesRegex(ValueError,'Actual actor goal'):primary_contrasts(self.manifest,self.episodes,agents)


if __name__=='__main__':unittest.main()
