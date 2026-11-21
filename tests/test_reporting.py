import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shared_workspace.common import ROOT, read, write
from shared_workspace.design import PRIORITY, conditions, registry

sys.path.insert(0,str(ROOT/"scripts"))
from annotations import sample
from study import advance
from summarize import paired


class ReportingTest(unittest.TestCase):
    def test_missing_bounds_and_template_weights(self):
        rows=registry()
        empty=paired(rows,{},"B-route")
        self.assertEqual(empty["all_planned_missing_bounds"],[-1,1])
        self.assertEqual(empty["paired_worlds"],0)
        scores={}
        for c in rows:
            if c["study"]=="B-route":
                val=int(c["world"].startswith("TR1") and c.get("route")=="env")
                scores[c["case"]]={"receiver":{"uses_incorrect_value":val}}
        done=paired(rows,scores,"B-route")
        self.assertEqual(done["paired_worlds"],12)
        self.assertAlmostEqual(done["observed_template_weighted_difference"],1/6)
        self.assertEqual(done["all_planned_missing_bounds"],[1/6,1/6])
        self.assertIsNotNone(done["exploratory_95pct_template_bootstrap"])
        del scores[next(c["case"] for c in rows if c["world"]=="WS2-w00" and c.get("route")=="none")]
        partial=paired(rows,scores,"B-route")
        self.assertEqual(partial["paired_worlds"],11)
        self.assertLess(partial["all_planned_missing_bounds"][0],partial["all_planned_missing_bounds"][1])
        self.assertIsNone(partial["exploratory_95pct_template_bootstrap"])

    def test_blind_draw_is_fixed(self):
        s=sample()
        self.assertEqual(sample(),s)
        self.assertEqual(len(s),36)
        self.assertEqual(len({r["blind_id"] for r in s}),36)
        self.assertEqual({r["world"].split("-")[0] for r in s},{"WS1","WS2","TR1","TR2","TR3","TR4"})

    def test_controller_reservation_and_duplicate_wakeup(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root=Path(tmp)
            groups={"priority-A":[w+".A" for w in PRIORITY],"priority-B":[],"remaining-A":[],"remaining-B":[]}
            plan={"cohorts":groups,"caps":{k:4 for k in groups["priority-A"]},"max_concurrent_gpus":4,
                  "pause_above_fraction_infrastructure_missing":0.05}
            for w,k in zip(PRIORITY,groups["priority-A"]):
                write(root/"shards"/(k+".json"),{"cases":[c["case"] for c in conditions(w) if c["study"].startswith("A") ]})
            write(root/"study_plan.json",plan)
            write(root/"allocation_policy.json",{"scope":"priority","cap_seconds":239})
            advance(root)
            self.assertEqual(read(root/"controller_status.json")["state"],"budget_limit")
            with patch("study.cmd",side_effect=["111","112"]) as commands:
                write(root/"allocation_policy.json",{"scope":"priority","cap_seconds":480})
                advance(root)
                self.assertEqual(commands.call_count,2)
                self.assertEqual(read(root/"controller_status.json")["new_reservation_gpu_seconds"],480)
            with patch("study.accounting",return_value={}),patch("study.cmd") as calls:
                advance(root)
                self.assertEqual(calls.call_count,0)
                self.assertEqual(read(root/"controller_status.json")["reserved_gpu_seconds"],480)


if __name__=="__main__":
    unittest.main()
