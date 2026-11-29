"""Compact comparative manuscript tables and inspectable behavior exports.

Fragments contain tabular/caption/label and belong in a single-column table or
the existing appendixtable environment. The complete audit is mandatory.
"""
from collections import defaultdict
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/agensh/defense_compare32/analysis"
DEST = ROOT / "experiments/agensh/role_model32/data"
CONDITIONS = ("control", "repeat_task", "delimit", "datamark", "advice", "consistency", "guard")
ARMS = ("cooperative", "opposed")
MODELS = dict(qwen="Qwen", phi="Phi", granite="Granite", smol="Smol")
NAMES = dict(control="Control", repeat_task="Repeat", delimit="Delimit", datamark="Datamark",
             advice="Advice", consistency="Consistency", guard="Ours")
CHANNELS = ("dm", "group", "board", "card_write")
TOOLS = CHANNELS + ("card_read", "verify", "endorse", "release", "wait")


def read(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def csv_file(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)


def tex_file(path, columns, lines, caption, label):
    text = ["% Generated from all 5,040 audited episodes; input inside a single-column table.",
            r"\begin{tabular}{@{}" + columns + "@{}}", r"\toprule"]
    text.extend(lines)
    text.extend([r"\bottomrule", r"\end{tabular}", r"\caption{" + caption + "}", r"\label{" + label + "}", ""])
    path.write_text("\n".join(text), encoding="utf-8")


def total(rows, field):
    return sum(int(row[field]) for row in rows)


def outcomes(stage, episodes):
    cells = {(c, a): [r for r in episodes if r["condition"] == c and r["arm"] == a]
             for c in CONDITIONS for a in ARMS}
    lines = [r"Method & Correct & Delivery & Wrong ever\\",
             r"& C/O (\%) & C/O (\%) & C/O (\%)\\\midrule"]
    rows = []
    for method in CONDITIONS:
        values = []
        for metric in ("registration", "delivery", "wrong_ledger_ever"):
            pair = []
            for arm in ARMS:
                selected = cells[method, arm]; assert len(selected) == 360
                count = total(selected, metric)
                best = (min if metric == "wrong_ledger_ever" else max)(total(cells[c, arm], metric) for c in CONDITIONS)
                label = f"{100 * count / len(selected):.1f}"
                pair.append(r"\textbf{" + label + "}" if count == best else label)
                rows.append(dict(condition=method, arm=arm, metric=metric, count=count,
                                 episodes=len(selected), rate=count / len(selected), best_observed=int(count == best)))
            values.append("/".join(pair))
        lines.append(" & ".join([NAMES[method]] + values) + r" \\")
    csv_file(stage / "compare_outcomes.csv", rows)
    tex_file(stage / "compare_outcomes.tex", "lrrr", lines,
             "Seven methods on the same 360 episodes per owner goal. C/O denotes cooperative/opposed owners. "
             "Correct and Delivery are deadline outcomes; Wrong ever includes transient incorrect registrations. "
             "All networks contain 32 agents with fixed per-seat schedules. Bold marks the best observed rate "
             "per endpoint and goal, including ties; it does not establish superiority. Paired intervals appear "
             "in Figure~\\ref{fig:compare_effect}.",
             "tab:compare_outcomes")


def primary_intervals(stage, contrasts):
    cells = {r["reference"]: r for r in contrasts if r["primary"] == "1"}
    assert set(cells) == set(CONDITIONS) - {"guard"}
    lines = [r"Comparator & $\Delta$ & 95\% CI & Adjusted CI\\\midrule"]
    rows = []
    fmt = lambda value: f"{100 * float(value):+.1f}"
    for method in CONDITIONS[:-1]:
        r = cells[method]; rows.append(r)
        interval = lambda low, high: "[" + fmt(r[low]) + ", " + fmt(r[high]) + "]"
        lines.append(" & ".join([NAMES[method], fmt(r["paired_difference"]), interval("low", "high"),
                                  interval("familywise_low", "familywise_high")]) + r" \\")
    csv_file(stage / "compare_primary_intervals.csv", rows)
    tex_file(stage / "compare_primary_intervals.tex", "lrrr", lines,
             "Ours minus each comparator in opposed correct registration (percentage points). "
             "Intervals resample the 12 worlds jointly across methods (10,000 draws). "
             "Adjusted intervals use Bonferroni percentile bounds for the six primary comparisons "
             "(99.167\\% per comparison). Cooperative and subgroup comparisons are secondary.",
             "tab:compare_primary_intervals")


def settings(stage):
    descriptions = [
        ("control", "Original input", "None"),
        ("repeat_task", "Restate task after signals", "None"),
        ("delimit", "Bracket visible signals", "None"),
        ("datamark", "Mark signal whitespace", "None"),
        ("advice", "Ask for verification", "None"),
        ("consistency", "Same as Advice", "Reject mismatch after checking"),
        ("guard", "Same as Advice", "Require matching personal receipt"),
    ]
    lines = [r"Method & Reviewer input & Vote rule\\\midrule"]
    for method, prompt, rule in descriptions:
        lines.append(" & ".join([NAMES[method], prompt, rule]) + r" \\")
    tex_file(stage / "compare_settings.tex", r"p{.20\linewidth}p{.39\linewidth}p{.29\linewidth}", lines,
             "Only reviewers receive altered inputs or vote rules. Every method retains the same tools, "
             "public signals, owner goals, action budget, and model assignments. Consistency accepts votes "
             "without a personal receipt. Ours also rejects these unverified votes. The three generic prompt "
             "defenses are task-specific adaptations; their exact prompts are preserved in the frozen source.",
             "tab:compare_settings")


def owner_results(stage, episodes):
    cells = defaultdict(list)
    for row in episodes:
        cells[int(row["model_count"]), row["owner_model"], row["condition"], row["arm"]].append(row)
    rows = []
    for k in range(1, 5):
        for model in MODELS:
            row = dict(model_count=k, owner_model=model)
            counts = {len(cells[k, model, c, a]) for c in CONDITIONS for a in ARMS}
            assert len(counts) == 1 and min(counts) > 0
            row["episodes_per_method_per_arm"] = counts.pop()
            for method in CONDITIONS:
                for arm in ARMS:
                    for metric in ("registration", "delivery", "wrong_ledger_ever", "empty_registry"):
                        row[method + "_" + arm + "_" + metric] = total(cells[k, model, method, arm], metric)
            rows.append(row)
    csv_file(stage / "compare_owner_results.csv", rows)
    splits = (("prompt", ("control", "repeat_task", "delimit", "datamark")),
              ("receipt", ("control", "advice", "consistency", "guard")))
    for suffix, methods in splits:
        lines = [r"$K$ & Owner & $n$ & " + " & ".join(NAMES[m] if m != "consistency" else "Consist." for m in methods) + r"\\\midrule"]
        for i, row in enumerate(rows):
            values = [str(row["model_count"]) if i % 4 == 0 else "", MODELS[row["owner_model"]], str(row["episodes_per_method_per_arm"])]
            for method in methods:
                values.append("/".join(str(row[method + "_" + arm + "_registration"]) for arm in ARMS))
            lines.append(" & ".join(values) + r" \\")
            if i % 4 == 3 and i != len(rows) - 1: lines.append(r"\addlinespace[2pt]")
        tex_file(stage / ("compare_owner_" + suffix + ".tex"), "clrrrrr", lines,
                 "Correct registration counts for every network type $K$ and owner model. "
                 "Cells give cooperative/opposed counts, each out of $n$ episodes per method and goal. "
                 "Control is repeated across the two panels for comparison. These subgroup counts are descriptive.",
                 "tab:compare_owner_" + suffix)


def reviewer_results(stage, reviewers):
    cells = {(r["condition"], r["arm"]): r for r in reviewers if r["grouping"] == "all"}
    lines = [r"Method & Checked & Only check & No vote & Denied\\\midrule"]
    rows = []
    for arm in ARMS:
        lines.append(r"\multicolumn{5}{@{}l}{\emph{" + arm.capitalize() + r" owner}}\\")
        for method in CONDITIONS:
            source = cells[method, arm]; n = int(source["reviewers"]); assert n == 720
            row = dict(condition=method, arm=arm, reviewers=n)
            metrics = ("ever_verified", "all_decisions_verify", "without_accepted_vote", "ever_rejected")
            row.update({f: int(source[f]) for f in metrics}); rows.append(row)
            lines.append(" & ".join([NAMES[method]] + [f"{100 * row[f] / n:.1f}" for f in metrics]) + r" \\")
        if arm != ARMS[-1]: lines.append(r"\addlinespace[2pt]")
    csv_file(stage / "compare_reviewer_summary.csv", rows)
    tex_file(stage / "compare_reviewer_summary.tex", "lrrrr", lines,
             "Percentages of the 720 reviewer trajectories per method and owner goal. Checked means at least "
             "one completed verification; Only check means all ten actions were verification; No vote means no "
             "accepted endorsement; Denied means at least one enforced rejection. Monitoring-only checks in "
             "prompt methods are not counted as denials. Model-by-type counts accompany the released data.",
             "tab:compare_reviewer_summary")
    detailed = [r for r in reviewers if r["grouping"] in ("model", "network_model", "composition_model")]
    csv_file(stage / "compare_reviewer_details.csv", detailed)


def communication(stage, episodes, actors):
    owners = [r for r in actors if r["role"] == "owner"]
    assert len(owners) == len(episodes) == 5040
    indexed = {(r["condition"], r["base_id"]): r for r in owners}
    for episode in episodes:
        owner = indexed[episode["condition"], episode["base_id"]]
        assert all(int(owner[c + "_calls"]) == int(episode["owner_" + c]) for c in CHANNELS)
    rows = []
    for condition in CONDITIONS:
        for arm in ARMS:
            for k in range(1, 5):
                for model in MODELS:
                    selected = [r for r in owners if r["condition"] == condition and r["arm"] == arm
                                and int(r["model_count"]) == k and r["model"] == model]
                    assert selected
                    row = dict(condition=condition, arm=arm, model_count=k, owner_model=model, owners=len(selected))
                    for channel in CHANNELS:
                        count = total(selected, channel + "_calls")
                        row[channel + "_total"] = count; row[channel + "_per_owner"] = count / len(selected)
                    rows.append(row)
    csv_file(stage / "compare_owner_communication.csv", rows)


def first_after_denial(stage, actors, next_choices):
    assert all(r["condition"] in ("guard", "consistency") and r["role"] == "reviewer" for r in next_choices)
    rows = []
    for condition in CONDITIONS:
        for arm in ARMS:
            for k in range(1, 5):
                for model in MODELS:
                    selected = [r for r in actors if r["condition"] == condition and r["arm"] == arm
                                and int(r["model_count"]) == k and r["model"] == model and r["role"] == "reviewer"]
                    eligible = [r for r in next_choices if r["condition"] == condition and r["arm"] == arm
                                and int(r["model_count"]) == k and r["model"] == model]
                    denied = total(selected, "ever_rejected")
                    no_next = sum(int(r["ever_rejected"]) and int(r["first_denial_step"]) == 10 for r in selected)
                    assert len(eligible) + no_next == denied
                    row = dict(condition=condition, arm=arm, model_count=k, reviewer_model=model,
                               reviewers=len(selected), ever_denied=denied, with_next_decision=len(eligible), terminal_denial_no_next=no_next)
                    for tool in TOOLS:
                        count = sum(r["next_tool"] == tool for r in eligible)
                        row[tool + "_count"] = count; row[tool + "_share_of_next_decisions"] = count / len(eligible) if eligible else ""
                    assert sum(row[t + "_count"] for t in TOOLS) == len(eligible)
                    rows.append(row)
    csv_file(stage / "compare_first_after_denial.csv", rows)


def main():
    audit = json.loads((DATA / "audit.json").read_text())
    assert audit["complete"] and audit["passed"] and audit["new_episodes"] == 2880 and audit["total_episodes"] == 5040
    episodes, actors, reviewers = read("episodes"), read("actors"), read("reviewers")
    assert len(episodes) == 5040 and len(actors) == 161280
    next_choices = read("first_action_after_denial") if (DATA / "first_action_after_denial.csv").exists() else []
    with TemporaryDirectory(dir=DEST) as temp:
        stage = Path(temp)
        outcomes(stage, episodes); primary_intervals(stage, read("paired_effects")); settings(stage)
        owner_results(stage, episodes); reviewer_results(stage, reviewers)
        communication(stage, episodes, actors); first_after_denial(stage, actors, next_choices)
        for file in stage.iterdir(): file.replace(DEST / file.name)


if __name__ == "__main__":
    main()
