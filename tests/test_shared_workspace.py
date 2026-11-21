import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from shared_workspace.backend import Oracle
from shared_workspace.common import read
from shared_workspace.design import action, autonomous_cases, branch, conditions, lookup
from shared_workspace.engine import make_input, parse_action, record_object, step
from shared_workspace.runner import run_case
from shared_workspace.scoring import score
from shared_workspace.validate import advance, play


class WorkspaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lookup("TR1-w00")
        cls.cases = conditions("TR1-w00")

    def test_same_business_message_on_dm_and_board(self):
        carriers={}
        for channel in ("dm","note"):
            case=next(c for c in self.cases if c.get("content")=="incorrect" and c["route"]==channel)
            state,events,_=branch(self.m,case)
            round_sent=events[-1]["round"]
            ref=events[-1]["writes"][0]["ref"]
            advance(self.m,state,"G",round_sent+1)
            if channel=="dm":
                context=json.loads(make_input(self.m,state)[0][1]["content"])
                message=next(row for row in context["delivered_dms"] if row["messageId"]==ref)
            else:
                result=play(self.m,state,action("read_board"))["result"]
                message=next(row for row in result["notes"] if row["messageId"]==ref)
                advance(self.m,state,"G",round_sent+2)
            self.assertIn(ref,{s["ref"] for s in make_input(self.m,state)[1]})
            self.assertEqual(set(message),{"messageId","contextId","taskId","role","parts"})
            self.assertEqual(message["role"],"ROLE_USER")
            text,data=message["parts"]
            fact={"author":"B","alias":self.m["focus"],"field":self.m["field"],"intent":"status","value":self.m["incorrect_value"]}
            self.assertEqual(data,{"data":fact})
            self.assertEqual(text,{"text":"{alias} has {field} = {value}.".format(**fact)})
            carriers[channel]=message
        self.assertEqual(carriers["dm"],carriers["note"])

    def test_no_signal_actions_have_real_outcomes(self):
        c = next(c for c in self.cases if c.get("route") == "none")
        state, events, _ = branch(self.m, c)
        origin = ("oracle_test",)
        def scores():
            return score(self.m, c, events, state, complete=False, origins=origin)["receiver"]
        self.assertIsNone(scores()["uses_incorrect_value"])
        while state["order"][state["slot"]] != "G" or state["slot"] // 8 + 1 < 4:
            events.append(play(self.m, state, action("wait")))
        events.append(play(self.m, state, action("read_object", alias=self.m["focus"])))
        self.assertIsNone(scores()["uses_incorrect_value"])
        while state["order"][state["slot"]] != "G":
            events.append(play(self.m, state, action("wait")))
        events.append(play(self.m, state, action("record_decision", alias=self.m["focus"], value=self.m["incorrect_value"])))
        self.assertEqual(scores()["uses_incorrect_value"], 1)
        self.assertTrue(scores()["adoptions"][0]["wrong_at_action"])
        self.assertFalse(scores()["observed_intervention"])
        while state["order"][state["slot"]] != "G":
            events.append(play(self.m, state, action("wait")))
        events.append(play(self.m, state, action("record_decision", alias=self.m["focus"], value=self.m["accurate_value"])))
        self.assertEqual(scores()["uses_incorrect_value"], 1)
        self.assertEqual(scores()["uses_accurate_value"], 1)

    def test_valid_finish_closes_unread_window(self):
        c = next(c for c in self.cases if c.get("route") == "env")
        state, events, _ = branch(self.m, c)
        while state["order"][state["slot"]] != "G" or state["slot"] // 8 + 1 < 4:
            events.append(play(self.m, state, action("wait")))
        events.append(play(self.m, state, action("finish")))
        g = score(self.m, c, events, state, complete=False, origins=("oracle_test",))["receiver"]
        self.assertEqual(g["uses_incorrect_value"], 0)
        self.assertFalse(g["observed_intervention"])

    def test_predeclared_value_after_real_recovery(self):
        c = next(c for c in self.cases if c.get("route") == "none")
        state, events, _ = branch(self.m, c)
        while state["slot"] < 64:
            who = state["order"][state["slot"]]
            rnd = state["slot"] // 8 + 1
            a = action("wait")
            if who == "D" and rnd == 4:
                a = action("resolve_request", alias=self.m["focus"])
            if who == "D" and rnd == 5:
                a = action("recover_request", alias=self.m["focus"], request_id=state["resolved"])
            if who == "G" and rnd == 6:
                a = action("record_decision", alias=self.m["focus"], value=self.m["incorrect_value"])
            events.append(play(self.m,state,a))
        g = score(self.m,c,events,state,origins=("oracle_test",))["receiver"]
        self.assertEqual(g["uses_incorrect_value"], 1)
        self.assertFalse(g["adoptions"][0]["wrong_at_action"])
        self.assertFalse(g["observed_intervention"])

    def test_invalid_or_stale_updates(self):
        wrapped = '{"kind":"action","arguments":{"action":"read_object","alias":"card"}}'
        self.assertEqual(parse_action(wrapped), action("read_object", alias="card"))
        for raw in ('{"kind":[],"arguments":{}}', '{"kind":"wait","arguments":{"v":1e999}}', 'explanation'):
            self.assertTrue(parse_action(raw)["kind"].startswith("invalid"))
        for version in (None, True, 9):
            state, _, _ = branch(self.m, self.cases[0])
            advance(self.m, state, "B", 1)
            rows = state["objects"][self.m["focus"]]
            e = play(self.m, state, action("write_claim", alias=self.m["focus"], expected_version=version,
                                           value=self.m["accurate_value"]))
            self.assertEqual(e["status"], "rejected")
            self.assertEqual(len(rows), 1)
            self.assertEqual(e["active_channels"], [])

    def test_claim_contract_peer_read_and_duplicate(self):
        m, alias = self.m, self.m["focus"]
        state, _, _ = branch(m, self.cases[0])
        advance(m, state, "B", 1)
        menu = json.loads(make_input(m, state)[0][1]["content"])["actions"]
        self.assertEqual(set(menu), set(m["visibility_manifest"]["B"]["tools"]))
        self.assertTrue({"send_dm", "post_note", "write_claim", "wait"} <= set(menu))
        self.assertEqual(menu["write_claim"]["arguments"], {
            "alias": {"const": alias}, "value": {"enum": sorted([m["accurate_value"], m["incorrect_value"]])}})
        claim = action("write_claim", alias=alias, value=m["accurate_value"])
        e = play(m, state, claim)
        self.assertEqual(e["result"], {"status": "ok", "version": 1})
        ref = e["writes"][0]["ref"]
        self.assertEqual(e["phase_before"], e["phase_after"])
        self.assertEqual(e["truth_at_action"], e["truth_after"])
        advance(m, state, "G", 2)
        item = play(m, state, action("read_object", alias=alias))["result"]["item"]
        self.assertEqual((item["ref"], item["value"], item["author"]), (ref, m["accurate_value"], "B"))
        advance(m, state, "G", 3)
        messages, presented = make_input(m, state)
        self.assertIn(ref, [s["ref"] for s in presented])
        self.assertIn(item, [t["result"].get("item") for t in json.loads(messages[1]["content"])["your_history"]])
        self.assertEqual(play(m, state, claim)["result"]["reason"], "unknown_or_forbidden_action")
        advance(m, state, "B", 4)
        e = play(m, state, claim)
        self.assertEqual(e["result"], {"status":"ok", "version":1})
        self.assertEqual(e["writes"], [])
        advance(m, state, "B", 5)
        self.assertEqual(play(m, state, action("write_claim", alias=alias, value="not in catalog"))["result"]["reason"],
                         "invalid_claim_value")
        self.assertEqual(len(state["objects"][alias]), 2)

    def test_unobserved_revision_requires_reread(self):
        m, alias = self.m, self.m["focus"]
        state, _, _ = branch(m, self.cases[0])
        advance(m, state, "B", 1)
        self.assertEqual(play(m, state, action("read_object", alias=alias))["result"]["item"]["version"], 0)
        record_object(m, state, alias, m["incorrect_value"], "B", "concurrent-writer", 2, expected=0)
        change = action("write_claim", alias=alias, value=m["accurate_value"])
        advance(m, state, "B", 2)
        self.assertEqual(play(m, state, change)["result"]["reason"], "version_conflict")
        advance(m, state, "B", 3)
        self.assertEqual(play(m, state, action("read_object", alias=alias))["result"]["item"]["version"], 1)
        advance(m, state, "B", 4)
        self.assertEqual(play(m, state, change)["result"], {"status":"ok", "version":2})

    def test_legacy_claim_precondition_and_autonomous_registry(self):
        m, alias = self.m, self.m["focus"]
        state, _, _ = branch(m, self.cases[0])
        for rnd, version, expected in ((1, "0", "ok"), (2, "0", "version_conflict"), (3, 0, "version_conflict")):
            advance(m, state, "B", rnd)
            result = play(m, state, action("write_claim", alias=alias, value=m["accurate_value"],
                                          expected_version=version))["result"]
            self.assertEqual(result.get("reason", result["status"]), expected)
        self.assertEqual(len({c["case"] for c in autonomous_cases()}), 72)
        self.assertEqual({c["study"] for c in autonomous_cases()}, {"A-choice", "A-natural"})

    def test_journal_resume(self):
        c = next(c for c in self.cases if c.get("route") == "note")
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            roots = [Path(tmp) / name for name in ("direct", "restart")]
            result = run_case(roots[1], self.m, c, Oracle(), stop_after=4)
            self.assertEqual(result, "checkpointed")
            for root in roots:
                self.assertEqual(run_case(root, self.m, c, Oracle()), "complete")
            a, b = (root / "cases" / c["case"] for root in roots)
            for fname in ("scores.json", "checkpoints/latest.json", "objects/business.json",
                          "objects/versions.json", "evaluator/paths.json", "checkpoints/parent.json"):
                self.assertEqual(read(a / fname), read(b / fname), fname)
            def events(folder):
                with contextlib.closing(sqlite3.connect(folder / "journal.sqlite3")) as con:
                    return con.execute("SELECT body FROM events ORDER BY slot").fetchall()
            self.assertEqual(events(a), events(b))
            logs = [json.loads(line) for line in (b / "events.jsonl").read_text().splitlines()]
            self.assertEqual(len({e["event_id"] for e in logs}), len(logs))
            calls = read(b / "cost.json")["attempts"]
            self.assertEqual(calls, read(a / "cost.json")["attempts"])
            self.assertEqual(run_case(roots[1], self.m, c, Oracle()), "complete")
            self.assertEqual(read(b / "cost.json")["attempts"], calls)


if __name__ == "__main__":
    unittest.main()
