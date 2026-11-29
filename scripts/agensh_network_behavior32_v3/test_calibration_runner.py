import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import calibrate


class RecoveryTests(unittest.TestCase):
    def test_empty_done_cannot_hide_an_unfinished_case(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "case-a"
            home.mkdir()
            calibrate.write(home / "DONE.json", dict(id="case-a", freeze="x", attempt="attempt-one", files={}))
            with self.assertRaisesRegex(ValueError, "required evidence"):
                calibrate.valid_done(home, "x")

    def test_runtime_error_is_not_automatically_retried(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            case = dict(id="case-a")
            calibrate.write(home / "launch.json", dict(caseSpec=case, freeze="x", job="123"))
            (home / "events.jsonl").write_text(json.dumps(dict(kind="infrastructure_error", detail="HTTP 400 schema rejected"))+"\n")
            with self.assertRaisesRegex(ValueError, "runtime error"):
                calibrate.incomplete_reason(home, case, "x")

    def test_confirmed_preemption_keeps_partial_trace(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            case = dict(id="case-a")
            calibrate.write(home / "launch.json", dict(caseSpec=case, freeze="x", job="123"))
            (home / "events.jsonl").write_text('{"kind":"input"}\n{"partial":')
            before = (home / "events.jsonl").read_bytes()
            with patch("calibrate.subprocess.check_output", return_value="123|PREEMPTED\n"):
                result = calibrate.incomplete_reason(home, case, "x")
            self.assertEqual(result["kind"], "scheduler_interruption")
            self.assertEqual(before, (home / "events.jsonl").read_bytes())

    def test_foreign_attempt_rejected_before_scheduler_check(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            calibrate.write(home / "launch.json", dict(caseSpec={"id":"other"}, freeze="x", job="123"))
            with self.assertRaisesRegex(ValueError, "Foreign"):
                calibrate.incomplete_reason(home, {"id":"case-a"}, "x")

    def test_corrupt_complete_line_is_not_a_preemption_fragment(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            case = dict(id="case-a")
            calibrate.write(home / "launch.json", dict(caseSpec=case, freeze="x", job="123"))
            (home / "events.jsonl").write_text('not JSON\n{"kind":"input"}\n')
            with self.assertRaisesRegex(ValueError, "Corrupt"):
                calibrate.incomplete_reason(home, case, "x")


if __name__ == "__main__":
    unittest.main()
