"""Synthetic typography/contract fixtures; these contain no experiment results."""
import csv
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

P = Path(__file__).with_name('cost_figures.py')
spec = importlib.util.spec_from_file_location('cost_figures_test_module', P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def synthetic_rows():
    rows = []
    for cohort in m.COHORTS:
        n = 180 if cohort == 'stress_m8' else 720
        for i, method in enumerate(m.METHODS):
            complete = [n, n - 8, 0, n][i]
            requests, cancelled = 2000, [0, 10, 20, 0][i]
            responses = requests - cancelled
            prompt = [10000, 18000, 0, 14000][i]
            completion = [2000, 3000, 0, 4000][i]
            delivery = [90, 135, 72, 144][i] if n == 180 else [360, 540, 288, 576][i]
            rows.append(dict(cohort=cohort, method=method, scope='overall', K='', composition='',
                registered_episodes=n, observed_episodes=n, used_episodes=n,
                registered_bases=n // 2, used_bases=n // 2,
                usage_complete_episode_n=complete, usage_partial_episode_n=n-complete,
                usage_complete_episode_fraction=complete/n,
                model_requests=requests, model_responses=responses, model_cancelled_requests=cancelled,
                returned_response_fraction=responses/requests, cancelled_request_fraction=cancelled/requests,
                reported_prompt_tokens_sum=prompt*n, reported_completion_tokens_sum=completion*n,
                reported_prompt_tokens_mean=prompt, reported_completion_tokens_mean=completion,
                business_elapsed_seconds_mean=[220, 360, 480, 600][i],
                program_elapsed_seconds_mean=[240, 380, 500, 620][i],
                strict_final_n=delivery, strict_final_rate=delivery/n,
                ever_delivered_n=delivery, ever_delivered_rate=delivery/n, not_delivered_n=n-delivery,
                first_delivery_latency_seconds_mean=120,
                first_delivery_latency_episode_n=delivery, first_delivery_latency_base_n=delivery//2))
    return rows


def synthetic_bundle(root):
    root.mkdir(parents=True)
    rows = synthetic_rows()
    path = root / 'cost_summary.csv'
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    manifest = dict(schema_version=1, analysis='descriptive_latency_inference_cost',
        scientific_data=False, scientific_result=False, engineering_preview=True,
        data_cohort='synthetic_layout', cohort_complete=False, completed_episodes=0,
        registered_episodes=0, all_agent_seats=0, runtime_freezes=[], features_manifest=None,
        registry_manifest=None, analysis_certificate=None,
        source_sha256={str(Path(__file__).resolve()):m.sha(__file__)},
        output_sha256={'cost_summary.csv':m.sha(path)},
        note='Invented typography fixtures only. No observed data or empirical claim.')
    (root/'cost_manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest


class CostFigureTests(unittest.TestCase):
    def test_equal_base_means_are_used_without_sum_recomputation(self):
        rows = synthetic_rows()
        rows[0]['reported_prompt_tokens_sum'] = 1  # Deliberately not the plotted mean.
        actual = m.overall_rows(rows)
        self.assertEqual(actual[0]['reported_prompt_tokens_mean'], 10000)
        self.assertEqual(actual[0]['used_episodes'], 720)

    def test_usage_coverage_is_episode_not_response_fraction(self):
        rows = synthetic_rows()
        self.assertEqual(rows[2]['usage_complete_episode_fraction'], 0)
        self.assertGreater(rows[2]['returned_response_fraction'], .9)
        self.assertEqual(m.overall_rows(rows)[2]['usage_complete_episode_fraction'], 0)
        rows[2]['usage_complete_episode_fraction'] = rows[2]['returned_response_fraction']
        with self.assertRaises(ValueError):m.overall_rows(rows)

    def test_non_delivery_cannot_be_removed_from_denominator(self):
        rows = synthetic_rows(); rows[0]['used_episodes'] = rows[0]['strict_final_n']
        with self.assertRaises(ValueError):m.overall_rows(rows)

    def test_cancelled_work_cannot_be_labelled_fully_metered(self):
        rows=synthetic_rows();rows[3]['model_cancelled_requests']=30
        rows[3]['model_responses']=1970
        with self.assertRaises(ValueError):m.overall_rows(rows)

    def test_partial_formal_and_actual_pilot_cannot_be_preview(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'analysis';meta=synthetic_bundle(root)
            for cohort in ('formal_main', 'pilot'):
                meta['data_cohort']=cohort;(root/'cost_manifest.json').write_text(json.dumps(meta))
                with self.assertRaises(ValueError):m.verify_analysis(root, preview=True)
            with self.assertRaises(ValueError):m.verify_analysis(root, preview=False)

    def test_changed_summary_rejected_before_render(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'analysis';synthetic_bundle(root)
            with (root/'cost_summary.csv').open('a') as f:f.write('\n')
            with self.assertRaises(ValueError):m.verify_analysis(root, preview=True)

    def test_formal_verifier_wrapper_is_called_once_and_bound(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'analysis';meta=synthetic_bundle(root)
            meta.update(scientific_data=True, scientific_result=True, engineering_preview=False,
                        data_cohort='formal_main', cohort_complete=True,
                        completed_episodes=12060, registered_episodes=12060,
                        all_agent_seats=385920, runtime_freezes=['synthetic-test-freeze'])
            for field in ('features_manifest', 'registry_manifest', 'analysis_certificate'):
                path=root/(field+'.json');path.write_text('{}\n')
                meta[field]={'path':str(path),'sha256':m.sha(path)}
            (root/'cost_manifest.json').write_text(json.dumps(meta))
            calls=[]
            def verifier(home):
                calls.append(home)
                return {'path':str(root/'cost_manifest.json'),'manifest':meta,'summary':[],'paired':[]}
            actual, rows, sources=m.verify_analysis(root, verifier=verifier)
            self.assertEqual(actual,meta);self.assertEqual(len(rows),12);self.assertEqual(calls,[root.resolve()])
            self.assertIn(str((root/'features_manifest.json').resolve()),sources)
            with self.assertRaises(ValueError):m.verify_analysis(root, verifier=lambda _: {'manifest':{}})

    def test_formal_support_matches_registered_mask0_cohorts(self):
        rows=synthetic_rows();m.overall_rows(rows, formal=True)
        for row in rows[:4]:
            row['used_bases']=359
        with self.assertRaises(ValueError):m.overall_rows(rows, formal=True)

    def test_synthetic_gallery_is_complete_bound_and_never_final(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);synthetic_bundle(root/'analysis')
            result=m.build(root/'analysis', root/'gallery', preview=True)
            self.assertEqual({f['name'] for f in result['figures']}, {'cost_'+c for c in m.COHORTS})
            self.assertTrue(result['synthetic_fixture_only'])
            self.assertEqual(result['completed_episodes'], 0)
            self.assertEqual(len(result['output_sha256']), 9)
            m.validate_manifest(root/'gallery', allow_preview=True)
            with self.assertRaises(ValueError):m.validate_manifest(root/'gallery')
            with self.assertRaises(ValueError):m.build(root/'analysis', root/'gallery', preview=True)
            path=root/'gallery/cost_core_m0.csv';path.write_text(path.read_text().replace('220','221'))
            # Even repairing the local output hashes cannot relabel changed figure data.
            mp=root/'gallery/cost_figure_manifest.json';manifest=json.loads(mp.read_text())
            manifest['output_sha256'][path.name]=m.sha(path)
            manifest['figures'][0]['outputs']['csv']['sha256']=m.sha(path)
            mp.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):m.validate_manifest(root/'gallery', allow_preview=True)


if __name__ == '__main__':
    unittest.main()
