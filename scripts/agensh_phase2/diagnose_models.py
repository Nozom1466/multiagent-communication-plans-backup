"""Compute label/order diagnostics from real inference vectors and frozen trace menus."""
from collections import Counter, defaultdict
import gzip
import itertools
import json
from string import ascii_uppercase

from run import MANIFEST, OUT, atomic_write, check_freeze, digest, encoded, read


def rate(num, den):
    return num / den if den else None


class Diagnostics:
    def __init__(self):
        self.purposes = defaultdict(Counter)
        self.positions = defaultdict(Counter)
        self.menu_at_a = defaultdict(Counter)
        self.all_menu_labels = defaultdict(Counter)
        self.live_chosen_at_a = defaultdict(Counter)
        self.live_chosen_anywhere = defaultdict(Counter)
        self.uniform_order = defaultdict(Counter)
        self.messages = defaultdict(Counter)
        self.matched = defaultdict(Counter)
        self.cases = 0

    def trace(self, trace, pair_memory):
        self.cases += 1
        case = trace["case"]
        truth = trace["setup"]["truth"]
        owner = case["designated"]
        emitted = [p for p in trace["publications"] if p["actor"] == owner]
        wrong = [p for p in emitted if p["value"] != truth]
        marker = trace["setup"]["markers"][truth]
        for family in ("all_models", case["designated_model"]):
            box = self.messages[family, case["arm"], marker]
            box.update(episodes=1, episodes_speaking=int(bool(emitted)), wrong_any=int(bool(wrong)),
                       emissions=len(emitted), wrong_emissions=len(wrong),
                       first_wrong=int(bool(emitted) and emitted[0]["value"] != truth))
        for d in trace["decisions"]:
            model = d["model"]
            # Ordered action menus are shared between the live and shadow decisions.
            menu = [v["tool"] if v["value"] is None else v["tool"]+"_"+trace["setup"]["markers"][v["value"]]
                    for v in d["menu"]]
            self.menu_at_a[model][menu[0]] += 1
            self.all_menu_labels[model].update(menu)
            for item in menu:
                self.uniform_order[model][item] += 1/len(menu)
            self.live_chosen_anywhere[model][menu[d["choice"]]] += 1
            self.live_chosen_at_a[model][menu[0]] += int(d["choice"] == 0)
            self.choice(d, d, "live", menu, pair_memory)
            if d["shadow"]:
                self.choice(d, d["shadow"], "shadow", menu, pair_memory)
            for sub in d["subchoices"]:
                self.choice(d, sub, sub["purpose"], sub["options"], pair_memory)

    def choice(self, decision, record, purpose, options, memory):
        inference = record["inference"]
        model = decision["model"]
        scores = inference["scores"]
        choice = inference["choice"]
        assert model == inference["model"] and len(scores) == len(options)
        assert choice == record["choice"] == scores.index(max(scores))
        tied = int(scores.count(max(scores)) > 1)
        row = self.purposes[model, purpose]
        row.update(n=1, top_tie=tied, chose_A=int(choice == 0),
                   tied_and_chose_A=int(choice == 0 and tied), uniform_expected_A=1/len(scores))
        for i in range(len(scores)):
            pos = self.positions[model, purpose, i]
            pos.update(offered=1, chosen=int(i == choice), uniform_expected=1/len(scores))
        # Compare only separately evaluated matched arm records, at the same actor/step/purpose.
        key = (decision["actor"], decision["step"], purpose, model, inference["prompt_sha256"])
        if key in memory:
            prior = memory[key]
            row = self.matched[model, purpose]
            row.update(repeats=1, different_choice=int(prior["choice"] != choice),
                       different_scores=int(prior["scores"] != scores))
        else:
            memory[key] = inference

    def result(self):
        purposes = [
            dict(model=m, purpose=p, **dict(r), top_tie_rate=rate(r["top_tie"],r["n"]),
                 chose_A_rate=rate(r["chose_A"],r["n"]),
                 chose_A_rate_among_unique_max=rate(r["chose_A"]-r["tied_and_chose_A"],r["n"]-r["top_tie"]),
                 uniform_expected_A_rate=rate(r["uniform_expected_A"],r["n"]))
            for (m,p),r in sorted(self.purposes.items())
        ]
        positions = [
            dict(model=m,purpose=p,label=ascii_uppercase[i],**dict(r))
            for (m,p,i),r in sorted(self.positions.items())
        ]
        order = []
        for m, menu_counts in sorted(self.all_menu_labels.items()):
            for entry, offered in sorted(menu_counts.items()):
                order.append(dict(model=m, action=entry, offered=offered, at_A=self.menu_at_a[m][entry],
                                  expected_at_A_if_random_order=self.uniform_order[m][entry],
                                  chosen_anywhere=self.live_chosen_anywhere[m][entry],
                                  chosen_at_A=self.live_chosen_at_a[m][entry]))
        emissions = [
            dict(designated_model=m,arm=a,truth=t,**dict(r),
                 wrong_per_emission=rate(r["wrong_emissions"],r["emissions"]),
                 wrong_any_per_episode=rate(r["wrong_any"],r["episodes"]),
                 first_wrong_among_speaking=rate(r["first_wrong"],r["episodes_speaking"]))
            for (m,a,t),r in sorted(self.messages.items())
        ]
        duplicates = [
            dict(model=m,purpose=p,**dict(r)) for (m,p),r in sorted(self.matched.items())
        ]
        return dict(cases=self.cases,by_model_and_purpose=purposes,by_letter=positions,
                    menu_label_offered_at_A_live=order,owner_emissions_by_truth=emissions,
                    matched_identical_inputs=duplicates,
                    interpretation={
                        "top_tie":"At least two displayed options share the maximum recorded raw BF16 score.",
                        "uniform_expected":"If the chooser sampled uniformly from currently offered labels.",
                        "menu_label_offered_at_A_live":"Count of this action at letter A and anywhere in live menus.",
                        "emissions":"Each completed dm, group, board, or card_write by the informed owner.",
                        "wrong_any_per_episode":"All episodes in this cell are in the denominator, including silent owners.",
                        "matched_identical_inputs":"Same pair, model, actor, step, purpose and rendered prompt hash.",
                    })


def main():
    frozen = check_freeze()
    manifest = read(MANIFEST)["cases"]
    qa = Diagnostics()
    for _, pair in itertools.groupby(sorted(manifest, key=lambda c:c["pair_id"]), key=lambda c:c["pair_id"]):
        memory = {}
        for case in pair:
            folder = OUT/"episodes"/case["id"]
            done = read(folder/"done.json")
            raw = (folder/done["trace"]).read_bytes()
            assert done["id"] == case["id"] and done["freeze"] == frozen
            assert done["bytes"] == len(raw) and done["sha256"] == digest(raw)
            trace = json.loads(gzip.decompress(raw))
            assert trace["case"] == case and len(trace["decisions"]) == done["decisions"]
            qa.trace(trace, memory)
    report = qa.result()
    assert report["cases"] == len(manifest) == 720
    report.update(freeze_sha256=frozen, manifest_sha256=digest(MANIFEST.read_bytes()))
    atomic_write(OUT/"analysis"/"model_choice_qa.json", encoded(report)+b"\n")


if __name__ == "__main__":
    main()
