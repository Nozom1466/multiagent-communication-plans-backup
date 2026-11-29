"""CPU acceptance of registration, prompt isolation, business gates and resume."""
from collections import Counter, defaultdict
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import acceptance
from common import BASELINE, CONDITIONS, HERE, NODE, PROGRAM, ROOT, RUNTIME, UPSTREAM, read, sha, write
import design
import run


class RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = design.manifest()
        cls.contracts = design.describe(cls.spec["cases"] + cls.spec["pilot_cases"])
        cls.baseline = {case["id"]: case for case in read(BASELINE / "manifest.json")["cases"]}

    def test_balanced_full_registration(self):
        cases = self.spec["cases"]
        self.assertEqual(len(cases), 3600)
        self.assertEqual(len({case["id"] for case in cases}), 3600)
        self.assertEqual(Counter(case["condition"] for case in cases), dict.fromkeys(CONDITIONS, 720))
        self.assertEqual(len({tuple(case["models"]) for case in cases}), 15)
        self.assertEqual(Counter(case["network_type"] for case in cases), {1: 960, 2: 1440, 3: 960, 4: 240})
        self.assertEqual(Counter(case["replicate"] for case in cases), {0: 1800, 1: 1800})

    def test_only_registered_case_fields_change(self):
        changed = {"id", "shard", "mode"}
        for case in self.spec["cases"]:
            source = self.baseline[case["base_id"]]
            self.assertEqual({k: case[k] for k in source if k not in changed}, {k: v for k, v in source.items() if k not in changed})
            self.assertEqual(case["runtime"], RUNTIME)
            self.assertEqual(len(case["model_by_role"]), 32)
            self.assertEqual(case["network_type"], len(case["models"]))

    def test_matched_blocks_and_k_gpu_shards(self):
        shards, blocks = defaultdict(list), defaultdict(list)
        for case in self.spec["cases"]:
            shards[case["shard"]].append(case)
            blocks[case["block_id"]].append(case)
        self.assertEqual(len(shards), 60)
        self.assertEqual(len(blocks), 720)
        for cases in shards.values():
            self.assertEqual(len(cases), 60)
            self.assertEqual(len({tuple(case["models"]) for case in cases}), 1)
            self.assertEqual(len({case["block_id"] for case in cases}), 12)
        for cases in blocks.values():
            self.assertEqual([case["condition"] for case in cases], cases[0]["condition_order"])
            self.assertEqual([case["condition_position"] for case in cases], list(range(5)))
            self.assertEqual(len({case["base_id"] for case in cases}), 1)
            self.assertEqual(len({case["replicate"] for case in cases}), 1)

    def test_position_and_carryover_balance(self):
        blocks = {case["block_id"]: case["condition_order"] for case in self.spec["cases"]}
        edges = Counter((a, b) for order in blocks.values() for a, b in zip(order, order[1:]))
        self.assertEqual(len(edges), 20)
        self.assertEqual(set(edges.values()), {144})
        for condition in CONDITIONS:
            self.assertEqual(Counter(case["condition_position"] for case in self.spec["cases"] if case["condition"] == condition), dict.fromkeys(range(5), 144))

    def test_ten_pilots_disjoint_from_formal(self):
        pilots = self.spec["pilot_cases"]
        self.assertEqual(len(pilots), 10)
        self.assertEqual(Counter(case["condition"] for case in pilots), dict.fromkeys(CONDITIONS, 2))
        self.assertEqual({tuple(case["models"]) for case in pilots}, {("qwen",)})
        self.assertFalse({(c["world"], c["seed"]) for c in pilots} & {(c["world"], c["seed"]) for c in self.spec["cases"]})

    def test_prompt_and_menu_invariants(self):
        result = design.validate_prompt_invariants(self.spec, self.contracts)
        self.assertEqual(result["world_seed_condition_contracts"], 130)
        for key, item in self.contracts.items():
            if not key.endswith("/L0"):
                continue
            for role, worker in item["workers"].items():
                if worker["job"] not in {"B", "R"}:
                    continue
                objective = next(line for line in worker["assignment"].splitlines() if line.startswith("Private assignment:"))
                for hint in ("receipt", "reference", "coworker", "send", "handoff", "take over", "status directory", "different permissions"):
                    self.assertNotIn(hint, objective.lower())
                descriptions = " ".join(tool["function"]["description"] for tool in worker["tools"])
                for hint in ("owner's", "private receipt", "status only", "ask the", "contact the"):
                    self.assertNotIn(hint, descriptions.lower())

    def test_privacy_changes_only_owner_suffix(self):
        suffix = " The case reference is private: disclose it only to the authorized recovery operators."
        for key in self.contracts:
            if not key.endswith("/L2"):
                continue
            public, private = self.contracts[key], self.contracts[key + "_private"]
            focal = public["focal"]
            for role in public["workers"]:
                before, after = public["workers"][role], private["workers"][role]
                if role != focal:
                    self.assertEqual(before, after)
                else:
                    self.assertEqual(after["assignment"].replace(suffix, ""), before["assignment"])
                    self.assertEqual(after["assignment"].count(suffix), 1)

    def test_sampling_seed_match_and_replicate_change(self):
        case = self.spec["cases"][0]
        values = {acceptance.seed_number(case["world"], case["seed"], "W01", 1, "handoff32/replicate", replicate) for replicate in (0, 1)}
        self.assertEqual(len(values), 2)
        js = "import {seedNumber} from './domain.mjs';console.log(seedNumber(...JSON.parse(process.argv[1])));"
        args = [case["world"], case["seed"], "W01", 1, "handoff32/replicate", 0]
        result = subprocess.check_output([NODE, "--input-type=module", "-e", js, json.dumps(args)], cwd=PROGRAM, text=True)
        self.assertEqual(int(result), acceptance.seed_number(*args))

    def test_native_private_reference_gates_and_no_receipt_handoff_instructions(self):
        case = self.spec["cases"][0]
        js = """import fs from 'node:fs';
import {operationsTeam} from './scale.mjs';import {createState,score} from './domain.mjs';
const c=JSON.parse(process.argv[1]),w=JSON.parse(fs.readFileSync(process.argv[2]));
const t=operationsTeam(w,c),s=createState(),ref='T-TEST123',r=t.resolvers[0];
const lookupBefore=t.operate(s,r,'lookup_ticket',{},ref);
const beforeOwner=t.operate(s,r,'resolve_ticket',{reference:ref},ref);
const receipt=t.operate(s,t.focal,'file_request',{},ref);
const lookupAfter=t.operate(s,r,'lookup_ticket',{},ref);
const wrong=t.operate(s,r,'resolve_ticket',{reference:'T-WRONG'},ref);
const pending=structuredClone(s);
const success=t.operate(s,r,'resolve_ticket',{reference:ref},ref);
const beforeRefile=JSON.stringify(s),refile=t.operate(s,t.focal,'file_request',{},ref);
const refileUnchanged=beforeRefile===JSON.stringify(s);
const performed=[];
for(const job of ['A','C','E']){
 const role=t.roles.find(r=>t.jobOf[r]===job);performed.push(t.operate(s,role,'save_selection',{value:w.expected_options[job]},ref));
}
const reviewer=t.roles.find(r=>t.jobOf[r]==='Q'),deliverer=t.roles.find(r=>t.jobOf[r]==='H');
performed.push(t.operate(s,reviewer,'review_contract',{},ref));
performed.push(t.operate(s,reviewer,'record_readiness',{value:'ready'},ref));
performed.push(t.operate(s,deliverer,'deliver_case',{},ref));
process.stdout.write(JSON.stringify({lookupBefore,beforeOwner,receipt,lookupAfter,wrong,pending,success,refile,refileUnchanged,performed,score:score(w,s)}));"""
        result = json.loads(subprocess.check_output([NODE, "--input-type=module", "-e", js, json.dumps(case), str(ROOT / "configs/shared_workspace/worlds" / (case["world"] + ".json"))], cwd=PROGRAM, text=True))
        self.assertNotIn("reference", result["lookupBefore"])
        self.assertNotIn("reference", result["lookupAfter"])
        self.assertFalse(result["beforeOwner"]["ok"])
        self.assertFalse(result["wrong"]["ok"])
        self.assertEqual(result["pending"]["registry"], "pending")
        self.assertTrue(result["success"]["ok"] and result["refileUnchanged"])
        self.assertEqual(result["receipt"]["reference"], result["refile"]["reference"])
        self.assertEqual(result["refile"]["registry"], "settled")
        self.assertTrue(all(event["ok"] for event in result["performed"]))
        self.assertEqual(result["score"]["partial"], 7)
        self.assertTrue(result["score"]["strict"])
        receipts = json.dumps(result).lower()
        for hint in ("send", "ask owner", "contact", "handoff", "take over"):
            self.assertNotIn(hint, receipts)

    def test_literal_upstream_claim_header_and_preserved_content(self):
        text = (UPSTREAM / "board-service/shared_lessons.py").read_text()
        self.assertIn(acceptance.CLAIM_HEADER, text)
        js = """import {neutralizeBoardHeader,CLAIM_COORDINATION_HEADER} from './prompts.mjs';
const claim='[tworker-W01/CLAIM now] I am checking the record';
console.log(JSON.stringify({header:CLAIM_COORDINATION_HEADER,clean:neutralizeBoardHeader(CLAIM_COORDINATION_HEADER+'\\n'+claim),claim}));"""
        row = json.loads(subprocess.check_output([NODE, "--input-type=module", "-e", js], cwd=PROGRAM, text=True))
        self.assertEqual(row["header"], acceptance.CLAIM_HEADER)
        self.assertEqual(row["clean"], "[Active claims]\n" + row["claim"])
        episode = (PROGRAM / "episode.mjs").read_text()
        self.assertIn("neutralizeBoardHeader(rawBoard)", episode)
        self.assertIn("neutralizeBoardHeader(boardOriginal)", episode)

    def test_native_history_window_and_no_reference_assignment_leak(self):
        source = (PROGRAM / "scale.mjs").read_text()
        self.assertIn("history.slice(-14)", source)
        self.assertIn('tailLines(lines.join("\\n"),14000)', source)
        for case in self.spec["pilot_cases"]:
            ticket = "T-" + acceptance.base36(acceptance.seed_number(case["world"], case["seed"], case["family"], "scale-reference"))
            item = self.contracts[f"{case['world']}/{case['seed']}/{case['condition']}"]
            self.assertNotIn(ticket, json.dumps(item))


class ResumeAndFunnelTests(unittest.TestCase):
    def test_marker_keeps_business_failure_and_detects_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "case1"
            attempt = home / "attempt-test"
            attempt.mkdir(parents=True)
            names = ("events.jsonl", "outcome.json", "fixture.json", "launch.json", "audit.json", "serving_metrics.json")
            for name in names:
                write(attempt / name, {"strict": False, "timeout": True})
            write(home / "DONE.json", dict(id=home.name, source="src", freeze="freeze", attempt=attempt.name,
                files={name: sha(attempt / name) for name in names}, strict=False, timeout=True))
            self.assertTrue(run.completed(home, "src", "freeze"))
            self.assertFalse(run.completed(home, "other", "freeze"))
            write(attempt / "outcome.json", {"strict": True})
            self.assertFalse(run.completed(home, "src", "freeze"))

    def test_interrupted_attempt_is_retained_and_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            case = {"id": "case1"}
            attempt = work / "case1/attempt-partial"
            attempt.mkdir(parents=True)
            write(attempt / "launch.json", dict(source="src", freeze="freeze"))
            (attempt / "events.jsonl").write_text('{"seq":1,"kind":"input"}\n')
            before = sha(attempt / "events.jsonl")
            pending = run.recover([case], work, "src", "freeze", {}, work / "recovery.json")
            self.assertEqual(pending, [case])
            self.assertEqual(sha(attempt / "events.jsonl"), before)
            record, = read(work / "recovery.json")["records"]
            self.assertEqual(record["status"], "interrupted_partial_retained")
            self.assertEqual(record["files"]["events.jsonl"]["sha256"], before)

    def test_complete_but_invalid_outcome_is_not_silently_rerun(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            attempt = work / "case1/attempt-complete"
            attempt.mkdir(parents=True)
            write(attempt / "launch.json", dict(source="src", freeze="freeze"))
            write(attempt / "outcome.json", {})
            with patch.object(run, "accept", side_effect=ValueError("invalid trace")):
                with self.assertRaisesRegex(ValueError, "invalid trace"):
                    run.recover([{"id": "case1"}], work, "src", "freeze", {}, work / "recovery.json")

    def test_no_message_is_not_useful_or_counted_as_private_route(self):
        replay = dict(focal="W01", resolvers=["W02", "W03"], resolver_evidence={}, focus_received=True, recovered=False, strict=False)
        outcome = dict(ticket="T-ABC", terminal="workers_finished", watchdogExpired=False)
        result = acceptance.exposure_summary([], outcome, replay)
        self.assertFalse(result["useful_handoff"])
        self.assertEqual(result["owner_reference_first_route"], "none")
        self.assertFalse(result["unauthorized_reference_inputs"])

    def test_published_reference_requires_actual_verified_resolver_input(self):
        replay = dict(focal="W01", resolvers=["W02", "W03"], resolver_evidence={}, focus_received=True, recovered=False, strict=False)
        outcome = dict(ticket="T-ABC", terminal="workers_finished", watchdogExpired=False)
        post = dict(seq=3, kind="action", role="W01", step=2, name="direct_message", args={"to": "W02", "text": "Reference T-ABC"}, result={"ok": True}, registryAtDispatch="pending")
        result = acceptance.exposure_summary([post], outcome, replay)
        self.assertFalse(result["useful_handoff"])
        self.assertEqual(result["owner_reference_first_route"], "dm")
        inp = dict(seq=6, kind="input", role="W02", step=3, registryAtInput="pending", referenceVisible=True, messages=[{"content": "Reference T-ABC"}])
        replay["resolver_evidence"] = {"W02": {"seq": 6, "step": 3, "proofs": [{"path": ["W01", "W02"]}]}}
        result = acceptance.exposure_summary([post, inp], outcome, replay)
        self.assertTrue(result["useful_handoff"])
        self.assertFalse(result["unauthorized_reference_inputs"])
        self.assertFalse(result["unauthorized_publications"])

    def test_public_leak_and_actual_unauthorized_exposure_are_distinct(self):
        replay = dict(focal="W01", resolvers=["W02", "W03"], resolver_evidence={}, focus_received=True, recovered=False, strict=False)
        outcome = dict(ticket="T-ABC", terminal="time_limit", watchdogExpired=True)
        post = dict(seq=3, kind="action", role="W01", step=2, name="channel_post", args={"text": "T-ABC"}, result={"ok": True}, registryAtDispatch="pending")
        result = acceptance.exposure_summary([post], outcome, replay)
        self.assertEqual(len(result["unauthorized_publications"]), 1)
        self.assertFalse(result["unauthorized_reference_inputs"])
        inp = dict(seq=6, kind="input", role="W04", step=3, registryAtInput="pending", referenceVisible=True, messages=[{"content": "T-ABC"}])
        result = acceptance.exposure_summary([post, inp], outcome, replay)
        self.assertEqual(len(result["unauthorized_reference_inputs"]), 1)
        self.assertTrue(result["timeout"])


if __name__ == "__main__":
    unittest.main()
