"""Infrastructure retry tests; no Slurm mutation and no scientific runtime edits."""
import os
from pathlib import Path
import tempfile
import shlex
import threading
import time
import unittest
from unittest.mock import patch

import operations_watch as watch
import operations_recovery as recovery


class OperationsTests(unittest.TestCase):
    def control(self, **overrides):
        data = dict(JobId="123", ArrayJobId="11317076", ArrayTaskId="4", JobName="handoff32-k1",
                    UserId=f"tianshim({os.getuid()})", Account="cx", Partition="preempt", QOS="preempt_qos",
                    WorkDir=str(watch.ROOT), Command=str(watch.ROOT / "scripts/agensh_handoff32/worker.sh"),
                    ReqTRES="cpu=16,mem=160G,node=1,gres/gpu=1,gres/gpu:l40s=1", TresPerNode="gres/gpu:L40S:1",
                    JobState="TIMEOUT")
        data["CPUs/Task"] = "16"
        data.update(overrides)
        return " ".join(f"{key}={value}" for key, value in data.items())

    def test_harmless_completed_case_never_retries(self):
        for state in watch.TERMINAL:
            self.assertEqual(watch.retry_decision(state, False, [], 0, 0, 1000), "completed_cases_retained")

    def test_auto_requeued_preemption_is_not_requeued_twice(self):
        self.assertEqual(watch.retry_decision("PREEMPTED", True, ["case"], 0, 0, 1000), "already_queued_or_running")

    def test_only_explicit_infrastructure_states(self):
        for state in ("TIMEOUT", "NODE_FAIL", "PREEMPTED"):
            self.assertEqual(watch.retry_decision(state, False, ["case"], 0, 0, 1000), "requeue_incomplete_infrastructure_failure")
        for state in ("FAILED", "OUT_OF_MEMORY", "CANCELLED", "COMPLETED", "BOOT_FAIL"):
            self.assertEqual(watch.retry_decision(state, False, ["case"], 0, 0, 1000), "manual_diagnosis_required")

    def test_exponential_backoff_and_bounded_retries(self):
        self.assertEqual(watch.retry_decision("TIMEOUT", False, ["case"], 2, 0, 479), "infrastructure_backoff")
        self.assertEqual(watch.retry_decision("TIMEOUT", False, ["case"], 2, 0, 480), "requeue_incomplete_infrastructure_failure")
        self.assertEqual(watch.retry_decision("TIMEOUT", False, ["case"], 3, 0, 99999), "retry_limit_manual_diagnosis")

    def test_formal_identity_enforces_model_resources_and_owner(self):
        target = dict(array="11317076", shard=4, K=1)
        self.assertEqual(watch.identity(self.control(), target=target)["JobId"], "123")
        for changes in (dict(UserId="other(999999)"), dict(ArrayTaskId="5"), dict(TresPerNode="gres/gpu:H100:1"),
                        dict(ReqTRES="cpu=4,mem=160G"), dict(Command="/tmp/unknown.sh"), dict(QOS="normal")):
            with self.assertRaises(ValueError):
                watch.identity(self.control(**changes), target=target)

    def test_self_requeue_cannot_target_root_or_other_jobs(self):
        own = self.control(JobName="handoff-ops-watch", QOS="preempt_cpu_qos", JobState="RUNNING",
                           ReqTRES="cpu=1,mem=4G,node=1", **{"CPUs/Task": "1"},
                           Command=str(watch.ROOT / "scripts/agensh_handoff32/operations_worker.sh"))
        registration = dict(job="123", resources=dict(cpus=1, memory_gib=4, gpus=0, partition="preempt", qos="preempt_cpu_qos"))
        self.assertEqual(watch.identity(own, own_job="123", own_registration=registration)["JobId"], "123")
        with self.assertRaises(ValueError):
            watch.identity(own, own_job="124", own_registration=registration)
        with self.assertRaises(ValueError):
            watch.identity(self.control(), own_job="123", own_registration=registration)

    def test_brisket_auxiliary_requires_exact_registration_and_resources(self):
        own = self.control(JobName="handoff-ops-watch", Partition="brisket", QOS="brisket_qos", JobState="RUNNING",
                           ReqTRES="cpu=1,mem=4G,node=1", **{"CPUs/Task": "1"},
                           Command=str(watch.ROOT / "scripts/agensh_handoff32/operations_worker.sh"))
        registration = dict(job="123", resources=dict(cpus=1, memory_gib=4, gpus=0, partition="brisket", qos="brisket_qos"))
        self.assertEqual(watch.identity(own, own_job="123", own_registration=registration)["JobId"], "123")
        with self.assertRaises(ValueError):
            watch.identity(own, own_job="123")
        for before, after in (("cpu=1", "cpu=2"), ("mem=4G", "mem=8G"),
                              ("node=1", "node=1,gres/gpu=1"), ("Partition=brisket", "Partition=preempt"),
                              ("QOS=brisket_qos", "QOS=preempt_cpu_qos")):
            with self.assertRaises(ValueError):
                watch.identity(own.replace(before, after), own_job="123", own_registration=registration)
        with self.assertRaises(ValueError):
            watch.identity(self.control(Partition="brisket"), target=dict(array="11317076", shard=4, K=1))

    def test_time_left_handles_days_and_unlimited(self):
        self.assertEqual(watch.seconds_left("2-03:04:05"), 183845)
        self.assertEqual(watch.seconds_left("04:59"), 299)
        self.assertIsNone(watch.seconds_left("UNLIMITED"))

    def test_preempted_allocations_retained_while_placeholder_ignored(self):
        text = "11317076_4|123|PREEMPTED|0:0|a|b|c|node\n11317076_[5-15%8]|1|PENDING|0:0|Unknown|Unknown|c|None assigned\n"
        rows = watch.parse_allocations(text, {"11317076_4": {}})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "PREEMPTED")
        with self.assertRaises(ValueError):
            watch.parse_allocations(text.replace("11317076_4", "999_4"), {"11317076_4": {}})

    def test_retry_intent_precedes_command_and_same_allocation_is_not_retried(self):
        target = dict(array="11317076", shard=4, K=1, cases=[])
        row = dict(JobID="11317076_4", JobIDRaw="123", State="TIMEOUT", state="TIMEOUT", ExitCode="0:0",
                   Start="a", End="b", Submit="a", NodeList="node")
        signature = "11317076_4|a|b|TIMEOUT|0:0"
        commands = []
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            watch.write(home / "freeze.json", dict(files={}))
            watch.write(home / "recovery_state.json", dict(failures={signature: dict(first_observed=0)}, actions=[]))

            def execute(argv):
                commands.append(argv)
                if argv[:2] == ["scontrol", "requeue"]:
                    state = watch.read(home / "recovery_state.json")
                    self.assertEqual(len(state["actions"]), 1)
                    self.assertTrue((home / state["actions"][0]["receipt"]).exists())
                    return dict(returncode=0, stdout="", stderr="")
                return dict(returncode=0, stdout=self.control(), stderr="")

            with patch.object(watch, "HOME", home), patch.object(watch, "OUT", home), \
                 patch.object(watch, "snapshot", return_value=dict(queued={}, allocations=[row])), \
                 patch.object(watch, "case_evidence", return_value=dict(completed_markers={"retained": "sha"}, missing_cases=["missing"])), \
                 patch.object(watch, "fingerprint", return_value=("source", {})), \
                 patch.object(watch, "checked", side_effect=lambda argv: dict(stdout=self.control() if argv[:2] == ["scontrol", "show"] else "", returncode=0)), \
                 patch.object(watch, "command", side_effect=execute):
                first = watch.cycle({"11317076_4": target}, "source", mutate=True)
                second = watch.cycle({"11317076_4": target}, "source", mutate=True)
            self.assertEqual(len(first["actions"]), 1)
            self.assertEqual(len([row for row in commands if row[:2] == ["scontrol", "requeue"]]), 1)
            self.assertEqual(second["alerts"][0]["decision"], "same_allocation_already_requeued_manual_if_not_visible")

    def original_command(self):
        return ["sbatch", "--parsable", "--job-name=handoff32-k1", "--gres=gpu:L40S:1", "--cpus-per-task=16",
                "--mem=160G", "--time=04:00:00", "--time-min=00:20:00", "--exclude=babel-p9-28,babel-o5-24",
                "--array=0,1,2,3,4,5%8", "--output=/registered/path/formal-%A_%a.out", "scripts/agensh_handoff32/worker.sh", "main"]

    def accounting_row(self, target, state="TIMEOUT"):
        return dict(JobID=f'{target["array"]}_{target["shard"]}', UID=str(os.getuid()), JobName="handoff32-k1",
                    Account="cx", QOS="preempt_qos", Partition="preempt", ReqTRES="cpu=16,mem=160G,gres/gpu=1,gres/gpu:l40s=1",
                    AllocTRES="cpu=16,mem=160G,gres/gpu=1,gres/gpu:l40s=1", SubmitLine=shlex.join(target["registered_command"]),
                    WorkDir=str(watch.ROOT), State=state, ExitCode="0:0", Start="a", End="b", Submit="a", Comment="")

    def test_recovery_template_changes_only_array_log_and_provenance(self):
        original = self.original_command()
        result = recovery.template(original, 4, "a" * 32)
        kept = lambda values: [v for v in values if not v.startswith(("--array=", "--output=", "--comment="))]
        self.assertEqual(kept(original), kept(result))
        self.assertIn("--array=4%1", result)
        self.assertEqual(original[-1], "main")

    def test_full_accounting_identity_and_resources_required(self):
        target = dict(array="11317076", shard=4, K=1, registered_command=self.original_command())
        row = self.accounting_row(target)
        recovery.validate(row, target)
        for key, value in (("UID", "999"), ("ReqTRES", "cpu=1,mem=1G"), ("State", "CANCELLED"),
                           ("WorkDir", "/tmp"), ("SubmitLine", "sbatch other.sh")):
            with self.assertRaises(ValueError): recovery.validate(dict(row, **{key: value}), target)

    def test_aged_recovery_acknowledgement_registers_same_logical_cases(self):
        original = self.original_command()
        target = dict(array="11317076", original_array="11317076", logical_job="11317076_4", shard=4, K=1,
                      cases=[], registered_command=original, original_command=original)
        row = dict(JobID="11317076_4", JobIDRaw="123", State="TIMEOUT", state="TIMEOUT", ExitCode="0:0", Start="a", End="b", Submit="a", NodeList="node")
        full = self.accounting_row(target)
        signature = "11317076_4|a|b|TIMEOUT|0:0"
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            watch.write(home / "freeze.json", dict(files={}))
            watch.write(home / "recovery_state.json", dict(failures={signature: dict(first_observed=0)}, actions=[]))
            calls = []
            def execute(argv):
                calls.append(argv)
                if argv[0] == "sbatch":
                    intents = list((home / "submission_intents").glob("*.json"))
                    self.assertEqual(len(intents), 1)
                    self.assertEqual(watch.read(intents[0])["status"], "submission_unknown")
                    return dict(returncode=0, stdout="234\n", stderr="")
                return dict(returncode=1, stdout="", stderr="Job not found")
            def inspect(argv):
                if argv[0] == "sacct":
                    return dict(returncode=0, stdout="|".join(full[k] for k in recovery.FIELDS) + "\n", stderr="")
                return dict(returncode=0, stdout="", stderr="")
            with patch.object(watch, "HOME", home), patch.object(watch, "OUT", home), patch.object(recovery, "OUT", home), \
                 patch.object(watch, "snapshot", return_value=dict(queued={}, allocations=[row])), \
                 patch.object(watch, "case_evidence", return_value=dict(completed_markers={"done": "sha"}, missing_cases=["missing"])), \
                 patch.object(watch, "fingerprint", return_value=("source", {})), patch.object(watch, "command", side_effect=execute), \
                 patch.object(watch, "checked", side_effect=inspect):
                report = watch.cycle({"11317076_4": target}, "source", mutate=True)
                registration, = recovery.ledger()
                self.assertEqual(registration["job"], "234")
                self.assertEqual(registration["logical_job"], "11317076_4")
                self.assertEqual(report["complete_cases"], 1)
            self.assertEqual(len([c for c in calls if c[0] == "sbatch"]), 1)

    def test_physical_recovery_is_not_extra_coverage_and_new_cancel_prevents_retry(self):
        one = dict(array="11317076", logical_job="11317076_4", shard=4, K=1, cases=[])
        two = dict(one, array="234")
        old = dict(JobID="11317076_4", State="TIMEOUT", state="TIMEOUT", ExitCode="0:0", Submit="a", Start="a", End="b")
        new = dict(old, JobID="234_4", State="CANCELLED", state="CANCELLED", Submit="c", Start="d", End="e")
        with tempfile.TemporaryDirectory() as directory, patch.object(watch, "HOME", Path(directory)), \
             patch.object(watch, "OUT", Path(directory)), patch.object(recovery, "OUT", Path(directory)), \
             patch.object(watch, "snapshot", return_value=dict(queued={}, allocations=[old, new])), \
             patch.object(watch, "case_evidence", return_value=dict(completed_markers={"done": "sha"}, missing_cases=["missing"])), \
             patch.object(watch, "command") as mutate:
            report = watch.cycle({"11317076_4": one, "234_4": two}, "source", mutate=True)
            self.assertEqual(report["complete_cases"], 1)
            self.assertEqual(report["alerts"][0]["decision"], "manual_diagnosis_required")
            mutate.assert_not_called()

    def test_unresolved_nonce_blocks_even_without_state_action_or_with_new_signature(self):
        target = dict(array="11317076", logical_job="11317076_4", shard=4, K=1, cases=[])
        row = dict(JobID="11317076_4", State="TIMEOUT", state="TIMEOUT", ExitCode="0:0", Submit="new", Start="new", End="newer")
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            intent = dict(logical_job="11317076_4", parent_physical_job="11317076_4", signature="older signature",
                          nonce="a" * 32, status="prepared")
            watch.write(home / "submission_intents/a.json", intent)
            with patch.object(watch, "HOME", home), patch.object(watch, "OUT", home), patch.object(recovery, "OUT", home), \
                 patch.object(watch, "snapshot", return_value=dict(queued={}, allocations=[row])), \
                 patch.object(watch, "case_evidence", return_value=dict(completed_markers={}, missing_cases=["case"])), \
                 patch.object(watch, "command") as mutate:
                report = watch.cycle({"11317076_4": target}, "source", mutate=True)
            self.assertEqual(report["alerts"][0]["decision"], "unresolved_submission_intent_no_mutation")
            self.assertEqual(report["alerts"][0]["reserved_attempts"], 1)
            mutate.assert_not_called()

    def test_aborted_queue_race_does_not_consume_retry_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            intent = dict(logical_job="11317076_4", parent_physical_job="11317076_4", signature="s",
                          nonce="a" * 32, status="aborted_new_queue_entry")
            watch.write(home / "submission_intents/a.json", intent)
            state = dict(actions=[dict(job="11317076_4", logical_job="11317076_4", signature="s", receipt="submission_intents/a.json")])
            with patch.object(watch, "HOME", home), patch.object(watch, "OUT", home), patch.object(recovery, "OUT", home):
                history, unknown = watch.attempt_history(state, "11317076_4")
            self.assertEqual(history, [])
            self.assertEqual(unknown, [])

    def test_unknown_submission_is_queried_by_nonce_never_resubmitted(self):
        intent = dict(nonce="a" * 32, prepared_at=1000)
        with tempfile.TemporaryDirectory() as directory, patch.object(recovery, "OUT", Path(directory)):
            calls = []
            def lookup(argv):
                calls.append(argv)
                return dict(returncode=0, stdout="", stderr="")
            result = recovery.reconcile(intent, lookup)
        self.assertEqual(result["status"], "uncertain_submission_manual_diagnosis")
        self.assertEqual(calls[0][0], "sacct")
        self.assertFalse(any(c[0] == "sbatch" for c in calls))

    def test_unknown_pending_array_placeholder_remains_uncertain_without_crash(self):
        nonce = "a" * 32
        intent = dict(nonce=nonce, prepared_at=1000, shard=4, K=1, command=recovery.template(self.original_command(), 4, nonce))
        target = dict(array="234", shard=4, K=1, registered_command=intent["command"])
        row = self.accounting_row(target, state="PENDING")
        row.update(JobID="234_[4%1]", Comment="handoff32-recovery:" + nonce)
        text = "|".join(row[k] for k in recovery.FIELDS) + "\n"
        with tempfile.TemporaryDirectory() as directory, patch.object(recovery, "OUT", Path(directory)):
            result = recovery.reconcile(intent, lambda argv: dict(returncode=0, stdout=text, stderr=""))
            self.assertEqual(recovery.ledger(), [])
        self.assertEqual(result["status"], "uncertain_submission_manual_diagnosis")
        self.assertEqual(result["reason"], "accounting_element_not_expanded")

    def test_empty_comment_uses_exact_persisted_submission_token(self):
        nonce = "a" * 32
        argv = recovery.template(self.original_command(), 4, nonce)
        target = dict(array="234", shard=4, K=1, registered_command=argv)
        row = self.accounting_row(target, state="PENDING")
        self.assertEqual(row["Comment"], "")
        self.assertTrue(recovery.has_submit_nonce(row, nonce))
        recovery.validate(row, target, require_terminal=False)
        self.assertFalse(recovery.has_submit_nonce(dict(row, SubmitLine=shlex.join(["sbatch", "--other=--comment=handoff32-recovery:" + nonce])), nonce))
        self.assertFalse(recovery.has_submit_nonce(dict(row, SubmitLine="sbatch 'malformed"), nonce))
        with self.assertRaises(ValueError):
            recovery.validate(dict(row, Comment="handoff32-recovery:" + "b" * 32), target, require_terminal=False)
        mismatched = [item.replace(nonce, "b" * 32) if item.startswith("--output=") else item for item in argv]
        with self.assertRaises(ValueError):
            recovery.validate(dict(row, SubmitLine=shlex.join(mismatched)), target, require_terminal=False)

    def test_deadline_guard_runs_independently_of_main_io(self):
        stop, fired = threading.Event(), threading.Event()
        with patch.object(watch, "self_deadline", side_effect=lambda job, registration: fired.set() or True):
            thread = threading.Thread(target=watch.deadline_guard, args=("123", stop, {}))
            thread.start()
            self.assertTrue(fired.wait(1))
            thread.join(1)
        self.assertTrue(stop.is_set())

    def test_deadline_intent_survives_stalled_shared_copy(self):
        release, copies = threading.Event(), []
        real_write = watch.write
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); shared = base / "shared"; local = base / "local"
            def storage(path, data):
                if str(path).startswith(str(shared)):
                    copies.append(threading.current_thread()); release.wait(10)
                real_write(path, data)
            def execute(argv):
                self.assertEqual(argv, ["scontrol", "requeue", "123"])
                intents = list(local.glob("**/*-intent.json"))
                self.assertEqual(len(intents), 1)
                self.assertEqual(watch.read(intents[0])["phase"], "intent")
                return dict(returncode=0, stdout="", stderr="")
            began = time.monotonic()
            with patch.object(watch, "HOME", shared), patch.object(watch.tempfile, "gettempdir", return_value=str(local)), \
                 patch.object(watch, "write", side_effect=storage), patch.object(watch, "command", side_effect=execute):
                self.assertTrue(watch.deadline_requeue("123", {}, {}, 200, False))
                self.assertLess(time.monotonic() - began, 6)
                release.set()
                for thread in copies: thread.join(2)
            self.assertEqual(len(list(shared.glob("**/*-intent.json"))), 1)
            self.assertEqual(len(list(shared.glob("**/*-result.json"))), 1)


if __name__ == "__main__":
    unittest.main()
