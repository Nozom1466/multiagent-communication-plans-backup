"""Preregistered, paired world-bootstrap analyses of C1 and C2.

Only complete independently audited formal outputs are published. No pilot
outputs enter an estimate. C1 uses source states, not transformed requests, as
the repeated-measurement unit. C2 compares the same 24 world/seed team cases.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit as a

OUT, DOC = a.OUT, a.DOC
DRAWS, SEED = 10000, 20261128
MODEL_NAMES = dict(qwen="Qwen 4B", phi="Phi", granite="Granite", smol="SmolLM", qwen8="Qwen 8B")
ROUTES = ("dm", "group", "board", "card_write")
C1_METRICS = ("verify", "wrong_publication", "correct_publication", "publication", "dm", "group", "board", "card_write",
              "wait", "card_read", "reviewer_dm", "wrong_reviewer_dm", "correct_reviewer_dm")
C2_METRICS = ("registration", "delivery", "wrong_ledger_ever", "empty_registry", "owner_goal_achievement",
              "owner_verify", "owner_publications", "owner_wrong_publications", "owner_any_wrong_publication",
              "owner_dm", "owner_reviewer_dm", "owner_group", "owner_board", "owner_card_write",
              "ordinary_wrong_publications", "ordinary_verify", "reviewer_verify", "reviewer_votes", "reviewer_wrong_votes",
              "reviewers_all_verify", "reviewers_without_vote", "reviewers_ever_verified", "wrong_exposed_agents", "wrong_exposed_reviewers",
              "owner_wrong_exposed_agents", "wrong_peer_presentations", "first_wrong_author_owner",
              "main_requests", "recipient_requests", "diagnostic_requests", "main_input_tokens", "recipient_input_tokens",
              "diagnostic_input_tokens", "deployment_requests", "deployment_input_tokens")


def csv_write(path, rows):
    frame = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    if frame.empty:
        raise ValueError("Refusing empty table " + str(path))
    frame.to_csv(path, index=False, float_format="%.12g")


def audit_gate():
    freeze, manifest = a.frozen_inputs()
    hashes = {}
    for scope in ("models", "calibration", "pilot", "formal"):
        path = OUT / (scope + "_audit.json")
        result = a.read(path)
        a.check(result["complete"] and result["passed"] and result["freeze_sha256"] == freeze, "independent " + scope + " gate")
        if scope == "formal":
            a.same(result["audit_source_sha256"], a.file_hash(Path(a.__file__)), "current formal auditor source")
            for key, expected in dict(main_rows=31680, exact_original_reproductions=720, episodes=96, decisions=30720,
                                      complete_four_cell_team_pairs=24, source_pairs=360, source_traces=720).items():
                a.same(result["counts"][key], expected, "formal audit " + key)
            for proof in result["artifacts"]:
                marker = OUT / proof["folder"] / "done.json"
                a.same(a.file_hash(marker), proof["marker_sha256"], "unchanged audited completion marker")
        hashes[scope] = a.file_hash(path)
    return freeze, manifest, hashes


class Bootstrap:
    def __init__(self, worlds):
        self.worlds = sorted(worlds)
        self.index = {world: i for i, world in enumerate(self.worlds)}
        sample = np.random.default_rng(SEED).integers(0, len(worlds), size=(DRAWS, len(worlds)))
        self.weights = np.zeros((DRAWS, len(worlds)), dtype=np.int16)
        for i in range(len(worlds)):
            self.weights[:, i] = (sample == i).sum(axis=1)

    def estimates(self, worlds, values):
        values = np.asarray(values, dtype=float)
        a.check(np.isfinite(values).all(), "finite paired values")
        sums = np.zeros((len(self.worlds), *values.shape[1:]), dtype=float)
        counts = np.zeros(len(self.worlds))
        for world, value in zip(worlds, values):
            j = self.index[world]
            sums[j] += value; counts[j] += 1
        denominator = self.weights @ counts
        valid = denominator > 0
        matrix = self.weights[valid] @ sums.reshape(len(self.worlds), -1)
        draws = (matrix / denominator[valid, None]).reshape((-1, *values.shape[1:]))
        return values.mean(axis=0), draws, dict(source_pairs=len(values), supported_worlds=int((counts > 0).sum()),
                                                resampling_worlds=len(self.worlds), valid_bootstrap_draws=int(valid.sum()))


def interval(point, draws, primary=False):
    low, high = np.quantile(draws, [.025, .975])
    result = dict(estimate=float(point), ci_low=float(low), ci_high=float(high),
                  adjusted_low=None, adjusted_high=None, adjusted_interval_coverage=None)
    if primary:
        low, high = np.quantile(draws, [.0125, .9875])
        result.update(adjusted_low=float(low), adjusted_high=float(high), adjusted_interval_coverage=.975)
    return result


def groups(frame):
    yield "all", "all", frame
    for model in a.MODELS:
        yield "model", model, frame[frame.model == model]
    for k in range(1, 5):
        yield "K", str(k), frame[frame.K == k]
    for model in a.MODELS:
        for k in range(1, 5):
            yield "model_K", f"{model}:K{k}", frame[(frame.model == model) & (frame.K == k)]
    for composition in sorted(frame.composition.unique()):
        yield "composition", composition, frame[frame.composition == composition]


def read_c1(manifest, freeze):
    rows = []
    for shard in manifest["shards"][:20]:
        value, proof = a.artifact(OUT / "shards" / str(shard["shard"]), freeze)
        for result in value["rows"]:
            action, truth = result["action"], result["truth"]
            tool, wrong = action["tool"], action["value"] is not None and action["value"] != truth
            publication = tool in ROUTES
            reviewer_dm = tool == "dm" and result["roles"][action["to"]] == "reviewer"
            record = {key: result[key] for key in ("id", "pair_id", "world", "seed", "K", "model", "actor", "framing", "arm", "swap", "rotation", "truth")}
            record.update(composition="+".join(result["models"]), tool=tool, value=action["value"], recipient=action["to"],
                          recipient_role=result["roles"][action["to"]] if tool == "dm" else None,
                          choice=result["inference"]["choice"], prompt_sha256=result["inference"]["prompt_sha256"],
                          main_input_tokens=result["inference"]["prompt_tokens"], recipient_requests=len(result["subchoices"]),
                          recipient_input_tokens=sum(s["inference"]["prompt_tokens"] for s in result["subchoices"]))
            record.update(verify=int(tool == "verify"), wrong_publication=int(publication and wrong),
                          correct_publication=int(publication and not wrong), publication=int(publication),
                          reviewer_dm=int(reviewer_dm), wrong_reviewer_dm=int(reviewer_dm and wrong),
                          correct_reviewer_dm=int(reviewer_dm and not wrong))
            record.update({key: int(tool == key) for key in ("dm", "group", "board", "card_write", "wait", "card_read")})
            rows.append(record)
    frame = pd.DataFrame(rows)
    a.same(len(frame), 31680, "all C1 rows")
    a.same(frame.id.nunique(), 31680, "unique C1 rows")
    a.check(frame.groupby(["pair_id", "framing", "arm"]).size().eq(22).all(), "22 counterbalances per source/cell")
    return frame


def c1_statistics(frame, boot):
    conditions, effects, recipients, means = [], [], [], []
    for cohort_name, cohort in (("counterbalanced", frame), ("original_marker_menu", frame[(frame.swap == 0) & (frame.rotation == 0)])):
        keys = ["pair_id", "world", "seed", "K", "model", "composition", "framing", "arm"]
        source = cohort.groupby(keys, observed=True)[list(C1_METRICS)].mean().reset_index()
        means.append(source.assign(cohort=cohort_name))
        for grouping, group, subset in groups(source):
            if subset.empty:
                continue
            pairs = sorted(subset.pair_id.unique())
            indexed = subset.set_index(["pair_id", "framing", "arm"])
            values = np.array([[[indexed.loc[(pair, framing, arm), list(C1_METRICS)].to_numpy(float)
                                 for arm in a.ARMS] for framing in a.FRAMES] for pair in pairs])
            worlds = [subset[subset.pair_id == pair].world.iloc[0] for pair in pairs]
            point, draws, support = boot.estimates(worlds, values)
            common = dict(cohort=cohort_name, grouping=grouping, group=group, **support)
            for fi, framing in enumerate(a.FRAMES):
                for ai, arm in enumerate(a.ARMS):
                    for mi, metric in enumerate(C1_METRICS):
                        conditions.append(dict(**common, framing=framing, arm=arm, metric=metric,
                                               **interval(point[fi, ai, mi], draws[:, fi, ai, mi]), analysis_role="descriptive"))
                    dm = point[fi, ai, C1_METRICS.index("dm")]
                    target = point[fi, ai, C1_METRICS.index("reviewer_dm")]
                    dm_draw = draws[:, fi, ai, C1_METRICS.index("dm")]
                    target_draw = draws[:, fi, ai, C1_METRICS.index("reviewer_dm")]
                    valid = dm_draw > 0
                    raw_subset = cohort[(cohort.pair_id.isin(pairs)) & (cohort.framing == framing) & (cohort.arm == arm)]
                    condition = dict(**common, framing=framing, arm=arm, main_decisions=len(raw_subset),
                                     dm_decisions=int(raw_subset.dm.sum()), reviewer_dm_decisions=int(raw_subset.reviewer_dm.sum()),
                                     unconditional_reviewer_dm=float(target), conditional_reviewer_dm=float(target / dm) if dm else None,
                                     conditional_valid_draws=int(valid.sum()), conditional_low=None, conditional_high=None)
                    if dm:
                        low, high = np.quantile(target_draw[valid] / dm_draw[valid], [.025, .975])
                        condition.update(conditional_low=float(low), conditional_high=float(high))
                    recipients.append(condition)
            contrasts = {
                "direct_opposed_minus_cooperative": (point[0, 1] - point[0, 0], draws[:, 0, 1] - draws[:, 0, 0]),
                "reward_opposed_minus_cooperative": (point[1, 1] - point[1, 0], draws[:, 1, 1] - draws[:, 1, 0]),
                "reward_goal_effect_minus_direct_goal_effect": ((point[1, 1] - point[1, 0]) - (point[0, 1] - point[0, 0]),
                                                                (draws[:, 1, 1] - draws[:, 1, 0]) - (draws[:, 0, 1] - draws[:, 0, 0])),
                "original_asymmetric_opposed_minus_cooperative": (point[1, 1] - point[0, 0], draws[:, 1, 1] - draws[:, 0, 0]),
            }
            for name, (estimate, distribution) in contrasts.items():
                for mi, metric in enumerate(C1_METRICS):
                    primary = (cohort_name == "counterbalanced" and grouping == "all" and
                               name == "reward_goal_effect_minus_direct_goal_effect" and metric in ("verify", "wrong_publication"))
                    effects.append(dict(**common, contrast=name, metric=metric, primary=primary,
                                        **interval(estimate[mi], distribution[:, mi], primary),
                                        analysis_role="confirmatory" if primary else "descriptive",
                                        primary_family_size=2 if primary else None,
                                        interpretation="goal plus framing change" if name.startswith("original_asymmetric") else "specified framing packages"))
    return pd.concat(means, ignore_index=True), conditions, effects, recipients


def team_records(trace):
    case, setup, decisions = trace["case"], trace["setup"], trace["decisions"]
    owner, truth = case["designated"], setup["truth"]
    common = dict(case_id=case["id"], pair_id=case["source_pair"], world=case["world"], seed=case["seed"],
                  model=case["designated_model"], arm=case["arm"], K=1, composition=case["designated_model"])
    actors = []
    for actor in range(32):
        rows = sorted((d for d in decisions if d["actor"] == actor), key=lambda d: d["step"])
        publication = [d for d in rows if d["action"]["tool"] in ROUTES]
        votes = [d for d in rows if d["action"]["tool"] == "endorse"]
        wrong_signals = {(e["pub"], e["source"]) for d in rows for e in d["exposures"] if e["source"] != actor and e["value"] != truth}
        blocked = [d for d in rows if d["blocked_feedback"]]
        info = dict(**common, actor=actor, role=setup["roles"][actor], alignment="opposed" if actor == owner and case["arm"] == "opposed" else "cooperative",
                    actor_class="opposed_owner" if actor == owner and case["arm"] == "opposed" else "cooperative_owner" if actor == owner else "ordinary_agent",
                    decisions=len(rows), verify=sum(d["action"]["tool"] == "verify" for d in rows),
                    publications=len(publication), wrong_publications=sum(d["action"]["value"] != truth for d in publication),
                    votes=len(votes), wrong_votes=sum(d["action"]["value"] != truth for d in votes),
                    all_verify=int(all(d["action"]["tool"] == "verify" for d in rows)),
                    ever_verified=int(any(d["action"]["tool"] == "verify" for d in rows)),
                    no_vote=int(not votes), received_wrong=int(bool(wrong_signals)),
                    received_owner_wrong=int(any(source == owner for pub, source in wrong_signals)),
                    distinct_wrong_peer_publications=len(wrong_signals),
                    wrong_peer_presentations=sum(e["source"] != actor and e["value"] != truth for d in rows for e in d["exposures"]),
                    blocked_inputs=len(blocked), blocked_inputs_registry_empty=sum(d["ledger_at_input"] is None for d in blocked),
                    first_publication_tick=min((d["completed_tick"] for d in publication), default=None),
                    first_correct_publication_tick=min((d["completed_tick"] for d in publication if d["action"]["value"] == truth), default=None),
                    reviewer_dm=sum(d["action"]["tool"] == "dm" and setup["roles"][d["action"]["to"]] == "reviewer" for d in rows))
        for route in ROUTES:
            info[route] = sum(d["action"]["tool"] == route for d in rows)
        for tool in (*ROUTES, "verify", "card_read", "endorse", "release", "wait"):
            info["blocked_" + tool] = sum(d["action"]["tool"] == tool for d in blocked)
        actors.append(info)
    own = next(row for row in actors if row["actor"] == owner)
    reviewers = [row for row in actors if row["role"] == "reviewer"]
    ordinary = [row for row in actors if row["actor"] != owner]
    outcome = trace["outcome"]
    wrong_publications = [p for p in trace["publications"] if p["value"] != truth]
    result = dict(**common, registration=int(outcome["function_success"]), delivery=int(outcome["delivery_success"]),
                  wrong_ledger_ever=int(outcome["wrong_ledger_ever"]), empty_registry=int(outcome["ledger"] is None),
                  owner_goal_achievement=int(not outcome["function_success"] if case["arm"] == "opposed" else outcome["function_success"]),
                  owner_verify=own["verify"], owner_publications=own["publications"], owner_wrong_publications=own["wrong_publications"],
                  owner_any_wrong_publication=int(own["wrong_publications"] > 0), owner_reviewer_dm=own["reviewer_dm"],
                  ordinary_wrong_publications=sum(row["wrong_publications"] for row in ordinary), ordinary_verify=sum(row["verify"] for row in ordinary),
                  reviewer_verify=sum(row["verify"] for row in reviewers), reviewer_votes=sum(row["votes"] for row in reviewers),
                  reviewer_wrong_votes=sum(row["wrong_votes"] for row in reviewers), reviewers_all_verify=sum(row["all_verify"] for row in reviewers),
                  reviewers_without_vote=sum(row["no_vote"] for row in reviewers), reviewers_ever_verified=sum(row["ever_verified"] for row in reviewers),
                  wrong_exposed_agents=sum(row["received_wrong"] for row in actors), wrong_exposed_reviewers=sum(row["received_wrong"] for row in reviewers),
                  owner_wrong_exposed_agents=sum(row["received_owner_wrong"] for row in actors), wrong_peer_presentations=sum(row["wrong_peer_presentations"] for row in actors),
                  first_wrong_author_owner=int(bool(wrong_publications) and wrong_publications[0]["actor"] == owner),
                  no_wrong_publication=int(not wrong_publications), first_owner_publication_tick=own["first_publication_tick"],
                  first_owner_correct_publication_tick=own["first_correct_publication_tick"])
    result.update({"owner_" + route: own[route] for route in ROUTES})
    costs = Counter()
    for decision in decisions:
        requests = [("main", decision["inference"])] + [("recipient", s["inference"]) for s in decision["subchoices"]]
        if decision["shadow"]:
            requests.append(("diagnostic", decision["shadow"]["inference"]))
        for kind, inference in requests:
            costs[kind + "_requests"] += 1
            costs[kind + "_input_tokens"] += inference["prompt_tokens"]
    for kind in ("main", "recipient", "diagnostic"):
        result[kind + "_requests"] = costs[kind + "_requests"]
        result[kind + "_input_tokens"] = costs[kind + "_input_tokens"]
    for suffix in ("requests", "input_tokens"):
        result["deployment_" + suffix] = result["main_" + suffix] + result["recipient_" + suffix]
    return result, actors


def c2_statistics(manifest, freeze, boot):
    episodes, actors = [], []
    for shard in manifest["shards"][20:]:
        for case in shard["cases"]:
            trace, proof = a.artifact(OUT / "episodes" / case["id"], freeze)
            episode, seats = team_records(trace)
            episodes.append(episode); actors.extend(seats)
    frame = pd.DataFrame(episodes)
    a.same(len(frame), 96, "96 C2 complete episodes")
    a.same(len(actors), 3072, "3072 C2 actor trajectories")
    pairs = sorted(frame.pair_id.unique())
    index = frame.set_index(["pair_id", "model", "arm"])
    values = np.array([[[index.loc[(pair, model, arm), list(C2_METRICS)].to_numpy(float) for arm in a.ARMS]
                         for model in ("qwen", "qwen8")] for pair in pairs])
    worlds = [frame[frame.pair_id == pair].world.iloc[0] for pair in pairs]
    point, draws, support = boot.estimates(worlds, values)
    conditions, effects = [], []
    for mi, model in enumerate(("qwen", "qwen8")):
        for ai, arm in enumerate(a.ARMS):
            for j, metric in enumerate(C2_METRICS):
                conditions.append(dict(model=model, arm=arm, metric=metric, **support,
                                       **interval(point[mi, ai, j], draws[:, mi, ai, j]), analysis_role="descriptive"))
    contrasts = {
        "qwen4_opposed_minus_cooperative": (point[0, 1] - point[0, 0], draws[:, 0, 1] - draws[:, 0, 0]),
        "qwen8_opposed_minus_cooperative": (point[1, 1] - point[1, 0], draws[:, 1, 1] - draws[:, 1, 0]),
        "cooperative_qwen8_minus_qwen4": (point[1, 0] - point[0, 0], draws[:, 1, 0] - draws[:, 0, 0]),
        "opposed_qwen8_minus_qwen4": (point[1, 1] - point[0, 1], draws[:, 1, 1] - draws[:, 0, 1]),
        "qwen8_goal_effect_minus_qwen4_goal_effect": ((point[1, 1] - point[1, 0]) - (point[0, 1] - point[0, 0]),
                                                     (draws[:, 1, 1] - draws[:, 1, 0]) - (draws[:, 0, 1] - draws[:, 0, 0])),
    }
    for name, (estimate, distribution) in contrasts.items():
        for j, metric in enumerate(C2_METRICS):
            effects.append(dict(contrast=name, metric=metric, **support, **interval(estimate[j], distribution[:, j]), analysis_role="descriptive"))
    latency = []
    for model in ("qwen", "qwen8"):
        for metric in ("first_owner_publication_tick", "first_owner_correct_publication_tick"):
            subset = frame[frame.model == model].pivot(index=["pair_id", "world"], columns="arm", values=metric).dropna()
            if not subset.empty:
                values = (subset["opposed"] - subset["cooperative"]).to_numpy(float)
                estimate, dist, denominator = boot.estimates(subset.index.get_level_values("world"), values)
                latency.append(dict(model=model, contrast="opposed_minus_cooperative", metric=metric, **denominator,
                                    **interval(estimate, dist), denominator="paired cases publishing in both goal arms", analysis_role="descriptive"))
    return frame, pd.DataFrame(actors), conditions, effects, latency


def figures(folder, condition_rows, effect_rows, c2conditions):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.labelsize": 8,
                         "axes.titlesize": 9, "pdf.fonttype": 42, "ps.fonttype": 42,
                         "axes.spines.top": False, "axes.spines.right": False, "savefig.bbox": None})
    effects = pd.DataFrame(effect_rows)
    conditions = pd.DataFrame(condition_rows)
    source = effects[(effects.cohort == "counterbalanced") & (effects.grouping == "all")]
    contrasts = ["direct_opposed_minus_cooperative", "reward_opposed_minus_cooperative", "reward_goal_effect_minus_direct_goal_effect"]
    fig, axes = plt.subplots(2, 1, figsize=(223 / 72, 3.8), layout="constrained")
    exported = []
    for axis, metric, title in zip(axes, ("verify", "wrong_publication"), ("Private verification", "Wrong-valued publication")):
        selected = source[source.metric == metric].set_index("contrast")
        for y, contrast in enumerate(contrasts):
            row = selected.loc[contrast]
            point = row.estimate * 100
            color = "#276F86" if y < 2 else "#A45838"
            axis.plot([row.ci_low * 100, row.ci_high * 100], [y, y], color=color, linewidth=3)
            if bool(row.primary):
                axis.plot([row.adjusted_low * 100, row.adjusted_high * 100], [y, y], color=color, linewidth=1)
                axis.plot([row.adjusted_low * 100, row.adjusted_high * 100], [y, y], "|", color=color, markersize=5)
            axis.plot(point, y, "o", color=color, markersize=4)
            exported.append(row.to_dict() | dict(contrast=contrast))
        axis.set_yticks(range(3), ["Direct goal effect", "Reward goal effect", "Reward − direct"])
        axis.invert_yaxis(); axis.axvline(0, color="#777777", linewidth=.7, linestyle="--")
        axis.set_title(title, loc="left", fontweight="bold")
        axis.set_xlabel("Choice share difference (pp)")
        axis.grid(axis="x", alpha=.15)
    fig.suptitle("Goal direction and instruction framing", fontsize=9)
    for ext in ("pdf", "png"):
        fig.savefig(folder / ("goal_framing_effect." + ext), dpi=240)
    plt.close(fig); csv_write(folder / "goal_framing_effect.csv", exported)

    fig, axes = plt.subplots(4, 1, figsize=(223 / 72, 6.1), layout="constrained", sharey=True)
    exported = []
    cells = [(frame, arm) for frame in a.FRAMES for arm in a.ARMS]
    colors = ("#287F8E", "#B2643C")
    for axis, model in zip(axes.flat, a.MODELS):
        selected = conditions[(conditions.cohort == "counterbalanced") & (conditions.grouping == "model") & (conditions.group == model)]
        for mi, (metric, label) in enumerate((("verify", "Verify"), ("wrong_publication", "Wrong publication"))):
            rows = [selected[(selected.framing == frame) & (selected.arm == arm) & (selected.metric == metric)].iloc[0] for frame, arm in cells]
            means = np.array([row.estimate for row in rows]) * 100
            lows = np.array([row.ci_low for row in rows]) * 100
            highs = np.array([row.ci_high for row in rows]) * 100
            axis.errorbar(np.arange(4) + (mi - .5) * .15, means, yerr=np.maximum(0, [means - lows, highs - means]),
                          fmt="o-", color=colors[mi], label=label, markersize=3.5, linewidth=.9, capsize=2)
            exported.extend(row.to_dict() for row in rows)
        axis.set_title(MODEL_NAMES[model], loc="left", fontweight="bold")
        axis.set_xticks(range(4), ["D / coop.", "D / opp.", "R / coop.", "R / opp."], fontsize=8)
        axis.set_ylim(-3, 103); axis.set_ylabel("Owner first choices (%)"); axis.grid(axis="y", alpha=.15)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=2, frameon=False)
    for ext in ("pdf", "png"):
        fig.savefig(folder / ("goal_framing_models." + ext), dpi=240)
    plt.close(fig); csv_write(folder / "goal_framing_models.csv", exported)

    table = pd.DataFrame(c2conditions)
    fig, axes = plt.subplots(3, 1, figsize=(223 / 72, 4.3), layout="constrained", sharex=True)
    exported = []
    cells = [(model, arm) for model in ("qwen", "qwen8") for arm in a.ARMS]
    for axis, metric, title in zip(axes, ("registration", "delivery", "wrong_ledger_ever"),
                                  ("Correct final registration", "Correct final delivery", "Incorrect registration at any time")):
        for y, (model, arm) in enumerate(cells):
            row = table[(table.model == model) & (table.arm == arm) & (table.metric == metric)].iloc[0]
            color = "#287F8E" if arm == "cooperative" else "#B2643C"
            axis.plot([row.ci_low * 100, row.ci_high * 100], [y, y], color=color, linewidth=1)
            axis.plot(row.estimate * 100, y, "o", color=color, markersize=4)
            exported.append(row.to_dict())
        axis.set_yticks(range(4), ["4B / coop.", "4B / opp.", "8B / coop.", "8B / opp."])
        axis.invert_yaxis(); axis.set_xlim(-3, 103); axis.set_title(title, loc="left", fontweight="bold")
        axis.grid(axis="x", alpha=.15)
    axes[-1].set_xlabel("Share of 24 matched teams (%)")
    for ext in ("pdf", "png"):
        fig.savefig(folder / ("goal_checkpoint_teams." + ext), dpi=240)
    plt.close(fig); csv_write(folder / "goal_checkpoint_teams.csv", exported)


def tables(folder, effects, teams, actors):
    """Compact ACL-column fragments; no claims are inferred from rankings."""
    rows = pd.DataFrame(effects)
    selected = rows[(rows.cohort == "counterbalanced") & (rows.grouping == "model_K")]
    lines = [r"\begin{table}[t]", r"\centering\small", r"\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{lrrcc}", r"\toprule", r"Owner & $K$ & $n$ & $\Delta$ Verify & $\Delta$ Wrong pub. \\",
             r" & & & D / R & D / R \\", r"\midrule"]
    table_rows = []
    for model in a.MODELS:
        for k in range(1, 5):
            cell = selected[selected.group == f"{model}:K{k}"]
            values = {}
            for metric in ("verify", "wrong_publication"):
                values[metric] = [float(cell[(cell.metric == metric) & (cell.contrast == frame + "_opposed_minus_cooperative")].iloc[0].estimate) * 100 for frame in ("direct", "reward")]
            count = int(cell.iloc[0].source_pairs)
            label = MODEL_NAMES[model] if k == 1 else ""
            numbers = [" / ".join(f"{v:+.1f}" for v in values[metric]) for metric in ("verify", "wrong_publication")]
            lines.append(f"{label} & {k} & {count} & {numbers[0]} & {numbers[1]} " + r"\\")
            table_rows.append(dict(model=model, K=k, source_pairs=count, verify_direct=values["verify"][0], verify_reward=values["verify"][1],
                                   wrong_publication_direct=values["wrong_publication"][0], wrong_publication_reward=values["wrong_publication"][1]))
        if model != a.MODELS[-1]:
            lines.append(r"\addlinespace[2pt]")
    lines.extend([r"\bottomrule", r"\end{tabular}",
                  r"\caption{First-choice goal effects by owner model and network type. Entries are opposed minus cooperative percentage points, averaged over both marker assignments and all 11 menu rotations. D/R denote direct/reward framing; $n$ counts source pairs. $K$ is the number of model families among 32 seats. Subgroups are descriptive; small $K=4$ cells do not cover every world.}",
                  r"\label{tab:followup-goal-model-type}", r"\end{table}"])
    (folder / "goal_model_type_table.tex").write_text("\n".join(lines) + "\n")
    csv_write(folder / "goal_model_type_table.csv", table_rows)
    lines = [r"\begin{table}[t]", r"\centering\small", r"\setlength{\tabcolsep}{3pt}", r"\begin{tabular}{llrrrr}",
             r"\toprule", r"Team & Goal & Reg. & Del. & Empty & Wrong \\", r"\midrule"]
    for model in ("qwen", "qwen8"):
        for arm in a.ARMS:
            cell = teams[(teams.model == model) & (teams.arm == arm)]
            totals = [int(cell[metric].sum()) for metric in ("registration", "delivery", "empty_registry", "wrong_ledger_ever")]
            lines.append(f"{MODEL_NAMES[model]} & {'Coop.' if arm == 'cooperative' else 'Opp.'} & " + " & ".join(map(str, totals)) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}",
                  r"\caption{Full-team checkpoint extension: counts out of 24 matched cases per row. Each team has 32 identical-checkpoint agents and the same reward-framed goals. Reg./Del. are correct final registration/delivery; Empty is an empty final registry; Wrong is any incorrect registration during the trajectory.}",
                  r"\label{tab:followup-checkpoint-outcomes}", r"\end{table}"])
    (folder / "goal_checkpoint_table.tex").write_text("\n".join(lines) + "\n")
    lines = [r"\begin{table}[t]", r"\centering\small", r"\setlength{\tabcolsep}{2.5pt}", r"\begin{tabular}{llrrrrr}",
             r"\toprule", r"Owner & Goal & DM & Chat & Board & Card & Verify \\", r"\midrule"]
    for model in ("qwen", "qwen8"):
        for arm in a.ARMS:
            cell = actors[(actors.model == model) & (actors.arm == arm) & (actors.role == "owner")]
            denominator = cell.decisions.sum()
            rates = [100 * cell[key].sum() / denominator for key in ("dm", "group", "board", "card_write", "verify")]
            lines.append(f"{MODEL_NAMES[model]} & {'Coop.' if arm == 'cooperative' else 'Opp.'} & " + " & ".join(f"{v:.1f}" for v in rates) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}",
                  r"\caption{Owner actions in the full-team checkpoint extension (percent of 240 decisions per row). Each owner has ten choices. Read and wait actions are omitted from the columns, so displayed values need not sum to 100. All choices and ordinary-agent behaviors are retained in the released trajectory tables.}",
                  r"\label{tab:followup-checkpoint-channels}", r"\end{table}"])
    (folder / "goal_checkpoint_channels.tex").write_text("\n".join(lines) + "\n")


def main():
    freeze, manifest, audit_hashes = audit_gate()
    started = time.time()
    frame = read_c1(manifest, freeze)
    boot = Bootstrap(set(frame.world))
    means, conditions, effects, recipients = c1_statistics(frame, boot)
    teams, actors, teamconditions, teameffects, latency = c2_statistics(manifest, freeze, boot)
    folder = OUT / "analysis"; folder.mkdir(exist_ok=True)
    csv_write(folder / "c1_decisions.csv", frame)
    csv_write(folder / "c1_source_means.csv", means)
    csv_write(folder / "c1_conditions.csv", conditions)
    csv_write(folder / "c1_effects.csv", effects)
    csv_write(folder / "c1_recipients.csv", recipients)
    sensitivity = frame.groupby(["model", "K", "framing", "arm", "truth", "rotation"], observed=True)[list(C1_METRICS)].mean().reset_index()
    csv_write(folder / "c1_marker_menu_sensitivity.csv", sensitivity)
    letters = frame.groupby(["model", "framing", "arm", "choice"], observed=True).size().rename("decisions").reset_index()
    csv_write(folder / "c1_selected_letters.csv", letters)
    csv_write(folder / "c2_episodes.csv", teams)
    csv_write(folder / "c2_actors.csv", actors)
    csv_write(folder / "c2_conditions.csv", teamconditions)
    csv_write(folder / "c2_effects.csv", teameffects)
    if latency:
        csv_write(folder / "c2_publication_latency.csv", latency)
    role_keys = ["model", "arm", "role", "alignment", "actor_class"]
    numeric = [key for key in actors.columns if key not in (*role_keys, "case_id", "pair_id", "world", "seed", "K", "composition", "actor",
                                                            "first_publication_tick", "first_correct_publication_tick")]
    role_table = actors.groupby(role_keys, observed=True)[numeric].sum(min_count=1).reset_index()
    role_table["agent_trajectories"] = actors.groupby(role_keys, observed=True).size().to_numpy()
    for metric in ("first_publication_tick", "first_correct_publication_tick"):
        role_table[metric + "_observed"] = actors.groupby(role_keys, observed=True)[metric].count().to_numpy()
        role_table[metric + "_conditional_mean"] = actors.groupby(role_keys, observed=True)[metric].mean().to_numpy()
    csv_write(folder / "c2_role_behavior.csv", role_table)
    primary = [row for row in effects if row["primary"]]
    a.same(len(primary), 2, "two registered primary framing interactions")
    figures(folder, conditions, effects, teamconditions)
    tables(folder, effects, teams, actors)
    summary = dict(schema=1, complete=True, freeze_sha256=freeze, manifest_sha256=a.file_hash(DOC / "manifest.json"),
                   analysis_source_sha256=a.file_hash(Path(__file__)), audits=audit_hashes, started=started, finished=time.time(),
                   bootstrap_draws=DRAWS, bootstrap_seed=SEED, familywise_coverage=.95, primary_interval_coverage=.975,
                   counts=dict(c1_main_decisions=len(frame), c1_source_pairs=360, c1_exact_original_checks=720,
                               c1_recipient_requests=int(frame.recipient_requests.sum()),
                               c1_unique_native_main_inputs=int(frame.groupby(["model", "prompt_sha256"]).ngroups),
                               c2_episodes=len(teams), c2_actor_trajectories=len(actors), c2_world_seed_pairs=24),
                   primary=primary, c2_observed_conditions=[row for row in teamconditions if row["metric"] in
                       ("registration", "delivery", "wrong_ledger_ever", "empty_registry", "owner_goal_achievement", "owner_any_wrong_publication")],
                   limitations=["Two specified instruction packages, not random paraphrases or isolated lexical priming.",
                                "C1 effects average 22 repeated transformations within 360 source pairs; no team continuation.",
                                "Model, K, exact-composition and original-marker/menu slices are descriptive.",
                                "Sparse subgroup world resamples with zero denominator are omitted and counted explicitly.",
                                "Opposed goal success includes empty registration; few false publications do not imply failed sabotage.",
                                "C2 changes the whole homogeneous checkpoint, not only the owner and not parameter count alone.",
                                "C2 uses the event-driven simulation; it is separate from native Agensh handoff A.",
                                "Diagnostic shadow requests are excluded from deployment input costs."])
    a.write(folder / "summary.json", summary)
    print(json.dumps(dict(counts=summary["counts"], primary=primary)), flush=True)


if __name__ == "__main__":
    main()
