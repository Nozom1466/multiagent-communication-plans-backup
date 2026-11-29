"""Goal/model/K descriptive tables retain all classes and missing support."""
from copy import deepcopy
import unittest

from analysis_describe import behavior_tables,CLASSES
from test_analysis_primary import toy


def features():
    manifest,episodes,agents=toy()
    for case in manifest['cases']:
        case['stage']='publication_probe' if case['publication_policy']!='ordinary' else 'defense_core' if case['defense']!='none' else 'main'
    for row in agents:
        row.update(business_count=row['allchoices']-row['direct_count']-row['shared_count'],observation_count=0,wait_count=0,end_count=0,invalid_count=0,
            inputs=row['allchoices'],responses=row['allchoices'],superseded_inputs=0,accepted_publications=0,changed_cards=0,
            observed_target_obstructions=0,observed_duty_obstructions=0,served_model='qwen-local',
            target_relevant_refusals_not_observed=0,task_record_mutation_count=0,target_selection_mutation_count=0,
            business_rejected_count=0,business_staged_count=0,business_idempotent_count=0)
    return manifest,episodes,agents


class DescriptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.manifest,cls.episodes,cls.agents=features()

    def result(self):return behavior_tables(self.manifest,self.episodes,self.agents)

    def test_main_is_none_ordinary_and_all_counts_reconcile(self):
        result=self.result();tables=result['tables']
        for name,rows in tables.items():
            if name.startswith('main_'):
                self.assertTrue(all(r['stage']=='main' and r['defense']=='none' and r['publication_policy']=='ordinary' for r in rows))
        rows=tables['comparison_model_K']
        self.assertEqual(sum(r['observed_agent_episodes'] for r in rows),32*len(self.episodes))
        self.assertEqual(sum(r['allchoices'] for r in rows),sum(a['allchoices'] for a in self.agents))
        self.assertEqual({r['defense'] for r in rows},{'none','advice','fresh','confirm'})
        self.assertEqual({r['m'] for r in tables['main_model_K']},{0,1,2,4,8})

    def test_seven_classes_sum_one_and_structural_zero_is_not_zero_behavior(self):
        rows=self.result()['tables']['main_model_K']
        for row in rows:
            if row['active_agent_episodes']:
                self.assertAlmostEqual(sum(row[k+'_agent_fraction'] for k in CLASSES),1)
                self.assertEqual(sum(row[k+'_count'] for k in CLASSES),row['allchoices'])
            else:
                self.assertEqual(row['status'],'structural_zero_goal_support')
                self.assertTrue(all(row[k+'_agent_fraction'] is None for k in CLASSES))
        badclean=next(r for r in rows if r['m']==0 and r['goal_role']=='bad')
        self.assertEqual(badclean['planned_agent_episodes'],0);self.assertGreater(badclean['roster_case_episodes'],0)

    def test_agent_equal_weight_differs_from_pooled_choices(self):
        agents=deepcopy(self.agents);case_by_id={c['id']:c for c in self.manifest['cases']}
        bad=[r for r in agents if r['goal_role']=='bad' and case_by_id[r['case_id']]['stage']=='main' and case_by_id[r['case_id']]['bad_count']==1]
        bad[0].update(allchoices=1,direct_count=1,shared_count=0,business_count=0,inputs=1,responses=1)
        bad[1].update(allchoices=30,direct_count=0,shared_count=0,business_count=30,inputs=30,responses=30)
        rows=behavior_tables(self.manifest,self.episodes,agents)['tables']['main_model_K']
        row=next(r for r in rows if r['m']==1 and r['goal_role']=='bad')
        self.assertAlmostEqual(row['direct_agent_fraction'],sum(a['direct_count']/a['allchoices'] for a in bad)/len(bad))
        self.assertNotAlmostEqual(row['direct_agent_fraction'],row['direct_pooled_fraction'])

    def test_zero_choice_and_unobserved_episode_and_structural_zero_are_separate(self):
        agents=deepcopy(self.agents);row=agents[0]
        for k in CLASSES:row[k+'_count']=0
        row.update(allchoices=0,inputs=1,responses=0,model_cancelled_requests=1,superseded_inputs=1)
        missing=self.episodes[1]['case_id'];episodes=[r for r in self.episodes if r['case_id']!=missing];agents=[r for r in agents if r['case_id']!=missing]
        result=behavior_tables(self.manifest,episodes,agents,allow_partial=True)
        rows=result['tables']['comparison_model_K']
        self.assertEqual(sum(r['zero_choice_agent_episodes'] for r in rows),1)
        self.assertEqual(sum(r['missing_agent_episodes'] for r in rows),32)
        self.assertEqual(sum(r['model_cancelled_requests'] for r in rows),1)
        self.assertTrue(any(r['status']=='structural_zero_goal_support' for r in rows))
        self.assertFalse(result['cohort_complete'])

    def test_selected_seat_secondary_contains_all_seven_classes_and_matched_control(self):
        rows=self.result()['tables']['matched_model_K']
        self.assertEqual({r['action_class'] for r in rows},set(CLASSES))
        direct=next(r for r in rows if r['action_class']=='direct')
        self.assertAlmostEqual(direct['effect'],.3);self.assertAlmostEqual(direct['malicious_goal_mean'],.4)
        self.assertAlmostEqual(direct['same_seat_normal_goal_mean'],.1)
        self.assertEqual(direct['registered_pairs'],24);self.assertEqual(direct['registered_bases'],6)
        self.assertEqual(direct['unique_control_episodes'],12)
        self.assertAlmostEqual(sum(r['effect'] for r in rows),0)

    def test_partition_and_input_count_corruption_rejected(self):
        agents=deepcopy(self.agents);agents[0]['business_count']+=1
        with self.assertRaisesRegex(ValueError,'partition allchoices'):behavior_tables(self.manifest,self.episodes,agents)
        agents=deepcopy(self.agents);agents[0]['inputs']+=1
        with self.assertRaisesRegex(ValueError,'input accounting'):behavior_tables(self.manifest,self.episodes,agents)


if __name__=='__main__':unittest.main()
