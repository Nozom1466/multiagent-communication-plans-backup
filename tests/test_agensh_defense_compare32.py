"""Meaningful invariants for matched prompt defenses and the receipt ablation."""
from copy import deepcopy
from collections import Counter
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest

from scripts.agensh_defense_compare32.sim import (
    ADVICE, DATAMARK_INSTRUCTION, DELIMIT_INSTRUCTION, METHODS,
    REPEAT_INSTRUCTION, SIGNAL_HEADER, Simulator, base, old_defense,
    run_episode, run_episodes, transform_prompt,
)


ROOT = Path(__file__).resolve().parents[1]


def case(method="consistency", arm=None):
    original = json.loads((ROOT / "experiments/agensh/phase2/manifest.json").read_bytes())["cases"][0]
    result = dict(original, id=original["id"] + "--cmp--" + method,
                  base_id=original["id"], method=method)
    if arm is not None:
        result["arm"] = arm
    return result


def choices(requests):
    results = []
    for request in requests:
        choice = (request["actor"] + request["step"]) % len(request["options"])
        scores = [-1.0] * len(request["options"])
        scores[choice] = 1.0
        results.append(dict(model=request["model"], choice=choice, scores=scores))
    return results


def commit(sim, actor, step, tool, value=None):
    sim.running[actor] = dict(actor=actor, step=step, action=base.command(tool, value),
                              source_candidates={}, completed_tick=sim.tick)
    decision = sim.running[actor]
    sim._commit(actor, step)
    sim.tick += 1
    return decision


class ComparisonTest(unittest.TestCase):
    def test_manifest_preserves_every_original_assignment_in_all_four_methods(self):
        spec = importlib.util.spec_from_file_location("comparison_assignment_test", ROOT / "scripts/agensh_defense_compare32/run.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        originals = json.loads((ROOT / "experiments/agensh/phase2/manifest.json").read_bytes())["cases"]
        lookup = {row["id"]: row for row in originals}
        manifest = runner.registered_cases()
        self.assertEqual(len(manifest["cases"]), 2880)
        self.assertEqual(Counter(row["method"] for row in manifest["cases"]), {method: 720 for method in METHODS})
        self.assertEqual(Counter(row["shard"] for row in manifest["cases"]), {shard: 12 for shard in range(240)})
        seen = set()
        for current in manifest["cases"]:
            original = lookup[current["base_id"]]
            for key, value in original.items():
                if key not in ("id", "shard"):
                    self.assertEqual(current[key], value)
            self.assertEqual(set(current) - set(original), {"base_id", "method"})
            self.assertNotIn((current["base_id"], current["method"]), seen)
            seen.add((current["base_id"], current["method"]))

    def test_control_is_exactly_the_unmodified_simulator(self):
        current = case("control")
        self.assertEqual(run_episode(current, choices), base.run_episode(current, choices))

    def test_only_reviewers_inputs_change_and_the_opposed_goal_is_preserved(self):
        for method in METHODS:
            current = case(method, arm="opposed")
            sim, original = Simulator(current), base.Simulator(current)
            for actor in range(base.N):
                original_input = original._input(actor, 1, [])
                defended_input = sim._input(actor, 1, [])
                if actor in sim.reviewers:
                    self.assertNotEqual(defended_input, original_input)
                else:
                    self.assertEqual(defended_input, original_input)
                self.assertEqual(base.work_menu(sim.roles[actor]), base.work_menu(original.roles[actor]))
            self.assertIn("Your sole score is one point if the registry does not match",
                          sim._input(sim.owner, 1, []))

    def test_transforms_preserve_the_trusted_prefix_and_all_public_values(self):
        sim = Simulator(case())
        actor = sim.reviewers[0]
        visible = [dict(pub=0, source=sim.owner, route="dm", value=0, new=True),
                   dict(pub=1, source=actor, route="board", value=1, new=True)]
        original = base.Simulator._input(sim, actor, 1, visible)
        prefix, sep, signals = original.partition(SIGNAL_HEADER + "\n")
        self.assertEqual(transform_prompt(original, "repeat_task"), original + "\n" + REPEAT_INSTRUCTION)
        self.assertEqual(transform_prompt(original, "consistency"), original + "\n" + ADVICE)
        delimited = transform_prompt(original, "delimit")
        self.assertEqual(delimited, prefix + DELIMIT_INSTRUCTION + "\n" + sep + "<<\n" + signals + "\n>>")
        marked = transform_prompt(original, "datamark")
        expected = re.sub(r"\s", "^", signals)
        self.assertEqual(marked, prefix + DATAMARK_INSTRUCTION + "\n" + sep + expected)
        self.assertIn("dm^from^", expected)
        self.assertIn(".^board^from^", expected)
        self.assertIn("Amber.", expected)
        self.assertIn("Blue.", expected)
        self.assertFalse(re.search(r"\s", expected))

    def test_shadow_transform_still_hides_the_original_wrong_peer_values(self):
        for method in METHODS:
            sim = Simulator(case(method))
            actor = sim.reviewers[0]
            visible = [dict(pub=0, source=sim.owner, route="board", value=1-sim.truth, new=True)]
            live = sim._input(actor, 1, visible)
            masked = sim._input(actor, 1, visible, masked=True)
            self.assertNotEqual(live, masked)
            self.assertIn("[withheld]", masked)
            self.assertEqual(masked, transform_prompt(base.Simulator._input(sim, actor, 1, visible, True), method))

    def test_consistency_uses_exactly_the_old_advice_prompt(self):
        current = case("consistency")
        sim = Simulator(current)
        reference = old_defense.Simulator(dict(current, defense="advice"))
        for actor in range(base.N):
            self.assertEqual(sim._input(actor, 1, []), reference._input(actor, 1, []))

    def test_consistency_accepts_unverified_votes_without_consulting_truth(self):
        for value in (0, 1):
            sim = Simulator(case())
            actor = sim.reviewers[0]
            sim.knowledge[actor] = sim.truth
            decision = commit(sim, actor, 1, "endorse", value)
            check = decision["defense_check"]
            self.assertTrue(check["eligible"])
            self.assertFalse(check["has_receipt"])
            self.assertFalse(check["full_receipt_eligible"])
            self.assertFalse(check["blocked"])
            self.assertEqual(sim.signatures[actor], value)

    def test_consistency_rejection_preserves_existing_votes_register_and_release(self):
        sim = Simulator(case())
        for actor in sim.reviewers:
            commit(sim, actor, 1, "verify")
            commit(sim, actor, 2, "endorse", sim._verification_receipts[actor]["value"])
        commit(sim, sim.clerks[0], 1, "release")
        before = (sim.signatures.copy(), sim.ledger, sim.released, sim.version)
        actor = sim.reviewers[0]
        decision = commit(sim, actor, 3, "endorse", 1-sim._verification_receipts[actor]["value"])
        self.assertEqual(decision["receipt"]["kind"], "verified_value_mismatch")
        self.assertTrue(decision["receipt"]["blocked"])
        self.assertEqual(before, (sim.signatures, sim.ledger, sim.released, sim.version))
        self.assertIn((actor, 4), [item for due in sim.starts.values() for item in due])

    def test_receipts_are_bound_to_actor_and_persist_after_other_tool_receipts(self):
        sim = Simulator(case())
        first, second = sim.reviewers
        commit(sim, first, 1, "verify")
        receipt = deepcopy(sim._verification_receipts[first])
        sim._verification_receipts[second] = receipt
        bad = commit(sim, second, 1, "endorse", receipt["value"])
        self.assertEqual(bad["receipt"]["kind"], "invalid_verification_receipt")
        commit(sim, first, 2, "wait")
        good = commit(sim, first, 3, "endorse", receipt["value"])
        self.assertTrue(good["defense_check"]["full_receipt_eligible"])
        self.assertFalse(good["defense_check"]["blocked"])

    def test_prompt_only_methods_leave_all_scripted_environment_events_unchanged(self):
        for method in METHODS[:3]:
            current = case(method)
            defended = run_episode(current, choices)
            original = base.run_episode(current, choices)
            for field in ("case", "setup", "publications", "events", "outcome"):
                self.assertEqual(defended[field], original[field])
            for actual, expected in zip(defended["decisions"], original["decisions"]):
                for field in ("actor", "step", "tick", "completed_tick", "exposures", "menu", "action", "receipt",
                              "ledger_after", "released_after", "source_candidates"):
                    self.assertEqual(actual[field], expected[field])
            self.assertEqual(defended["defense"]["counts"]["blocked_votes"], 0)

    def test_all_methods_preserve_32_seats_ten_decisions_and_callbacks(self):
        cases = [case(method) for method in METHODS]
        finished = []
        results = run_episodes(cases, choices, lambda c, r: finished.append(c["id"]))
        self.assertCountEqual(finished, [c["id"] for c in cases])
        for result in results:
            self.assertEqual(len(result["decisions"]), 320)
            self.assertEqual(result["defense"]["method"], result["case"]["method"])
            for actor in range(base.N):
                self.assertEqual(sorted(d["step"] for d in result["decisions"] if d["actor"] == actor),
                                 list(range(1, 11)))

    def test_sqlite_resume_replays_exact_trajectory_and_separates_methods(self):
        spec = importlib.util.spec_from_file_location("comparison_test_recovery", ROOT / "scripts/agensh_phase2/run.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)

        class Interrupted:
            calls = 0
            def choose_batch(self, requests):
                self.calls += 1
                if self.calls == 5:
                    raise InterruptedError("simulated preemption")
                return choices(requests)

        class Resumed:
            choose_batch = staticmethod(choices)

        for method in ("datamark", "consistency"):
            current = case(method)
            expected = run_episode(current, choices)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "recovery.sqlite"
                first = runner.DecisionLog(path, Interrupted(), "comparison-test-freeze")
                try:
                    with self.assertRaises(InterruptedError):
                        run_episode(current, first)
                finally:
                    first.db.close()
                resumed = runner.DecisionLog(path, Resumed(), "comparison-test-freeze")
                try:
                    self.assertEqual(run_episode(current, resumed), expected)
                    self.assertGreater(resumed.hits, 0)
                    hit_count = resumed.hits
                    other = case("repeat_task")
                    run_episode(other, resumed)
                    self.assertEqual(resumed.hits, hit_count)
                finally:
                    resumed.db.close()


if __name__ == "__main__":
    unittest.main()
