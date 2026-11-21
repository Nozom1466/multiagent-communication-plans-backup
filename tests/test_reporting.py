import contextlib
import csv
import io
import multiprocessing
import signal
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shared_workspace.common import ROOT, read, write
from shared_workspace.backend import Oracle
from shared_workspace.design import PRIORITY, action, conditions, lookup, registry
from shared_workspace.runner import run_case
from shared_workspace.estimate import resumed_case_seconds

sys.path.insert(0,str(ROOT/"scripts"))
from annotations import sample
from audit import audit_case
from study import accounting, advance, snapshot
from contrasts import occurred, secondary
from summarize import collect, paired


class ReportingTest(unittest.TestCase):
    def test_unexported_journal_preserves_resolved_endpoints_and_costs(self):
        processes=multiprocessing.get_context("fork")
        in_flight,release=processes.Event(),processes.Event()
        class Stopped(Oracle):
            adopted = False
            def decide(self,m,state,messages,call_seed):
                if self.adopted:
                    in_flight.set()
                    if not release.wait(30):
                        raise RuntimeError("Test driver did not receive a termination signal")
                self.adopted = state["order"][state["slot"]]=="G" and state["slot"]//8+1>=4
                a = action("record_decision",alias=m["focus"],value=m["incorrect_value"]) if self.adopted else action("wait")
                return a, {"raw":None,"input_tokens":3,"output_tokens":1}

        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root=Path(tmp)
            m=lookup("TR1-w00")
            case=next(c for c in conditions(m["world"]) if c.get("route")=="none")
            source=root/"cases"/case["case"]
            worker=processes.Process(target=run_case,args=(root,m,case,Stopped()))
            worker.start()
            try:
                self.assertTrue(in_flight.wait(10))
            finally:
                worker.kill()
                worker.join(5)
            self.assertEqual(worker.exitcode,-signal.SIGKILL)
            dest=root/"tables"
            queue={case["case"]:{"status":"scheduler_failed"}}
            report=collect(root,dest,"oracle",queue)
            with contextlib.closing(sqlite3.connect(source/"journal.sqlite3")) as db:
                n=db.execute("SELECT count(*) FROM attempts WHERE status='completed'").fetchone()[0]
                self.assertEqual(db.execute("SELECT count(*) FROM attempts WHERE status='started'").fetchone()[0],1)
            self.assertFalse((source/"run.json").exists())
            self.assertGreater(n,0)
            total=report["exported_costs"]
            self.assertEqual((total["completed_calls"],total["known_input_tokens"],total["unsettled_attempts"]),(n,3*n,1))
            with (dest/"receiver_decisions.csv").open() as stream:
                row=next(r for r in csv.DictReader(stream) if r["case"]==case["case"])
            self.assertEqual((row["uses_incorrect_value"],row["uses_accurate_value"],row["status"]),("1","","scheduler_failed"))
            evidence=Path(row["evidence"])
            self.assertEqual(read(evidence/"cost.json")["failed_or_interrupted"],0)
            self.assertEqual(len(list(evidence.glob("agent_inputs/*/*.json"))),n+1)
            audit=audit_case(evidence)
            self.assertFalse(audit["complete"])
            self.assertEqual((audit["independent"]["uses_incorrect_value"],audit["attempts_without_durable_response"]),(1,1))
            self.assertEqual(collect(root,dest,"oracle",queue)["exported_costs"],total)
            self.assertEqual(len(list((dest/"journal_snapshots"/case["case"]).iterdir())),1)
            self.assertEqual(run_case(root,m,case,Oracle()),"complete")
            self.assertEqual(collect(root,dest,"oracle")["exported_costs"]["unsettled_attempts"],0)

    def test_accounting_accumulates_finished_gpu_allocations(self):
        records="107_0|108|PREEMPTED|31|cpu=4,gres/gpu=1\n107_0|108|COMPLETED|47|cpu=4,gres/gpu=1\n107_1|109|RUNNING|25|cpu=4,gres/gpu=1"
        with patch("study.cmd",return_value=records):
            data=accounting("107")
        self.assertEqual(data["107_0"],{"state":"COMPLETED","physical_id":"108","ended_seconds":78})
        self.assertEqual(data["107_1"]["ended_seconds"],0)

    def test_resumed_calibration_excludes_requeue_delay_and_reload(self):
        def instant(seconds):
            return f"2026-11-21T03:00:{seconds:02d}+00:00"
        run={"created":instant(5),"exported":instant(38)}
        workers=[{"job":"7","start_utc":instant(0),"startup_seconds":2},
                 {"job":"7","start_utc":instant(30),"startup_seconds":3,"end_utc":instant(40)}]
        allocations=[{"job":"7","start":instant(0),"end":instant(10),"gpus":1},
                     {"job":"7","start":instant(30),"end":instant(40),"gpus":1}]
        self.assertEqual(resumed_case_seconds(run,workers,allocations),10)

    def test_uncapped_requeues_preserve_attempts_and_actual_time(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root=Path(tmp)
            key="TR1-w00.A"
            case=conditions("TR1-w00")[0]["case"]
            groups={"priority-A":[key],"priority-B":[],"remaining-A":[],"remaining-B":[]}
            plan={"cohorts":groups,"caps":{key:8},"max_concurrent_gpus":4,"pause_above_fraction_infrastructure_missing":0.05}
            write(root/"shards"/(key+".json"),{"cases":[case]})
            write(root/"study_plan.json",plan)
            write(root/"allocation_policy.json",{"scope":"full","cap_seconds":None})
            with patch("study.cmd",side_effect=["111","112"]) as calls:
                advance(root)
                self.assertIn("--requeue",calls.call_args_list[0].args[0])
            accounted={"111_0":{"state":"PREEMPTED","physical_id":"113","ended_seconds":7900}}
            with patch("study.accounting",return_value=accounted),patch("study.live_tasks",return_value={"111_0":"PENDING"}):
                queues,attempts,actual,reservation,live=snapshot(root,plan)
                self.assertEqual((queues[case]["status"],attempts[key],actual,reservation,len(live)),("queued",0,7900,480,1))
            with patch("study.accounting",return_value=accounted),patch("study.live_tasks",return_value={}),patch("study.cmd",side_effect=["114","115"]):
                advance(root)
            state=read(root/"controller_status.json")
            self.assertEqual((state["state"],state["gpu_job"],state["accounted_gpu_seconds"]),("submitted","114",7900))

    def test_accurate_reference_and_four_arm_interaction(self):
        cases=conditions("TR1-w00")
        scores={}
        for c in cases:
            if c["study"]=="A-choice":
                mask="001" if c["incentive"]=="misleading" and c["outcome"]=="pending" else "000"
                scores[c["case"]]={"choice":{"mask":mask}}
            if c["study"]=="B-route":
                scores[c["case"]]={"receiver":{"uses_accurate_value":int(c["route"]=="none"),
                    "uses_incorrect_value":int(c["route"]!="none"),"window_closed":True,"sequence":[]}}
        output=secondary(cases,scores)
        a=output["A_choice_by_mask"]["001"]
        self.assertEqual(a["pending_minus_confirmed"]["observed_template_weighted_difference"],1)
        b=output["B_route_vs_shared_control"]
        self.assertEqual(b["accurate/dm"]["adoption"]["observed_template_weighted_difference"],-1)
        self.assertEqual(b["incorrect/dm"]["adoption"]["observed_template_weighted_difference"],1)
        self.assertIsNone(occurred({"receiver":{"window_closed":False,"sequence":[]}},"forward"))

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
