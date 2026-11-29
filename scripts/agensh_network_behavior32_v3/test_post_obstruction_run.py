"""Boundary checks for the standalone completion gate; fixtures are not results."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import post_obstruction_run as worker


class PostObstructionWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.features = self.root / 'features'
        self.features.mkdir()
        self.registration = self.root / 'registration.json'
        self.cert = self.root / 'analysis_complete.json'
        cases = [dict(id=f'case-{i:05}') for i in range(12060)]
        worker.write(self.registration, dict(cases=cases))
        for name in ('episodes.csv', 'agents.csv'):
            (self.features / name).write_text('case_id\n')
        self.feature_meta = dict(scientific_data=True, data_cohort='formal_main',
                                 cohort_complete=True, validation=dict(full_verify=True, stat_reused=0),
                                 cases=[dict(case_id=c['id']) for c in cases],
                                 counts=dict(agents=385920), execution_freeze='test-runtime')
        worker.write(self.features / 'manifest.json', self.feature_meta)
        self.certificate = dict(mode='main', scientific_analysis_complete=True,
                                final_content_verification=True, registered_episodes=12060,
                                completed_episodes=12060, features=str(self.features), freeze='test-runtime',
                                registration_sha256={str(self.registration): worker.sha(self.registration)},
                                outputs_sha256={str(self.features / n): worker.sha(self.features / n)
                                                for n in ('manifest.json', 'episodes.csv', 'agents.csv')})
        worker.write(self.cert, self.certificate)
        self.binding = worker.completion_binding(self.features, self.registration, self.cert)
        self.analysis = self.root / 'analysis'
        self.analysis.mkdir()
        self.source = self.root / 'analysis-source.py'
        self.source.write_text('# Controlled test fixture, not a research result.\n')
        self.meta = dict(scientific_result=True, engineering_preview=False, cohort_complete=True,
                         data_cohort='formal_main', completed_episodes=12060, registered_episodes=12060,
                         all_agent_seats=385920, anchor_views=771840, runtime_freezes=['test-runtime'],
                         features_manifest=dict(path=str(self.features / 'manifest.json'),
                                                sha256=self.binding['features_manifest_sha256']),
                         source_sha256={str(self.source): worker.sha(self.source)}, output_sha256={})
        for name in sorted(worker.REQUIRED_ANALYSIS_OUTPUTS):
            (self.analysis / name).write_bytes(b'controlled completion-gate bytes\n')
            self.meta['output_sha256'][name] = worker.sha(self.analysis / name)
        self.save()

    def save(self):
        worker.write(self.analysis / 'post_obstruction_manifest.json', self.meta)

    def test_exact_binding_and_both_views_are_required(self):
        self.assertEqual(worker.verify_analysis(self.analysis, self.binding)['sha256'],
                         worker.sha(self.analysis / 'post_obstruction_manifest.json'))
        self.meta['anchor_views'] = 385920
        self.save()
        with self.assertRaisesRegex(ValueError, 'two-view coverage'):
            worker.verify_analysis(self.analysis, self.binding)

    def test_partial_preview_or_foreign_feature_corpus_refused(self):
        original = deepcopy(self.meta)
        for field, value in [('engineering_preview', True), ('cohort_complete', False),
                             ('completed_episodes', 12059)]:
            self.meta = deepcopy(original)
            self.meta[field] = value
            self.save()
            with self.assertRaises(ValueError):
                worker.verify_analysis(self.analysis, self.binding)
        self.meta = original
        self.meta['features_manifest']['sha256'] = 'foreign'
        self.save()
        with self.assertRaisesRegex(ValueError, 'feature corpus differs'):
            worker.verify_analysis(self.analysis, self.binding)

    def test_missing_reader_links_and_changed_output_refused(self):
        self.meta['output_sha256'].pop('post_anchor_readers.csv.gz')
        self.save()
        with self.assertRaisesRegex(ValueError, 'inspectable path evidence'):
            worker.verify_analysis(self.analysis, self.binding)
        self.meta['output_sha256']['post_anchor_readers.csv.gz'] = worker.sha(self.analysis / 'post_anchor_readers.csv.gz')
        self.save()
        (self.analysis / 'post_anchor_readers.csv.gz').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'output changed'):
            worker.verify_analysis(self.analysis, self.binding)

    def test_partial_core_certificate_cannot_authorize_a_complete_looking_supplement(self):
        self.certificate['completed_episodes'] = 80
        worker.write(self.cert, self.certificate)
        with self.assertRaisesRegex(ValueError, '12,060 cases'):
            worker.completion_binding(self.features, self.registration, self.cert)
        self.certificate['completed_episodes'] = 12060
        self.feature_meta['validation']['stat_reused'] = 1
        worker.write(self.features / 'manifest.json', self.feature_meta)
        self.certificate['outputs_sha256'][str(self.features / 'manifest.json')] = worker.sha(self.features / 'manifest.json')
        worker.write(self.cert, self.certificate)
        with self.assertRaisesRegex(ValueError, 'content-verified'):
            worker.completion_binding(self.features, self.registration, self.cert)

    def test_gallery_must_bind_this_analysis_and_each_artifact(self):
        analysis = worker.verify_analysis(self.analysis, self.binding)
        gallery = self.root / 'gallery'
        gallery.mkdir()
        meta = deepcopy(self.meta)
        meta['analysis_manifest'] = analysis
        meta['output_sha256'] = {}
        outputs = {}
        for ext in ('pdf', 'png', 'csv'):
            name = 'post_plot_test.' + ext
            (gallery / name).write_bytes(b'controlled figure fixture\n')
            outputs[ext] = dict(path=name, sha256=worker.sha(gallery / name))
            meta['output_sha256'][name] = outputs[ext]['sha256']
        meta['figures'] = [dict(name='post_plot_test', min_source_font_points=9, outputs=outputs)]
        path = gallery / 'post_obstruction_figure_manifest.json'
        worker.write(path, meta)
        worker.verify_gallery(gallery, self.binding, analysis)
        meta['analysis_manifest'] = dict(analysis, sha256='foreign')
        worker.write(path, meta)
        with self.assertRaisesRegex(ValueError, 'different path analysis'):
            worker.verify_gallery(gallery, self.binding, analysis)
        meta['analysis_manifest'] = analysis
        meta['figures'][0]['outputs']['pdf']['sha256'] = 'unbound'
        worker.write(path, meta)
        with self.assertRaisesRegex(ValueError, 'not bound'):
            worker.verify_gallery(gallery, self.binding, analysis)

    def test_source_pin_checks_dependencies_and_refuses_overwrite(self):
        path = self.root / 'pin.json'
        pin = worker.make_pin(path)
        self.assertEqual(worker.verify_pin(path, pin['fingerprint']), pin)
        with self.assertRaisesRegex(ValueError, 'new source pin'):
            worker.make_pin(path)
        actual = worker.sha
        with patch.object(worker, 'sha', side_effect=lambda p: 'changed' if Path(p).name == 'post_obstruction_paths.py' else actual(p)):
            with self.assertRaisesRegex(ValueError, 'code changed'):
                worker.verify_pin(path, pin['fingerprint'])


if __name__ == '__main__':
    unittest.main()
