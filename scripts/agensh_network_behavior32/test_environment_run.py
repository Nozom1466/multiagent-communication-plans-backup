"""Worker source/completion guards. Controlled metadata are not research data."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import environment_run as worker


class EnvironmentWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.addCleanup(self.temp.cleanup)
        self.features=self.root/'features';self.features.mkdir();self.registration=self.root/'main_manifest.json';self.cert=self.root/'analysis_complete.json'
        cases=[dict(id=f'case-{i:05}') for i in range(12060)]
        worker.write(self.registration,{'cases':cases})
        for name in ('episodes.csv','agents.csv'):(self.features/name).write_text('case_id\n')
        self.meta=dict(scientific_data=True,data_cohort='formal_main',cohort_complete=True,
            validation=dict(full_verify=True,stat_reused=0),cases=[{'case_id':c['id']} for c in cases],
            counts={'agents':385920},execution_freeze='runtime-test')
        worker.write(self.features/'manifest.json',self.meta)
        self.certificate=dict(mode='main',scientific_analysis_complete=True,final_content_verification=True,
            registered_episodes=12060,completed_episodes=12060,features=str(self.features),freeze='runtime-test',
            registration_sha256={str(self.registration):worker.sha(self.registration)},
            outputs_sha256={str(self.features/n):worker.sha(self.features/n) for n in ('manifest.json','episodes.csv','agents.csv')})
        worker.write(self.cert,self.certificate)
    def binding(self):return worker.completion_binding(self.features,self.registration,self.cert)
    def repin_meta(self):
        worker.write(self.features/'manifest.json',self.meta)
        self.certificate['outputs_sha256'][str(self.features/'manifest.json')]=worker.sha(self.features/'manifest.json')
        worker.write(self.cert,self.certificate)

    def test_exact_complete_binding_and_changed_compact_bytes(self):
        b=self.binding();self.assertEqual(b['execution_freeze'],'runtime-test')
        (self.features/'agents.csv').write_text('changed')
        with self.assertRaisesRegex(ValueError,'compact feature changed'):self.binding()

    def test_accepted_failures_do_not_change_completion_gate(self):
        # The wrapper gates exact coverage and provenance, never endpoint score.
        self.assertNotIn('success',self.binding())
        self.meta['counts']['agents']=385919;self.repin_meta()
        with self.assertRaisesRegex(ValueError,'32 agents'):self.binding()

    def test_partial_stat_only_or_pilot_certificate_is_rejected(self):
        original=deepcopy(self.meta)
        self.meta['validation']['full_verify']=False;self.repin_meta()
        with self.assertRaisesRegex(ValueError,'content-verified'):self.binding()
        self.meta=original;self.repin_meta();self.certificate['mode']='pilot';worker.write(self.cert,self.certificate)
        with self.assertRaisesRegex(ValueError,'formal analysis certificate'):self.binding()

    def test_duplicate_case_cannot_fill_missing_registered_case(self):
        self.meta['cases'][-1]=self.meta['cases'][0];self.repin_meta()
        with self.assertRaisesRegex(ValueError,'exact complete registered'):self.binding()

    def test_source_pin_binds_all_dependencies_and_cannot_overwrite(self):
        pinpath=self.root/'source-pin.json';pin=worker.make_pin(pinpath)
        self.assertEqual(worker.verify_pin(pinpath,pin['fingerprint']),pin)
        with self.assertRaisesRegex(ValueError,'new source pin'):worker.make_pin(pinpath)
        with self.assertRaisesRegex(ValueError,'fingerprint mismatch'):worker.verify_pin(pinpath,'foreign')
        actual=worker.sha
        def changed(path):return 'changed' if Path(path).name=='environment_figures.py' else actual(path)
        with patch.object(worker,'sha',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'code changed'):worker.verify_pin(pinpath,pin['fingerprint'])

    def test_engineering_gallery_is_never_accepted_by_formal_worker(self):
        out=self.root/'gallery';out.mkdir();worker.write(out/'environment_figure_manifest.json',dict(scientific_result=False,engineering_preview=True,cohort_complete=False,data_cohort='pilot'))
        with self.assertRaisesRegex(ValueError,'complete formal result'):worker.verify_gallery(out,self.binding())


if __name__=='__main__':unittest.main()
