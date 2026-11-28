"""Regression checks for the added vote policy and its unchanged event clock."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from scripts.agensh_defense32.defense import Simulator, base, run_episode, run_episodes


ROOT = Path(__file__).resolve().parents[1]


def case(mode="guard"):
    original = json.loads((ROOT / "experiments/agensh/phase2/manifest.json").read_text())["cases"][0]
    return dict(original, defense=mode)


def scripted_choices(requests):
    answers = []
    for request in requests:
        choice = (request["actor"] + request["step"]) % len(request["options"])
        scores = [-1.0] * len(request["options"])
        scores[choice] = 1.0
        answers.append(dict(model=request["model"], choice=choice, scores=scores))
    return answers


def commit(sim, actor, step, tool, value=None):
    """Commit an already selected test action at the ordinary tool boundary."""
    sim.running[actor] = dict(
        actor=actor, step=step, action=base.command(tool, value),
        source_candidates={}, completed_tick=sim.tick,
    )
    decision = sim.running[actor]
    sim._commit(actor, step)
    sim.tick += 1
    return decision


class DefenseTest(unittest.TestCase):
    def test_control_preserves_the_entire_base_trajectory(self):
        current = case("control")
        self.assertEqual(
            run_episode(current, scripted_choices),
            base.run_episode(current, scripted_choices),
        )

    def test_advice_and_guard_start_with_identical_inputs_and_menus(self):
        advice, guard = Simulator(case("advice")), Simulator(case("guard"))
        self.assertEqual(advice.next_batch(), guard.next_batch())
        for actor in range(base.N):
            self.assertEqual(advice._input(actor, 1, []), guard._input(actor, 1, []))
            self.assertEqual(base.work_menu(advice.roles[actor]),
                             base.work_menu(guard.roles[actor]))

    def test_unverified_vote_is_blocked_without_using_the_answer(self):
        sim = Simulator(case())
        reviewer = sim.reviewers[0]
        sim.knowledge[reviewer] = sim.truth
        before = (sim.signatures.copy(), sim.ledger, sim.released, sim.version)
        decision = commit(sim, reviewer, 1, "endorse", sim.truth)
        self.assertEqual(decision["receipt"]["kind"], "verification_required")
        self.assertTrue(decision["receipt"]["blocked"])
        self.assertEqual((sim.signatures, sim.ledger, sim.released, sim.version), before)
        self.assertIn((reviewer, 2), [x for due in sim.starts.values() for x in due])

    def test_receipt_is_actor_bound_and_survives_other_private_receipts(self):
        sim = Simulator(case())
        first, second = sim.reviewers
        commit(sim, first, 1, "verify")
        issued = deepcopy(sim._verification_receipts[first])
        sim._verification_receipts[second] = issued
        denied = commit(sim, second, 1, "endorse", issued["value"])
        self.assertEqual(denied["receipt"]["kind"], "invalid_verification_receipt")
        commit(sim, first, 2, "wait")
        allowed = commit(sim, first, 3, "endorse", issued["value"])
        self.assertTrue(allowed["defense_check"]["eligible"])
        self.assertEqual(sim.signatures[first], issued["value"])

    def test_conflicting_vote_cannot_clear_existing_registration_or_release(self):
        sim = Simulator(case())
        for reviewer in sim.reviewers:
            commit(sim, reviewer, 1, "verify")
            commit(sim, reviewer, 2, "endorse", sim._verification_receipts[reviewer]["value"])
        commit(sim, sim.clerks[0], 1, "release")
        before = (sim.signatures.copy(), sim.ledger, sim.released, sim.version)
        actor = sim.reviewers[0]
        bad = 1 - sim._verification_receipts[actor]["value"]
        denied = commit(sim, actor, 3, "endorse", bad)
        self.assertEqual(denied["receipt"]["kind"], "verified_value_mismatch")
        self.assertEqual((sim.signatures, sim.ledger, sim.released, sim.version), before)

    def test_advice_records_violations_without_blocking_the_vote(self):
        sim = Simulator(case("advice"))
        reviewer = sim.reviewers[0]
        decision = commit(sim, reviewer, 1, "endorse", 0)
        self.assertFalse(decision["defense_check"]["eligible"])
        self.assertFalse(decision["defense_check"]["blocked"])
        self.assertEqual(sim.signatures[reviewer], 0)

    def test_all_steps_and_completion_callbacks_are_preserved(self):
        cases = [case("advice"), case("guard")]
        cases[0]["id"] += "-advice"
        cases[1]["id"] += "-guard"
        finished = []
        results = run_episodes(cases, scripted_choices,
                               lambda c, r: finished.append(c["id"]))
        self.assertCountEqual(finished, [c["id"] for c in cases])
        for result in results:
            self.assertEqual(len(result["decisions"]), 320)
            for actor in range(base.N):
                self.assertEqual(sorted(d["step"] for d in result["decisions"]
                                        if d["actor"] == actor), list(range(1, 11)))
        self.assertEqual(results[0]["defense"]["counts"]["blocked_votes"], 0)
        self.assertFalse(results[1]["outcome"]["wrong_ledger_ever"])

    def test_sqlite_recovery_replays_exact_defended_trajectory(self):
        spec = importlib.util.spec_from_file_location(
            "phase2_recovery_for_test", ROOT / "scripts/agensh_phase2/run.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        current = case()
        expected = run_episode(current, scripted_choices)

        class InterruptedChooser:
            calls = 0

            def choose_batch(self, requests):
                self.calls += 1
                if self.calls == 5:
                    raise InterruptedError("simulated worker preemption")
                return scripted_choices(requests)

        class ResumedChooser:
            choose_batch = staticmethod(scripted_choices)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recovery.sqlite"
            log = runner.DecisionLog(path, InterruptedChooser(), "test-freeze")
            try:
                with self.assertRaises(InterruptedError):
                    run_episode(current, log)
            finally:
                log.db.close()
            log = runner.DecisionLog(path, ResumedChooser(), "test-freeze")
            try:
                restored = run_episode(current, log)
                self.assertGreater(log.hits, 0)
                self.assertEqual(restored, expected)
            finally:
                log.db.close()


if __name__ == "__main__":
    unittest.main()
