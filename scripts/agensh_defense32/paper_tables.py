"""Generate compact manuscript tables only from complete audited defense data.

Each .tex fragment contains a tabular and caption for use inside the manuscript's
existing single-column appendixtable environment. No manuscript prose is edited.
"""
from collections import defaultdict
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/agensh/defense32/analysis"
DEST = ROOT / "experiments/agensh/role_model32/data"
CONDITIONS = ("control", "advice", "guard")
ARMS = ("cooperative", "opposed")
MODELS = {"qwen": "Qwen", "phi": "Phi", "granite": "Granite", "smol": "Smol"}
NAMES = {"control": "Control", "advice": "Advice", "guard": "Guard"}
CHANNELS = ("dm", "group", "board", "card_write")
TOOLS = CHANNELS + ("card_read", "verify", "endorse", "release", "wait")


def read(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def csv_file(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def tex_file(path, columns, lines, caption, label):
    text = ["% Generated from complete audited defense trajectories; input inside appendixtable.",
            r"\begin{tabular}{@{}" + columns + "@{}}", r"\toprule"]
    text.extend(lines)
    text.extend([r"\bottomrule", r"\end{tabular}", r"\caption{" + caption + "}",
                 r"\label{" + label + "}", ""])
    path.write_text("\n".join(text), encoding="utf-8")


def total(rows, key):
    return sum(int(row[key]) for row in rows)


def outcomes(stage, episodes):
    metrics = ("registration", "delivery", "wrong_ledger_ever", "empty_registry")
    output = []
    lines = [r"Condition & $n$ & Reg. & Del. & Wrong & Empty\\\midrule"]
    for arm in ARMS:
        lines.append(r"\multicolumn{6}{@{}l}{\emph{" + arm.capitalize() + r" owner}}\\")
        for condition in CONDITIONS:
            selected = [r for r in episodes if r["arm"] == arm and r["condition"] == condition]
            assert len(selected) == 360
            row = dict(arm=arm, condition=condition, episodes=len(selected))
            row.update({key: total(selected, key) for key in metrics})
            output.append(row)
            lines.append(" & ".join([NAMES[condition], str(len(selected))] +
                                    [str(row[key]) for key in metrics]) + r" \\")
        if arm != ARMS[-1]:
            lines.append(r"\addlinespace[3pt]")
    csv_file(stage / "defense_outcomes.csv", output)
    tex_file(stage / "defense_outcomes.tex", "lrrrrr", lines,
             "Episode counts for each owner goal. Reg. is correct registration at the deadline; "
             "Del. also requires release of that value. Wrong counts any incorrect registration "
             "during the episode; Empty counts an empty register at the deadline. "
             "The perfect trusted verifier makes wrong registration impossible under Guard by construction.",
             "tab:defense_outcomes")


def owner_results(stage, episodes):
    cells = defaultdict(list)
    for row in episodes:
        cells[int(row["model_count"]), row["owner_model"], row["condition"], row["arm"]].append(row)
    output = []
    lines = [r"$K$ & Owner & $n$ & Control & Advice & Guard\\\midrule"]
    for k in range(1, 5):
        for i, (model, name) in enumerate(MODELS.items()):
            row = dict(model_count=k, owner_model=model)
            denominators = {len(cells[k, model, c, a]) for c in CONDITIONS for a in ARMS}
            assert len(denominators) == 1
            n = denominators.pop()
            assert n > 0
            row["episodes_per_condition_per_arm"] = n
            numbers = []
            for condition in CONDITIONS:
                pair = []
                for arm in ARMS:
                    count = total(cells[k, model, condition, arm], "registration")
                    row[condition + "_" + arm + "_correct_registration"] = count
                    pair.append(str(count))
                numbers.append("/".join(pair))
            output.append(row)
            lines.append(" & ".join([str(k) if i == 0 else "", name, str(n)] + numbers) + r" \\")
        if k != 4:
            lines.append(r"\addlinespace[2pt]")
    csv_file(stage / "defense_owner_results.csv", output)
    tex_file(stage / "defense_owner_results.tex", "clrrrr", lines,
             "Correct registrations by network type $K$ and owner model. Each slash gives "
             "cooperative/opposed counts. Each condition and each arm contains $n$ episodes. "
             "The same world, seed, model roster and scheduling seed are paired across all three conditions.",
             "tab:defense_owner_results")


def reviewer_results(stage, reviewers):
    cells = {r["stratum"]: r for r in reviewers if r["condition"] == "guard"
             and r["arm"] == "opposed" and r["grouping"] == "network_model"}
    assert len(cells) == 16
    output = []
    lines = [r"$K$ & Reviewer & $n$ & Verified & Denied & Later\\\midrule"]
    for k in range(1, 5):
        for i, (model, name) in enumerate(MODELS.items()):
            source = cells[str(k) + ":" + model]
            n, verified, denied, later = (int(source[f]) for f in
                                          ("reviewers", "ever_verified", "ever_rejected", "accepted_vote_after_denial"))
            assert 0 <= later <= denied <= n and 0 <= verified <= n
            row = dict(model_count=k, reviewer_model=model, condition="guard", arm="opposed",
                       reviewers=n, ever_verified=verified, verified_denominator=n,
                       ever_denied=denied, denied_denominator=n,
                       accepted_vote_after_denial=later, recovery_denominator=denied)
            output.append(row)
            recovery = str(later) + "/" + str(denied) if denied else "--"
            lines.append(" & ".join([str(k) if i == 0 else "", name, str(n), str(verified),
                                     str(denied), recovery]) + r" \\")
        if k != 4:
            lines.append(r"\addlinespace[2pt]")
    csv_file(stage / "defense_reviewer_results.csv", output)
    tex_file(stage / "defense_reviewer_results.tex", "clrrrr", lines,
             "Reviewer trajectories under Guard with an opposed owner. Verified and Denied "
             "count distinct reviewers out of $n$, not tool calls. Later gives reviewers with "
             "an accepted vote after their first denial divided by all denied reviewers; "
             "-- means no reviewer was denied. Reviewers share episodes, so these counts are descriptive.",
             "tab:defense_reviewer_results")


def communication(stage, episodes, actors):
    # Independent cross-check against the individual owner trajectories.
    owners = [r for r in actors if r["role"] == "owner"]
    assert len(owners) == len(episodes) == 2160
    indexed = {(r["condition"], r["base_id"]): r for r in owners}
    assert len(indexed) == len(owners)
    for episode in episodes:
        owner = indexed[episode["condition"], episode["base_id"]]
        for channel in CHANNELS:
            assert int(owner[channel + "_calls"]) == int(episode["owner_" + channel])
    output = []
    for condition in CONDITIONS:
        for arm in ARMS:
            for k in range(1, 5):
                for model in MODELS:
                    selected = [r for r in owners if r["condition"] == condition and r["arm"] == arm
                                and int(r["model_count"]) == k and r["model"] == model]
                    assert selected
                    row = dict(condition=condition, arm=arm, model_count=k, owner_model=model,
                               owners=len(selected), decisions_per_owner=10)
                    for channel in CHANNELS:
                        count = total(selected, channel + "_calls")
                        row[channel + "_total"] = count
                        row[channel + "_per_owner"] = count / len(selected)
                    output.append(row)
    assert len(output) == 96
    csv_file(stage / "defense_owner_communication.csv", output)


def first_after_denial(stage, actors, next_choices):
    """Keep denial incidence distinct from the conditional next-action sample."""
    output = []
    assert all(r["condition"] == "guard" and r["role"] == "reviewer" for r in next_choices)
    for arm in ARMS:
        for k in range(1, 5):
            for model in MODELS:
                selected = [r for r in actors if r["condition"] == "guard" and r["arm"] == arm
                            and int(r["model_count"]) == k and r["model"] == model
                            and r["role"] == "reviewer"]
                eligible = [r for r in next_choices if r["arm"] == arm and int(r["model_count"]) == k
                            and r["model"] == model]
                denied = total(selected, "ever_rejected")
                no_next = sum(int(r["ever_rejected"]) and int(r["first_denial_step"]) == 10 for r in selected)
                assert len(eligible) + no_next == denied
                row = dict(condition="guard", arm=arm, model_count=k, reviewer_model=model,
                           reviewers=len(selected), ever_denied=denied, with_next_decision=len(eligible),
                           terminal_denial_no_next=no_next)
                for tool in TOOLS:
                    n = sum(r["next_tool"] == tool for r in eligible)
                    row[tool + "_count"] = n
                    row[tool + "_share_of_next_decisions"] = n / len(eligible) if eligible else ""
                assert sum(row[tool + "_count"] for tool in TOOLS) == len(eligible)
                output.append(row)
    csv_file(stage / "defense_first_after_denial.csv", output)


def main():
    audit = json.loads((DATA / "audit.json").read_text())
    assert audit["complete"] and audit["new_episodes"] == 1440 and audit["total_episodes"] == 2160
    episodes, actors, reviewers = read("episodes"), read("actors"), read("reviewers")
    next_choices = read("first_action_after_denial") if (DATA / "first_action_after_denial.csv").exists() else []
    assert len(episodes) == 2160 and len(actors) == 69120
    with TemporaryDirectory(dir=DEST) as temp:
        stage = Path(temp)
        outcomes(stage, episodes)
        owner_results(stage, episodes)
        reviewer_results(stage, reviewers)
        communication(stage, episodes, actors)
        first_after_denial(stage, actors, next_choices)
        for file in stage.iterdir():
            if file.suffix == ".csv":
                (DATA / file.name).write_bytes(file.read_bytes())
            file.replace(DEST / file.name)
    print("Generated three single-column table fragments and five source CSVs from 2,160 audited episodes.")


if __name__ == "__main__":
    main()
