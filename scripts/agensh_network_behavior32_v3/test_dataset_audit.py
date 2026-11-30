"""Synthetic metadata only; never inspect formal outcomes or overwrite datasets."""
import copy
import errno
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dataset_audit as d


class DatasetAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(self.temp.name)
        self.root = self.top/'repo'; self.up = self.top/'upstream'; self.ag = self.top/'agensh'
        self.root.mkdir(); self.up.mkdir(); self.ag.mkdir()
        self.manifest = self.root/'registered/main_manifest.json'
        self.manifest.parent.mkdir()
        self.freeze = self.manifest.parent/'freeze.json'
        self.fixture = self.root/'configs/shared_workspace/worlds/TR1-w00.json'
        self.fixture.parent.mkdir(parents=True)
        sources = []
        for i in range(10):
            p = self.up/f'source-{i}.txt';p.write_text(f'original {i}\n')
            sources.append(dict(path=p.name, sha256=d.sha(p)))
        self.world = dict(world='TR1-w00', template='TR1', domain='travel', title='Synthetic fixture',
                          benchmark_version='v1.2.2', split='development', source_commit=d.DATA_COMMIT,
                          source_data=sources[:9], resolved_task_sources={'17':sources[9]},
                          options={field:[{'name':'correct'},{'name':'wrong'}] for field in 'ACE'})
        self.write(self.fixture, self.world)
        seats = sorted(d.SEATS)
        jobs = ['B','R','R'] + ['A']*5 + ['C']*6 + ['E']*6 + ['Q']*6 + ['H']*6
        cases = [dict(id=f'synthetic-{seed}', base_id=f'base-{seed}', stage='main', world='TR1-w00',
                      seed=seed, target_field='A', fixture_sha256=d.sha(self.fixture), size=32,
                      model_by_role=dict.fromkeys(seats,'qwen'), job_by_role=dict(zip(seats,jobs)),
                      models=['qwen'], K=1, composition='qwen', runtime=copy.deepcopy(d.RUNTIME))
                 for seed in (617,1223)]
        self.m = dict(cases=cases, runtime=copy.deepcopy(d.RUNTIME), validation={'formal_cases':2})
        self.f = dict(main_cases=2, runtime=copy.deepcopy(d.RUNTIME), files={})
        self.bind()
        spec = dict(episodes=2, bases=2, worlds=1, templates=1, compositions=1,
                    upstream_files=10, stages={'main':2})
        self.patches = [patch.object(d,'REGISTRATION',spec), patch.object(d,'git_head',self.head)]
        for p in self.patches:p.start();self.addCleanup(p.stop)

    def head(self, path):
        return d.DATA_COMMIT if Path(path)==self.up else d.AGENSH_COMMIT

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value,sort_keys=True))

    def bind(self):
        self.write(self.manifest,self.m)
        self.f['files'][str(self.manifest.relative_to(self.root))]=d.sha(self.manifest)
        self.f['files'][str(self.fixture.relative_to(self.root))]=d.sha(self.fixture)
        self.write(self.freeze,self.f)

    def audit(self):
        return d.audit(self.manifest, root=self.root, upstream=self.up, agensh=self.ag)

    def test_valid_binding_and_exclusive_publication(self):
        report,rows=self.audit();out=self.top/'published'
        result=d.publish(report,rows,out)
        self.assertEqual(set(p.name for p in out.iterdir()),{'worlds.csv','provenance.json'})
        self.assertEqual(result['manifest_sha256'],d.sha(self.manifest))
        self.assertEqual(result['freeze_sha256'],d.sha(self.freeze))
        self.assertEqual(result['world_table_sha256'],d.sha(out/'worlds.csv'))
        self.assertEqual(len(result['verified_upstream_files']),10)
        self.assertEqual(json.loads((out/'provenance.json').read_text()),result)
        self.assertEqual(list(self.top.glob('.published.staging-*')),[])

    def test_old_outputs_preserved(self):
        report,rows=self.audit();out=self.top/'old-v2';out.mkdir()
        p=out/'provenance.json';p.write_bytes(b'old immutable provenance')
        before=p.read_bytes()
        with self.assertRaisesRegex(ValueError,'NEW'):d.publish(report,rows,out)
        self.assertEqual(p.read_bytes(),before)
        self.assertEqual(list(out.iterdir()),[p])

    def test_atomic_destination_race_preserves_competing_directory(self):
        report,rows=self.audit();out=self.top/'race';original=d._rename_exclusive
        def race(stage,destination):
            destination.mkdir();(destination/'owner.txt').write_text('other writer')
            return original(stage,destination)
        with patch.object(d,'_rename_exclusive',race),self.assertRaises(FileExistsError):
            d.publish(report,rows,out)
        self.assertEqual((out/'owner.txt').read_text(),'other writer')
        self.assertFalse((out/'provenance.json').exists())

    def test_unsupported_rename_falls_back_to_exclusive_links(self):
        report,rows=self.audit()
        for number in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP):
            with self.subTest(errno=number):
                out=self.top/f'fallback-{number}'
                with patch.object(d,'_rename_exclusive',side_effect=OSError(number,'unsupported')):
                    result=d.publish(report,rows,out)
                self.assertEqual(json.loads((out/'provenance.json').read_text()),result)
                self.assertEqual(result['world_table_sha256'],d.sha(out/'worlds.csv'))
                self.assertEqual(result['publication_completion_record'],'provenance.json')

    def test_fallback_destination_race_cannot_replace_empty_directory(self):
        report,rows=self.audit();out=self.top/'fallback-race'
        def race(stage,destination):
            destination.mkdir()
            raise OSError(errno.EINVAL,'unsupported')
        with patch.object(d,'_rename_exclusive',race),self.assertRaises(FileExistsError):
            d.publish(report,rows,out)
        self.assertTrue(out.is_dir())
        self.assertEqual(list(out.iterdir()),[])

    def test_fallback_failure_preserves_partial_without_completion_record(self):
        report,rows=self.audit();out=self.top/'partial';original=d.os.link
        def fail_proof(source,destination):
            if source.name=='provenance.json':
                raise OSError(errno.ENOSPC,'controlled failure before proof')
            return original(source,destination)
        with patch.object(d,'_rename_exclusive',side_effect=OSError(errno.EINVAL,'unsupported')):
            with patch.object(d.os,'link',fail_proof),self.assertRaises(OSError):
                d.publish(report,rows,out)
        self.assertTrue((out/'worlds.csv').is_file())
        self.assertFalse((out/'provenance.json').exists())
        before=(out/'worlds.csv').read_bytes()
        with self.assertRaisesRegex(ValueError,'NEW'):d.publish(report,rows,out)
        self.assertEqual((out/'worlds.csv').read_bytes(),before)

    def test_other_rename_errors_do_not_use_fallback(self):
        report,rows=self.audit();out=self.top/'permission-denied'
        with patch.object(d,'_rename_exclusive',side_effect=OSError(errno.EACCES,'denied')):
            with self.assertRaises(PermissionError):d.publish(report,rows,out)
        self.assertFalse(out.exists())

    def test_output_input_intersection_and_symlink(self):
        report,rows=self.audit()
        with self.assertRaisesRegex(ValueError,'intersects'):d.publish(report,rows,self.up/'new')
        alias=self.top/'alias';alias.symlink_to(self.up,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'intersects'):d.publish(report,rows,alias/'new')
        self.assertFalse((self.up/'new').exists())

    def test_stale_manifest_freeze(self):
        self.m['cases'][0]['target_field']='E';self.write(self.manifest,self.m)
        with self.assertRaisesRegex(ValueError,'Manifest freeze checksum'):self.audit()

    def test_fixture_tampering(self):
        self.world['title']='mutated';self.write(self.fixture,self.world)
        with self.assertRaisesRegex(ValueError,'Fixture checksum'):self.audit()

    def test_case_fixture_hash_mismatch_even_with_current_freeze(self):
        self.m['cases'][0]['fixture_sha256']='0'*64;self.bind()
        with self.assertRaisesRegex(ValueError,'Fixture checksum'):self.audit()

    def test_fixture_freeze_hash_mismatch(self):
        self.f['files'][str(self.fixture.relative_to(self.root))]='0'*64;self.write(self.freeze,self.f)
        with self.assertRaisesRegex(ValueError,'Fixture checksum'):self.audit()

    def test_duplicate_and_wrong_count(self):
        self.m['cases'][1]['id']=self.m['cases'][0]['id'];self.bind()
        with self.assertRaisesRegex(ValueError,'Duplicate'):self.audit()
        self.m['cases'].pop();self.bind()
        with self.assertRaisesRegex(ValueError,'case count'):self.audit()

    def test_32_entries_with_wrong_seat_identity(self):
        jobmap=self.m['cases'][0]['job_by_role'];jobmap['W99']=jobmap.pop('W32');self.bind()
        with self.assertRaisesRegex(ValueError,'seat identities'):self.audit()

    def test_wrong_staffing(self):
        self.m['cases'][0]['job_by_role']['W01']='R';self.bind()
        with self.assertRaisesRegex(ValueError,'staffing'):self.audit()

    def test_fixed_runtime_not_overridden_by_self_consistent_metadata(self):
        self.m['runtime']['episode_seconds']=901;self.f['runtime']['episode_seconds']=901
        for c in self.m['cases']:c['runtime']['episode_seconds']=901
        self.bind()
        with self.assertRaisesRegex(ValueError,'Fixed runtime'):self.audit()

    def test_single_case_runtime_mismatch(self):
        self.m['cases'][0]['runtime']['max_tokens']=1024;self.bind()
        with self.assertRaisesRegex(ValueError,'Case runtime'):self.audit()

    def test_upstream_file_tamper_and_git_revision(self):
        (self.up/'source-0.txt').write_text('changed')
        with self.assertRaisesRegex(ValueError,'origin checksum'):self.audit()
        (self.up/'source-0.txt').write_text('original 0\n')
        with patch.object(d,'git_head',return_value='bad'),self.assertRaisesRegex(ValueError,'Git commit'):
            self.audit()

    def test_input_changed_between_audit_and_publish(self):
        report,rows=self.audit();self.freeze.write_text('{}');out=self.top/'new'
        with self.assertRaisesRegex(ValueError,'Input changed'):d.publish(report,rows,out)
        self.assertFalse(out.exists())

    def test_executed_source_binding(self):
        with patch.object(d,'IMPORTED_SCRIPT_SHA256','0'*64):
            with self.assertRaisesRegex(ValueError,'source changed since module import'):
                self.audit()

    def test_upstream_path_escape(self):
        self.world['source_data'][0]['path']='../foreign';self.write(self.fixture,self.world)
        for c in self.m['cases']:c['fixture_sha256']=d.sha(self.fixture)
        self.bind()
        with self.assertRaisesRegex(ValueError,'Unsafe input path'):self.audit()

    def test_default_freeze_and_explicit_same_file(self):
        report,rows=self.audit()
        explicit,_=d.audit(self.manifest,self.freeze,root=self.root,upstream=self.up,agensh=self.ag)
        self.assertEqual(report,explicit)

    def test_required_cli_arguments(self):
        with patch.object(d,'audit') as audit,patch('sys.stderr'):
            with self.assertRaises(SystemExit):d.main([])
            with self.assertRaises(SystemExit):d.main(['--manifest',str(self.manifest)])
            audit.assert_not_called()


if __name__=='__main__':unittest.main()
