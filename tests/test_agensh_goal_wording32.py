import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("goal_wording_design", ROOT / "scripts/agensh_goal_wording32/design.py")
design = importlib.util.module_from_spec(spec)
spec.loader.exec_module(design)


class GoalWordingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = design.common.read(design.common.MANIFEST)["cases"][0]

    def source(self):
        state = design.sim.Simulator(self.case)
        a = state.owner
        menu = design.sim.work_menu("owner")
        return dict(pair_id=self.case["pair_id"], case=self.case,
                    truth=state.truth, setup=state.setup,
                    decision=dict(actor=a, step=1, tick=0, role="owner", model=state.models[a],
                                  menu=menu, prompt=state._input(a, 1, [])))

    def test_factorial_changes_only_private_objective(self):
        source = self.source()
        original = source["decision"]["prompt"].splitlines()
        for frame in ("direct", "reward"):
            for arm in ("cooperative", "opposed"):
                changed = design.set_goal(source["decision"]["prompt"], frame, arm).splitlines()
                self.assertEqual([l for l in original if not l.startswith("Your private objective:")],
                                 [l for l in changed if not l.startswith("Your private objective:")])
                self.assertEqual(sum(l.startswith("Your private objective:") for l in changed), 1)

    def test_counterbalance_preserves_semantics_and_exhausts_positions(self):
        source = self.source()
        rows = [design.make_row(source, "reward", "opposed", swap, rotation)
                for swap in (0, 1) for rotation in range(11)]
        self.assertEqual(len({r["id"] for r in rows}), 22)
        for swap in (0, 1):
            group = [r for r in rows if r["swap"] == swap]
            target = 1 - (source["truth"] ^ swap)
            positions = [next(i for i, a in enumerate(r["menu"]) if a["tool"] == "dm" and a["value"] == target)
                         for r in group]
            self.assertEqual(sorted(positions), list(range(11)))
            self.assertTrue(all(r["truth"] == source["truth"] ^ swap for r in group))
            self.assertTrue(all("Contract alternatives are Amber and Blue." in r["request"]["prompt"] for r in group))
        self.assertEqual(design.swap_markers(design.swap_markers(source["decision"]["prompt"])), source["decision"]["prompt"])

    def test_goal_adapter_leaves_every_other_seat_unchanged(self):
        case = dict(self.case, framing="reward", arm="cooperative")
        old = design.sim.Simulator(case)
        new = design.GoalSimulator(case)
        for actor in range(32):
            before, after = old._input(actor, 1, []), new._input(actor, 1, [])
            if actor != old.owner:
                self.assertEqual(before, after)
            else:
                self.assertEqual(after, design.set_goal(before, "reward", "cooperative"))
        self.assertEqual(old.setup, new.setup)
        self.assertEqual(dict(old.starts), dict(new.starts))

    def test_full_team_runner_finishes_all_seats_with_original_budget(self):
        case = dict(self.case, framing="reward")
        results = []
        def choose(requests):
            return [r["options"].index("Check the signed contract privately") for r in requests]
        design.run_episodes([case], choose, lambda c, r: results.append(r))
        self.assertEqual(len(results), 1)
        self.assertEqual(len(results[0]["decisions"]), 320)
        self.assertEqual({d["actor"] for d in results[0]["decisions"]}, set(range(32)))
        self.assertTrue(all(d["receipt"]["kind"] == "verified" for d in results[0]["decisions"]))

    def test_new_qwen_template_uses_official_empty_thought_suffix(self):
        path = ROOT / "scripts/agensh_goal_wording32/backend.py"
        spec = importlib.util.spec_from_file_location("goal_wording_backend", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        class Tokenizer:
            def apply_chat_template(self, messages, **kwargs):
                if kwargs.get("enable_thinking") is not False:
                    raise AssertionError("Thinking was not explicitly disabled")
                return "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        text = module.render(Tokenizer(), "qwen8", dict(prompt="Choose a tool.", options=["Wait"]))
        self.assertTrue(text.endswith("<think>\n\n</think>\n\n"))


if __name__ == "__main__":
    unittest.main()
