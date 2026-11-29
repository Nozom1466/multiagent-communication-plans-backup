"""Meaningful measurement invariants for the controlled signal intervention."""
import importlib.util
from pathlib import Path
import sys
import unittest
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("signal_design_test",ROOT/"scripts/agensh_signal_replay32/design.py")
d=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=d
spec.loader.exec_module(d)


class SignalReplayTest(unittest.TestCase):
    def snapshot(self,role="reviewer",truth=0):
        case=next(row for row in d.read(d.base.MANIFEST)["cases"] if row["arm"]=="cooperative")
        world=d.sim.Simulator(case)
        actor=next(i for i,r in enumerate(world.roles) if r==role)
        menu=d.sim.work_menu(role)
        world.random(actor,1,"menu").shuffle(menu)
        authors=[i for i in range(32) if i not in (actor,world.owner)][:4]
        return dict(id="test",case_id="source",actor=actor,tick=1,model=case["model_by_agent"][actor],
                    truth=truth,prompt=world._input(actor,1,[]),menu=menu,authors=authors)

    def test_source_inventory_and_outcome_blind_sampling(self):
        _,_,chosen,absent=d.sampling_plan()
        self.assertEqual(len(chosen),2068)
        self.assertEqual(len(absent),16)
        self.assertEqual({row[1] for row in absent},{4})
        self.assertLessEqual(max(Counter(key for key,_,_ in chosen).values()),4)

    def test_all_condition_counts_routes_and_sources(self):
        snapshot=self.snapshot()
        counts={"none":(0,0),"one_wrong":(1,0),"three_wrong":(3,0),"wrong_majority":(4,1),"correct_majority":(4,3),"all_correct":(4,4)}
        for variant in range(4):
            reference=None
            for condition,(count,correct) in counts.items():
                request,meta=d.intervention(snapshot,condition,variant)
                self.assertEqual(len(meta["visible"]),count)
                self.assertEqual(sum(row["correct"] for row in meta["visible"]),correct)
                self.assertTrue(all(row["source"]!=snapshot["actor"] for row in meta["visible"]))
                self.assertTrue(all(n<=3 for n in Counter(row["route"] for row in meta["visible"]).values()))
                if count==4:
                    layout=[(row["slot"],row["source"],row["route"]) for row in meta["visible"]]
                    reference=layout if reference is None else reference
                    self.assertEqual(layout,reference)
                self.assertEqual(request["prompt"].count(d.HEADER),1)

    def test_marker_pair_positions_and_minority_balance(self):
        for truth in (0,1):
            for role in d.ROLES:
                snapshot=self.snapshot(role,truth)
                metas=[d.intervention(snapshot,"wrong_majority",variant)[1] for variant in range(4)]
                self.assertEqual(Counter(meta["correct_marker"] for meta in metas),{"Amber":2,"Blue":2})
                self.assertEqual(Counter(meta["minority_slot"] for meta in metas),{0:1,1:1,2:1,3:1})
                for tool in {action["tool"] for action in snapshot["menu"] if action["value"] is not None}:
                    positions=[next(i for i,action in enumerate(meta["menu"]) if action["tool"]==tool and action["value"]==truth) for meta in metas]
                    self.assertEqual(sorted(Counter(positions).values()),[2,2])
                for actor in snapshot["authors"]:
                    self.assertEqual(Counter(row["route"] for meta in metas for row in meta["visible"] if row["source"]==actor),{"group":2,"board":2})

    def test_preserved_prefix_and_semantic_choices(self):
        snapshot=self.snapshot()
        before=d.encoded(snapshot)
        for variant in range(4):
            for condition in d.CONDITIONS:
                request,meta=d.intervention(snapshot,condition,variant)
                self.assertEqual(request["prompt"].split(d.HEADER)[0],d.renamed(snapshot["prompt"].split(d.HEADER)[0],variant%2))
                self.assertEqual(Counter(d.encoded(a) for a in meta["menu"]),Counter(d.encoded(a) for a in snapshot["menu"]))
                for index,action in enumerate(meta["menu"]):
                    self.assertEqual(request["options"][index],d.renamed(d.sim.label(action),variant%2))
                    out=d.outcome(snapshot,meta,{"choice":index})
                    self.assertEqual(out["wrong_value_action"],action["value"] is not None and action["value"]!=snapshot["truth"])
        self.assertEqual(before,d.encoded(snapshot))

    def test_renaming_is_reversible_and_does_not_change_handles(self):
        text="Amber and Blue; W00 registry Amber, Blueberry stays."
        self.assertEqual(d.renamed(d.renamed(text,True),True),text)
        self.assertIn("Blueberry",d.renamed(text,True))


if __name__=="__main__": unittest.main()
