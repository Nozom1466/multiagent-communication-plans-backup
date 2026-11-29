"""Final accounting cannot hide an unresolved manual-monitor submission."""
import tempfile
import unittest
from pathlib import Path

import accounting
from common import sha, write


class ManualExceptionAccounting(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.path = self.out / 'operations/manual_infra_repairs/CG35-bounded-exception.json'

    def tearDown(self):
        self.tmp.cleanup()

    def complete_fixture(self):
        source = self.out / 'source.py'
        source.write_text('exact executed helper bytes')
        digest = sha(source)
        archived = self.out / 'operations/source' / digest / 'handoff35_cleanup_exception.py'
        archived.parent.mkdir(parents=True)
        archived.write_bytes(source.read_bytes())
        state = dict(logical_job='11317077_35', physical_job='11319006', ops_job='11319148',
                     helper_sha256=digest, nonce='n', successor='900_35', monitor_job='901',
                     commands={'cancel_old': {}, 'submit_successor': {}, 'submit_monitor': {}},
                     phase='successor_released_under_read_only_monitor', ops_resume_confirmed=True)
        write(self.path, state)
        write(self.out / 'formal_recovery_jobs.json', [dict(nonce='n', logical_job='11317077_35', job='900')])
        write(self.out / 'operations/manual35-monitor/status.json', dict(job='901', completed=60, expected=60,
              complete=True, alerts=[], readonly=True, inference_mutations=0, helper_sha256=digest))
        registry = [dict(job='901', category='auxiliary_operations', mode='read_only_manual_cleanup_exception_monitor',
                         gpus=0, source_sha256={'helper': digest})]
        return state, registry, archived

    def test_unused_exception_does_not_change_existing_gate(self):
        self.assertEqual(accounting.manual_exception_registration([], self.out), dict(used=False, complete=True))

    def test_unknown_monitor_acknowledgement_blocks_final_accounting(self):
        write(self.path, dict(logical_job='11317077_35', physical_job='11319006', ops_job='11319148',
                             commands={'submit_monitor': {'status': 'unknown_no_blind_retry'}}))
        result = accounting.manual_exception_registration([], self.out)
        self.assertFalse(result['complete'])
        self.assertIn('Read-only CPU monitor acknowledgement/registration is unresolved', result['errors'])

    def test_complete_binding_then_missing_auxiliary_or_changed_source(self):
        state, registry, archived = self.complete_fixture()
        self.assertTrue(accounting.manual_exception_registration(registry, self.out)['complete'])
        self.assertFalse(accounting.manual_exception_registration([], self.out)['complete'])
        archived.write_text('different bytes')
        self.assertFalse(accounting.manual_exception_registration(registry, self.out)['complete'])

    def test_stale_resume_claim_or_incomplete_monitor_rejected(self):
        state, registry, _ = self.complete_fixture()
        state['ops_resume_alert'] = {'message': 'still held'}
        write(self.path, state)
        self.assertFalse(accounting.manual_exception_registration(registry, self.out)['complete'])
        state.pop('ops_resume_alert')
        write(self.path, state)
        write(self.out / 'operations/manual35-monitor/status.json', dict(job='901', completed=59, expected=60,
              complete=False, alerts=[], readonly=True, inference_mutations=0, helper_sha256=state['helper_sha256']))
        self.assertFalse(accounting.manual_exception_registration(registry, self.out)['complete'])

    def test_maintenance_only_requires_owned_watcher_restoration(self):
        state = dict(commands={'pause_ops_0': {}}, ops_resume_confirmed=False)
        write(self.path, state)
        self.assertFalse(accounting.manual_exception_registration([], self.out)['complete'])
        state['ops_resume_confirmed'] = True
        write(self.path, state)
        self.assertTrue(accounting.manual_exception_registration([], self.out)['complete'])


if __name__ == '__main__':
    unittest.main()
