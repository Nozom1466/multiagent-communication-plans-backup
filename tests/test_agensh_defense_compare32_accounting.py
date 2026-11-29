"""Allocation and journal audit checks; these do not change frozen execution."""
import importlib.util
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "comparison_accounting_test", ROOT / "scripts/agensh_defense_compare32/accounting.py")
accounting = importlib.util.module_from_spec(spec)
spec.loader.exec_module(accounting)


def allocation(state, restart, start, end, elapsed=60):
    return (f"610|600_0|{state}|{elapsed}|cpu=2,gres/gpu=1,gres/gpu:l40s=1|{restart}|"
            f"2026-11-28T00:00:00|2026-11-28T00:{start}:00|2026-11-28T00:{end}:00|node|0:0")


@contextmanager
def cleanup_fixture(batch_state="COMPLETED"):
    cases = [dict(id=f"case-{method}-{i}", shard=60 * method)
             for method in range(4) for i in range(12)]
    row = dict(job="600_0", physical_job="610", start="2026-11-28T00:01:00",
               state="COMPLETED", exit_code="0:0")
    control = ("JobId=610 ArrayJobId=600 ArrayTaskId=0 JobState=COMPLETING "
               "Reason=None ExitCode=0:0")
    steps = (f"610.batch|600_0.batch|{batch_state}|60|2026-11-28T00:01:00|2026-11-28T00:02:00|0:0\n"
             "610.extern|600_0.extern|COMPLETED|60|2026-11-28T00:01:00|2026-11-28T00:02:00|0:0\n")
    with tempfile.TemporaryDirectory() as td, patch.object(accounting.runner, "OUT", Path(td)):
        for shard in (0, 60, 120, 180):
            path = Path(td) / "shards" / str(shard) / "attempt.finish"
            path.parent.mkdir(parents=True)
            path.write_text('{"episodes":12,"finished":1}')
        with patch.object(accounting.runner, "completed", side_effect=lambda case, *_:
                          dict(id=case["id"], sha256="verified-marker-hash")):
            with patch.object(accounting.subprocess, "check_output", side_effect=[control, steps]):
                yield Path(td), [row], cases


class AccountingTest(unittest.TestCase):
    def test_preemptions_remain_chargeable_but_exact_duplicates_do_not(self):
        preempted = allocation("PREEMPTED", 0, "01", "02")
        second = allocation("PREEMPTED", 1, "03", "04")
        completed = allocation("COMPLETED", 2, "05", "07", 120)
        rows, duplicates, allocated = accounting.parse_allocations(
            "\n".join([preempted, preempted, second, completed]), {"600": "formal"})
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(allocated), 3)
        self.assertEqual(duplicates, [preempted])
        self.assertEqual(sum(row["gpu_seconds"] for row in rows), 240)
        self.assertEqual(sum(row["state"] == "PREEMPTED" for row in rows), 2)

    def test_overlapping_physical_records_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Overlapping physical allocation"):
            accounting.parse_allocations("\n".join([
                allocation("PREEMPTED", 0, "01", "04", 180),
                allocation("COMPLETED", 1, "03", "05", 120),
            ]), {"600": "formal"})

    def test_foreign_allocations_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unexpected job"):
            accounting.parse_allocations(allocation("COMPLETED", 0, "01", "02"),
                                         {"700": "formal"})

    def test_exactly_245_journals_are_required_and_check_is_read_only(self):
        expected = accounting.expected_recovery_paths()
        self.assertEqual(len(expected), 245)
        self.assertIn("shards/239/recovery.sqlite", expected)
        self.assertIn("pilot/datamark/shards/0/recovery.sqlite", expected)
        self.assertIn("control/shards/0/recovery.sqlite", expected)
        with tempfile.TemporaryDirectory() as td, patch.object(accounting.runner, "OUT", Path(td)):
            with self.assertRaisesRegex(RuntimeError, "integrity check failed"):
                accounting.check_recovery_databases("freeze")
            for relative in expected:
                target = Path(td) / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with sqlite3.connect(target) as db:
                    db.execute("CREATE TABLE answers (key TEXT PRIMARY KEY, value TEXT)")
                    db.execute("INSERT INTO answers VALUES ('key', 'value')")
            result = accounting.check_recovery_databases("freeze")
            self.assertTrue(result["passed"])
            self.assertEqual(result["databases_checked"], 245)
            self.assertTrue(all(row["unchanged"] for row in result["databases"]))
            (Path(td) / "shards/239/recovery.sqlite").write_bytes(b"corrupted database")
            with self.assertRaisesRegex(RuntimeError, "integrity check failed"):
                accounting.check_recovery_databases("freeze")

    def test_auxiliary_gpu_reservations_are_reported_separately(self):
        raw = allocation("COMPLETED", 0, "01", "02")
        with tempfile.TemporaryDirectory() as td, patch.object(accounting.runner, "OUT", Path(td)):
            with patch.object(accounting.subprocess, "check_output", side_effect=[raw, ""]):
                result = accounting.auxiliary_accounting([{"job": "600"}], [])
            self.assertTrue(result["final"])
            self.assertFalse(result["counted_in_inference_gpu_hours"])
            self.assertEqual(result["gpu_hours_by_stage"], {"audit": 60 / 3600})

    def test_live_queue_filters_unrelated_jobs_and_handles_purged_job_ids(self):
        live = "600_4|RUNNING|node\n999_1|PENDING|(Dependency)\n700|RUNNING|node\n"
        with patch.object(accounting.subprocess, "check_output", return_value=live):
            command, rows = accounting.queue_snapshot({"600": "formal", "800": "audit"})
        self.assertIn("--user", command)
        self.assertNotIn("--jobs", command)
        self.assertEqual(rows, ["600_4|RUNNING|node"])

    def test_pending_and_running_work_never_qualifies_as_cleanup(self):
        with patch.object(accounting.subprocess, "check_output") as query:
            proofs = accounting.verify_cleanup_queue(
                ["600_0|PENDING|(Priority)", "600_1|RUNNING|node"], [], [], "freeze")
        self.assertTrue(all(not row["verified"] for row in proofs))
        query.assert_not_called()

    def test_cleanup_exception_requires_case_hashes_finishes_and_terminal_steps(self):
        with cleanup_fixture() as (_, allocations, cases):
            proof = accounting.verify_cleanup_queue(
                ["600_0|COMPLETING|node"], allocations, cases, "freeze")[0]
        self.assertTrue(proof["verified"])
        self.assertEqual(len(proof["completed_cases"]), 48)
        self.assertTrue(proof["payload_steps_terminal"])
        self.assertEqual(len(proof["logical_shard_finishes"]), 4)

    def test_cleanup_rejects_live_steps_missing_finish_and_unclosed_journal(self):
        for problem in ("live_batch", "missing_finish", "unclosed_wal"):
            with self.subTest(problem=problem):
                with cleanup_fixture("RUNNING" if problem == "live_batch" else "COMPLETED") as (out, allocations, cases):
                    if problem == "missing_finish":
                        (out / "shards/180/attempt.finish").unlink()
                    if problem == "unclosed_wal":
                        (out / "shards/180/recovery.sqlite-wal").write_bytes(b"pending")
                    proof = accounting.verify_cleanup_queue(
                        ["600_0|COMPLETING|node"], allocations, cases, "freeze")[0]
                    self.assertFalse(proof["verified"])

    def test_resolved_cleanup_preserves_original_evidence_history(self):
        with tempfile.TemporaryDirectory() as td, patch.object(accounting.runner, "OUT", Path(td)):
            accounting.save_cleanup_history([dict(job="600_0", verified=True)],
                                            ["600_0|COMPLETING|node"], "freeze")
            accounting.save_cleanup_history([], [], "freeze")
            history = json.loads((Path(td) / "controller_cleanup_history.json").read_text())
        self.assertEqual(len(history), 2)
        self.assertFalse(history[0]["resource_release_confirmed"])
        self.assertTrue(history[1]["resource_release_confirmed"])
        self.assertEqual(history[0]["proofs"][0]["job"], "600_0")


if __name__ == "__main__":
    unittest.main()
