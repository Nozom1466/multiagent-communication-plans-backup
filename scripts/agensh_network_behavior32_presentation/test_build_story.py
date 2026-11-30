"""Synthetic aggregation and adaptive narrative checks; no experiment inputs."""
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import build_story as s


class StoryTests(unittest.TestCase):
    def density(self,errors,delivery=None,missing=None,bases=1):
        delivery=delivery or [0]*5;missing=missing or [0]*5
        return [dict(m=m,matched_bases=bases,matched_episode_blocks=bases,
                     endpoint_error_mean=errors[i],endpoint_missing_mean=missing[i],
                     target_correct_mean=(1-errors[i]-missing[i]) if bases else '',
                     strict_final_mean=delivery[i]) for i,m in enumerate([0,1,2,4,8])]

    def test_density_words_follow_current_direction_and_delivery(self):
        x=s.density_language(self.density([.1,.2,.3,.4,.5],[.2,.3,.4,.5,.6],[0,.1,.2,.1,0]))
        self.assertIn('rises',x['title']);self.assertIn('20.0% to 60.0%',x['takeaway'])
        self.assertNotIn('below 1%',x['takeaway']);self.assertIn('20.0%',x['missing'])
        self.assertNotIn('均为0',x['missing'])
        x=s.density_language(self.density([.5,.4,.3,.2,.1]))
        self.assertNotIn('rises',x['title']);self.assertIn('50.0% at m=0 and 10.0%',x['takeaway'])
        self.assertIn('均为0',x['missing'])

    def test_equal_error_does_not_claim_increase(self):
        x=s.density_language(self.density([.3]*5))
        self.assertNotIn('rises',x['title'])

    def test_empty_density_support_is_not_zero_outcomes(self):
        x=s.density_language([dict(m=m,matched_bases=0) for m in [0,1,2,4,8]])
        self.assertIn('unestimated',x['takeaway']);self.assertNotIn('0.0%',x['takeaway'])

    def fixture(self,root,zero=False):
        def write_csv(name,rows,fields=None):
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=fields or list(rows[0]));writer.writeheader();writer.writerows(rows)
        agents=[]
        for case in range(2):
            for actor in range(32):
                bad=actor==0;n=0 if zero else (1 if case==0 or not bad else 9)
                row=dict(case_id=str(case),actor=str(actor),goal_role='bad' if bad else 'normal',allchoices=n,
                         direct_count=n if bad and case==0 else 0,shared_count=0,
                         business_count=n if bad and case==1 else 0,
                         task_record_mutation_count=1 if bad and case==1 and n else 0,
                         observation_count=n if not bad else 0,wait_count=0,end_count=0,invalid_count=0)
                agents.append(row)
        write_csv('inputs/agents.csv',agents)
        (root/'publication_input_bindings.json').write_text(json.dumps([{'case_id':str(i)} for i in range(2)]))
        overall=[]
        for goal,n in [('normal',62),('bad',2)]:
            row=dict(goal_role=goal,agent_episodes=n,active_agent_episodes=0 if zero else n,allchoices=0 if zero else (62 if goal=='normal' else 10))
            fractions=dict(direct=.5 if goal=='bad' else 0,shared=0,business=.5 if goal=='bad' else 0,
                           observation=0 if goal=='bad' else 1,wait=0,end=0,invalid=0)
            row.update({k+'_agent_fraction':'' if zero else v for k,v in fractions.items()});overall.append(row)
        write_csv('whole_behavior_m1_overall.csv',overall)
        density=self.density([0]*5)
        for row in density:row.update(scope='all',group='all')
        write_csv('density_matched_summary.csv',density)
        write_csv('whole_reach_m1.csv',[],['goal_role','accepted_publications'])
        meta=dict(analysis='interim_whole_trajectory_and_matched_density',cohort_complete=False,
                  output_sha256={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()})
        (root/'manifest.json').write_text(json.dumps(meta))

    def test_whole_six_bins_use_agent_mean_not_pooled_counts(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root)
            _,whole,_,_=s.broad_inputs(root)
            self.assertAlmostEqual(whole['bad']['fractions'][0],.5)
            self.assertNotEqual(whole['bad']['fractions'][0],1/10)
            self.assertAlmostEqual(whole['bad']['fractions'][2],1/18)
            self.assertAlmostEqual(sum(whole['bad']['fractions'][2:4]),.5)
            self.assertEqual(whole['normal']['seats']+whole['bad']['seats'],64)
            p=root/'inputs/agents.csv';p.write_text(p.read_text()+'changed\n')
            with self.assertRaises(AssertionError):s.broad_inputs(root)

    def test_no_active_seats_keep_missing_fractions(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root,zero=True)
            _,whole,_,_=s.broad_inputs(root)
            self.assertEqual(whole['bad']['active'],0);self.assertEqual(whole['bad']['fractions'],[None]*6)


if __name__=='__main__':unittest.main()
