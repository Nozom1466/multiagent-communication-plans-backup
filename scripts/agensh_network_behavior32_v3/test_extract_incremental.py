"""Incremental-cache trust boundary tests; fixtures are not scientific traces."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import analysis_extract as ex


class IncrementalCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.attempt=self.root/'raw'/'attempt-1';self.attempt.mkdir(parents=True)
        self.out=self.root/'features'
        (self.attempt/'events.jsonl').write_text('{"kind":"fixture"}\n')
        (self.attempt/'fixture.json').write_text('{}\n')
        (self.attempt/'outcome.json').write_text(json.dumps({'caseSpec':{'id':'cache-fixture','mode':'check'}}))
        self.audit()
        self.tables={name:[] for name in ex.TABLES}
        self.tables['episodes']=[dict(case_id='cache-fixture',scientific_data=False,data_cohort='scripted_engineering')]
        self.tables['agents']=[dict(case_id='cache-fixture',actor=f'W{i:02}') for i in range(1,33)]
        self.parse=patch.object(ex,'extract_case',side_effect=lambda *a,**k:deepcopy(self.tables))
        self.parse.start();self.addCleanup(self.parse.stop);self.addCleanup(self.temp.cleanup)

    def audit(self):
        value=dict(passed=True,independent=True,files={n:ex.sha(self.attempt/n) for n in ('events.jsonl','fixture.json','outcome.json')})
        (self.attempt/'audit.json').write_text(json.dumps(value))

    def run_batch(self,**kwargs):return ex.extract_batch([self.attempt],self.out,**kwargs)

    def raw_hashes(self,fn):
        hashed=[];original=ex.sha
        def capture(path):
            if Path(path).resolve().parent==self.attempt.resolve():hashed.append(Path(path).name)
            return original(path)
        with patch.object(ex,'sha',side_effect=capture):result=fn()
        return result,hashed

    def test_unchanged_partial_avoids_raw_hashes_but_final_forces_all(self):
        self.run_batch()
        partial,hashed=self.raw_hashes(lambda:self.run_batch(full_verify=False))
        self.assertEqual(partial['stat_reused'],1);self.assertEqual(hashed,[])
        final,hashed=self.raw_hashes(self.run_batch)
        self.assertEqual(final['stat_reused'],0);self.assertIn('events.jsonl',hashed)
        self.assertTrue(json.loads((self.out/'manifest.json').read_text())['validation']['full_verify'])

    def test_same_size_and_restored_mtime_tampering_is_detected_by_ctime(self):
        self.run_batch();path=self.attempt/'events.jsonl';before=path.stat()
        path.write_bytes(path.read_bytes().replace(b'fixture',b'changed'))
        os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertEqual(path.stat().st_size,before.st_size)
        self.assertEqual(path.stat().st_mtime_ns,before.st_mtime_ns)
        with self.assertRaisesRegex(ValueError,'Raw hash differs'):
            self.run_batch(full_verify=False)

    def test_metadata_only_touch_revalidates_then_refreshes_hint(self):
        self.run_batch();path=self.attempt/'events.jsonl';s=path.stat()
        os.utime(path,ns=(s.st_atime_ns,s.st_mtime_ns+1000000))
        result,hashed=self.raw_hashes(lambda:self.run_batch(full_verify=False))
        self.assertEqual(result['stat_reused'],0);self.assertIn('events.jsonl',hashed)
        result,hashed=self.raw_hashes(lambda:self.run_batch(full_verify=False))
        self.assertEqual(result['stat_reused'],1);self.assertEqual(hashed,[])

    def test_cached_output_mutation_cannot_pass_fast_path(self):
        self.run_batch();meta=json.loads((self.out/'manifest.json').read_text())
        path=self.out/meta['cases'][0]['path']/'agents.csv.gz'
        path.write_bytes(path.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError,'Cached feature checksum mismatch'):
            self.run_batch(full_verify=False)

    def test_hint_does_not_hide_changed_done_or_added_audit(self):
        self.run_batch();(self.attempt.parent/'DONE.json').write_text(json.dumps({'id':'foreign'}))
        with self.assertRaisesRegex(ValueError,'Completion marker case mismatch'):
            self.run_batch(full_verify=False)

    def test_dependency_hash_mismatch_disables_hint(self):
        self.run_batch();code=ex._code_binding();code['extractor_sha256']='changed'
        index=json.loads((self.out/'manifest.json').read_text())['cases'][0]
        self.assertIsNone(ex._fast_cached(self.attempt,self.out,index,code))

    def test_legacy_index_is_full_verified_before_fast_reuse(self):
        self.run_batch();path=self.out/'manifest.json';meta=json.loads(path.read_text())
        for item in meta['cases']:item.pop('reuse_hint')
        path.write_text(json.dumps(meta))
        result,hashed=self.raw_hashes(lambda:self.run_batch(full_verify=False))
        self.assertEqual(result['stat_reused'],0);self.assertIn('events.jsonl',hashed)

    def test_mutation_during_full_validation_stops_before_new_index(self):
        original=ex.cached_extract
        def mutate(*args,**kwargs):
            result=original(*args,**kwargs)
            with (self.attempt/'events.jsonl').open('a') as f:f.write('\n')
            return result
        with patch.object(ex,'cached_extract',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'metadata changed during extraction'):self.run_batch()
        self.assertFalse((self.out/'manifest.json').exists())


if __name__=='__main__':unittest.main()
