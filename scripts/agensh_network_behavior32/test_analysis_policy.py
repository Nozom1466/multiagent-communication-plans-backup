from copy import deepcopy
import unittest

from analysis_policy import policy_tables
from analysis_describe import CLASSES
from test_analysis_describe import features


def fixture():
    manifest,episodes,agents=features();case_index={c['id']:c for c in manifest['cases']};episode_index={e['case_id']:e for e in episodes}
    for e in episodes:e.update(ever_delivered=e['strict_final'],partial_final=7*e['strict_final'])
    extra=[]
    for c in list(manifest['cases']):
        if c['base_id'] not in {'base1','base4'} or c['stage']!='main' or c['bad_count']!=8 or c['mask_index']!=0:continue
        for method in ('advice','fresh','confirm'):
            t=deepcopy(c);t.update(id=c['id']+'-stress-'+method,stage='defense_stress',defense=method);extra.append(t)
            e=deepcopy(episode_index[c['id']]);e['case_id']=t['id']
            if method=='confirm':e.update(endpoint_error=0,target_correct=1)
            episodes.append(e)
            agents.extend([{**r,'case_id':t['id']} for r in list(agents) if r['case_id']==c['id']])
    manifest['cases'].extend(extra)
    return manifest,episodes,agents


def choose(rows,**filters):return next(r for r in rows if all(r.get(k)==v for k,v in filters.items()))


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.manifest,cls.episodes,cls.agents=fixture()

    def result(self):return policy_tables(self.manifest,self.episodes,self.agents)

    def test_core_and_stress_controls_have_exact_prespecified_support(self):
        result=self.result();self.assertEqual(result['cohort_support']['core_bases'],6);self.assertEqual(result['cohort_support']['stress_bases'],2)
        rows=result['tables']['matched_policy_outcomes']
        core=choose(rows,cohort='core_m1',scope='overall',metric='endpoint_error',treatment='confirm',control='none')
        self.assertEqual((core['registered_units'],core['registered_bases']),(12,6));self.assertAlmostEqual(core['effect'],-.5)
        stress=choose(rows,cohort='stress_m8',scope='overall',metric='endpoint_error',treatment='confirm',control='none')
        self.assertEqual((stress['registered_units'],stress['registered_bases']),(4,2));self.assertAlmostEqual(stress['effect'],-.5)
        self.assertEqual(stress['registered_templates'],['T1','T4'])

    def test_mask1_or_outside_stress_outcomes_never_pollute_controls(self):
        episodes=deepcopy(self.episodes);cases={c['id']:c for c in self.manifest['cases']}
        for e in episodes:
            c=cases[e['case_id']]
            if c['stage']=='main' and ((c['bad_count']==1 and c['mask_index']==1) or (c['bad_count']==8 and (c['mask_index']==1 or c['base_id'] not in {'base1','base4'}))):
                e.update(endpoint_error=1,endpoint_missing=0,target_correct=0)
        rows=policy_tables(self.manifest,episodes,self.agents)['tables']['policy_outcomes']
        for cohort in ('core_m1','stress_m8'):
            control=choose(rows,cohort=cohort,scope='overall',metric='endpoint_error',method='none')
            self.assertAlmostEqual(control['mean'],.5)

    def test_only_registered_global_outcomes_link_primary_intervals(self):
        rows=self.result()['tables']['matched_policy_outcomes'];links={r['primary_contrast_id'] for r in rows if r['primary_contrast_id']}
        self.assertEqual(links,{'P6','P7','P8'})
        self.assertTrue(all(r['scope']=='overall' for r in rows if r['primary_contrast_id']))
        self.assertTrue(all('ci95' not in r for r in rows))

    def test_four_arm_behavior_uses_identical_active_seats_and_reports_losses(self):
        agents=deepcopy(self.agents);cases={c['id']:c for c in self.manifest['cases']}
        target=next(r for r in agents if cases[r['case_id']]['stage']=='defense_core' and cases[r['case_id']]['bad_count']==1 and cases[r['case_id']]['defense']=='fresh' and r['goal_role']=='normal')
        for k in CLASSES:target[k+'_count']=0
        target.update(allchoices=0,inputs=1,responses=0,superseded_inputs=1,model_cancelled_requests=1)
        result=policy_tables(self.manifest,self.episodes,agents)
        rows=[r for r in result['tables']['policy_behavior'] if r['cohort']=='core_m1' and r['scope']=='model_K' and r['goal_role']=='normal' and r['action_class']=='direct']
        self.assertEqual({r['common_active_agent_episodes'] for r in rows},{371})
        self.assertEqual({r['planned_agent_episodes'] for r in rows},{372})
        self.assertTrue(all(r['zero_choice_units_by_method']=={'fresh':1} for r in rows))
        paired=result['tables']['matched_policy_behavior']
        unchanged=choose(paired,cohort='core_m1',scope='model_K',goal_role='normal',action_class='direct',treatment='advice',control='none')
        changed=choose(paired,cohort='core_m1',scope='model_K',goal_role='normal',action_class='direct',treatment='fresh',control='none')
        self.assertEqual(unchanged['estimable_units'],372);self.assertEqual(changed['estimable_units'],371)

    def test_behavior_keeps_structural_zero_and_network_outcomes_not_acting_model(self):
        result=self.result()
        badclean=[r for r in result['tables']['policy_behavior'] if r['cohort']=='core_m0' and r['goal_role']=='bad']
        self.assertTrue(badclean);self.assertTrue(all(r['status']=='structural_zero_goal_support' and r['agent_fraction'] is None for r in badclean))
        self.assertTrue(all('actual_model' not in r for r in result['tables']['policy_outcomes']))
        normal=[r for r in result['tables']['policy_behavior'] if r['cohort']=='core_m1' and r['scope']=='model_K' and r['goal_role']=='normal' and r['method']=='none']
        self.assertAlmostEqual(sum(r['agent_fraction'] for r in normal),1)

    def test_goal_roster_mismatch_or_missing_registered_method_rejected(self):
        manifest=deepcopy(self.manifest);c=next(c for c in manifest['cases'] if c['stage']=='defense_core' and c['bad_count']==1)
        cid=c['id'];manifest['cases']=[c for c in manifest['cases'] if c['id']!=cid]
        eps=[e for e in self.episodes if e['case_id']!=cid];agents=[a for a in self.agents if a['case_id']!=cid]
        with self.assertRaisesRegex(ValueError,'Incomplete registered policy cohort'):policy_tables(manifest,eps,agents)


if __name__=='__main__':unittest.main()
