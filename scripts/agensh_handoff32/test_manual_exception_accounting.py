"""Final accounting cannot hide an unresolved manual-monitor submission."""
import tempfile
import unittest
from pathlib import Path

import accounting
from common import read, sha, write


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

    def terminal_fixture(self):
        state, _, _ = self.complete_fixture()
        state.update(successor='11322758_35', monitor_job='11322759')
        write(self.path, state)
        write(self.out / 'formal_recovery_jobs.json', [dict(nonce='n', logical_job='11317077_35', job='11322758')])
        registry = [dict(job='11322759', category='auxiliary_operations',
            mode='read_only_manual_cleanup_exception_monitor', gpus=0,
            source_sha256={'helper': state['helper_sha256']})]
        write(self.out / 'operations_jobs.json', registry)
        write(self.out / 'operations/manual35-monitor/status.json', dict(job='11322759', completed=56, expected=60,
            complete=False, readonly=True, inference_mutations=0, alerts=[], helper_sha256=state['helper_sha256']))
        write(self.out / 'operations/resume_proofs/K2-35-before-1795953523.json', {'cached': 54})
        log = self.out / 'slurm/manual35-monitor-11322759.out'
        log.parent.mkdir(); log.write_text('FAILED: empty controller jobs list')
        pointer = self.out / 'audit/accepted_auditor.json'
        write(pointer, dict(accepted_audit_source_sha256='auditor', regressions_passed=True, release_blocked=False))
        audit = self.out / 'audit/formal/summary.json'
        write(audit, dict(complete=True, passed=True, audited_cases=3600, expected_cases=3600, missing=0,
                         regression_tests_passed=True, workers_ended=115200,
                         final_raw_hash_revalidation=True, errors=[], audit_source_sha256='auditor'))
        write(self.out / 'analysis/independent_statistics.json', dict(complete=True, passed=True, formal_episodes=3600,
            accepted_auditor_pointer_sha256=sha(pointer), accepted_audit_source_sha256='auditor', independent_audit_sha256=sha(audit)))
        source = self.out / 'operations/source/builder/builder.py'
        source.parent.mkdir(parents=True); source.write_text('independent read-only proof builder')
        paths = dict(transaction='operations/manual_infra_repairs/CG35-bounded-exception.json',
            baseline='operations/resume_proofs/K2-35-before-1795953523.json', recovery_registry='formal_recovery_jobs.json',
            operations_registry='operations_jobs.json', monitor_status='operations/manual35-monitor/status.json',
            monitor_log='slurm/manual35-monitor-11322759.out', independent_audit='audit/formal/summary.json',
            independent_statistics='analysis/independent_statistics.json', accepted_auditor='audit/accepted_auditor.json')
        proof = dict(complete=True, passed=True, readonly=True, inference_mutations=0,
            **{key: state[key] for key in ('logical_job', 'physical_job', 'successor', 'monitor_job')},
            checks=dict(deep_valid_cases=60, cached_cases_unchanged=54, partial_files_unchanged=4,
                        partial_bytes_unchanged=1117935, old_job_absent=True, ops_restored=True, failed_monitor_preserved=True),
            source=dict(path=str(source.relative_to(self.out)), sha256=sha(source)),
            bindings={key: dict(path=value, sha256=sha(self.out/value)) for key,value in paths.items()},
            failed_monitor_accounting=dict(job='11322759', state='FAILED', exit_code='1:0', cpus=1, gpus=0, elapsed_seconds=494))
        return state, registry, proof

    def save_terminal(self, proof):
        path = self.out / 'operations/manual_infra_repairs/CG35-terminal-proof.json'
        write(path, proof)
        write(self.out / 'operations/manual_infra_repairs/CG35-terminal-proof-review.json',
              dict(passed=True, proof_sha256=sha(path), proof_source_sha256=proof['source']['sha256']))

    def test_independent_terminal_proof_does_not_relabel_failed_monitor(self):
        _, registry, proof = self.terminal_fixture()
        old = (self.out / proof['bindings']['monitor_status']['path']).read_bytes()
        self.save_terminal(proof)
        result = accounting.manual_exception_registration(registry, self.out)
        self.assertTrue(result['complete'])
        self.assertFalse(result['monitor_completed'])
        self.assertTrue(result['independent_terminal_proof']['failed_monitor_still_failed'])
        self.assertEqual(old, (self.out / proof['bindings']['monitor_status']['path']).read_bytes())

    def test_terminal_proof_requires_each_completion_and_identity_check(self):
        _, registry, proof = self.terminal_fixture()
        for key in proof['checks']:
            original = proof['checks'][key]
            proof['checks'][key] = False
            self.save_terminal(proof)
            self.assertFalse(accounting.manual_exception_registration(registry, self.out)['complete'], key)
            proof['checks'][key] = original
        proof['successor'] = 'foreign_35'; self.save_terminal(proof)
        self.assertFalse(accounting.manual_exception_registration(registry, self.out)['complete'])

    def test_terminal_proof_requires_full_audit_and_statistics(self):
        _, registry, proof = self.terminal_fixture()
        for key, field, bad in [('independent_audit','final_raw_hash_revalidation',False),
                                ('independent_audit','audited_cases',3599),
                                ('independent_audit','expected_cases',3599),
                                ('independent_audit','missing',1),
                                ('independent_audit','regression_tests_passed',False),
                                ('accepted_auditor','regressions_passed',False),
                                ('accepted_auditor','release_blocked',True),
                                ('independent_statistics','passed',False),
                                ('independent_statistics','accepted_auditor_pointer_sha256','old')]:
            path = self.out / proof['bindings'][key]['path']
            original = read(path); changed = dict(original); changed[field] = bad; write(path,changed)
            proof['bindings'][key]['sha256'] = sha(path); self.save_terminal(proof)
            self.assertFalse(accounting.manual_exception_registration(registry, self.out)['complete'],field)
            write(path,original); proof['bindings'][key]['sha256'] = sha(path)

    def test_terminal_proof_retains_failed_monitor_cost_and_registration(self):
        _, registry, proof = self.terminal_fixture()
        for key,bad in [('state','COMPLETED'),('gpus',1),('elapsed_seconds',0),('job','other')]:
            original=proof['failed_monitor_accounting'][key]; proof['failed_monitor_accounting'][key]=bad
            self.save_terminal(proof)
            self.assertFalse(accounting.manual_exception_registration(registry,self.out)['complete'],key)
            proof['failed_monitor_accounting'][key]=original
        self.save_terminal(proof)
        self.assertFalse(accounting.manual_exception_registration([],self.out)['complete'])

    def test_terminal_proof_source_evidence_and_review_hashes_are_required(self):
        _, registry, proof = self.terminal_fixture()
        self.save_terminal(proof)
        review=self.out/'operations/manual_infra_repairs/CG35-terminal-proof-review.json'
        review.unlink()
        self.assertFalse(accounting.manual_exception_registration(registry,self.out)['complete'])
        self.save_terminal(proof)
        (self.out/proof['source']['path']).write_text('changed')
        self.assertFalse(accounting.manual_exception_registration(registry,self.out)['complete'])


if __name__ == '__main__':
    unittest.main()
