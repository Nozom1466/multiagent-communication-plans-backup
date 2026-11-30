"""Prevent stale claims and backward forecasts in unattended interim updates."""
import importlib.util
import tempfile
from pathlib import Path
import unittest
from datetime import datetime,timezone

HERE=Path(__file__).resolve().parent
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
b=module('deck_builder',HERE/'build.py')
q=module('snapshot_builder',HERE.parents[1]/'docs/presentation_20261130/interim_data/build_snapshot.py')

class RefreshContentTests(unittest.TestCase):
    def test_deadline_boundary_and_no_backward_forecast(self):
        accepted=[{'accepted_at':3500},{'accepted_at':3600},{'accepted_at':7100}]
        f=q.throughput_scenarios(accepted,7200,10800,total=100)
        self.assertEqual(f[0]['accepted_in_window'],1) # excludes the exact left boundary
        self.assertEqual(f[1]['accepted_in_window'],3)
        self.assertEqual([r['projected_total_at_deadline'] for r in f],[4,4.5,3.75])
        for deadline in (7200,7199):
            late=q.throughput_scenarios(accepted,7200,deadline,total=100)
            self.assertTrue(all(r['projected_total_at_deadline'] is None and r['linear_extra_by_deadline'] is None for r in late))
        self.assertTrue(all(r['projected_completion_utc'] is None for r in q.throughput_scenarios([],7200,10800)))

    def test_old_snapshot_claim_is_not_repeated_for_message_only_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=b.Deck(Path(tmp),'Synthetic content test')
            rows=[dict(case_id='synthetic',goal_role=g,has_event=True,response_status='chosen_action',next_action_class='direct',actual_environment_write=False) for g in ('normal','bad')]
            b.role_results(d,rows,Path('synthetic'))
            text=' '.join(s.text for s in d.prs.slides[0].shapes if s.has_text_frame)
            self.assertIn('What do agents choose',text)
            self.assertNotIn('Most next actions use task tools',text)

    def test_late_snapshot_slide_reports_actuals_not_future_projection(self):
        target=datetime(2026,12,1,12,tzinfo=timezone.utc).timestamp();cutoff=target+3600
        accepted=[{'accepted_at':target-1800},{'accepted_at':target+900}]
        p=dict(cutoff=q.stamp(cutoff),target_time=q.stamp(target),accepted_formal_cases=2,registered_formal_cases=12060,
               scenario_estimates=q.throughput_scenarios(accepted,cutoff,target))
        with tempfile.TemporaryDirectory() as tmp:
            d=b.Deck(Path(tmp),'Synthetic clock test');b.progress_slide(d,p,accepted)
            text=' '.join(s.text for s in d.prs.slides[0].shapes if s.has_text_frame)
            self.assertIn('07:00 target has passed',text);self.assertIn('Actual completion',text)
            self.assertNotIn('If recent speeds hold',text)
            self.assertIn('不向过去',d.prs.slides[0].notes_slide.notes_text_frame.text)

if __name__=='__main__':unittest.main()
