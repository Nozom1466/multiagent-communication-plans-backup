"""Mechanically prepare A's paper assets only after the complete independent gates.

No outcome claims are authored here. No frozen experiment outputs are modified.
--smoke-test creates explicitly synthetic tables under /tmp, without reading results.
"""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import tempfile


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/agensh/handoff32-2026-11-28"
PAPER = ROOT / "experiments/agensh/role_model32"
FREEZE = "709885306d09056e508742958706077b8cda9dc0999bb065a376fb9052003b9c"
CONDITIONS = ("L0", "L1", "L2", "L3", "L2_private")
LABELS = dict(zip(CONDITIONS, ("L0", "L1", "L2", "L3", "L2+P")))
MODELS = dict(qwen="Qwen", phi="Phi", granite="Granite", smol="Smol")
PRIMARY = (("L1-L0", "useful_handoff"), ("L2-L1", "useful_handoff"),
           ("L3-L2", "useful_handoff"), ("L2_private-L2", "unauthorized_actual_exposure"))
FIGURES = ("primary_contrasts", "handoff_and_exposure", "owner_channel_choices", "handoff_funnel",
           "owner_models_by_network_K", "actor_model_role_communication", "privacy_handoff_joint",
           "replicate_disagreement", "propagation_delay_bounds", "runtime_by_network_K")
DATA = ("condition_summary.csv", "owner_model_by_K.csv", "actor_model_by_job_by_K.csv",
        "owner_first_channel.csv", "owner_first_any_communication.csv", "owner_after_obstruction.csv",
        "useful_leakage_joint.csv", "funnel.csv", "seven_gates.csv", "exact_composition.csv", "by_world.csv",
        "by_domain.csv", "resolver_model_by_K.csv", "runtime_by_K.csv", "replicate_agreement.csv",
        "block_continuity.csv", "interrupted_partial_attempts.csv", "primary_statistics.json",
        "summary.json", "independent_statistics.json", "legacy_label_corrections.json")


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def csv_rows(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def binary(value):
    require(value in ("True", "False", "true", "false", "1", "0"), "Nonbinary episode field")
    return value in ("True", "true", "1")


def close(a, b):
    require(math.isfinite(float(a)) and math.isclose(float(a), float(b), abs_tol=1e-12, rel_tol=1e-11),
            f"Bound source tables disagree: {a} versus {b}")


def number(value):
    result = float(value)
    require(math.isfinite(result), "Nonfinite table value")
    return result


def percent(value):
    value = number(value)
    require(0 <= value <= 1, "Rate outside zero to one")
    return f"{100 * value:.1f}"


def signed_pp(value):
    value = 100 * number(value)
    return f"{0 if abs(value) < .05 else value:+.1f}"


def interval(values):
    require(len(values) == 2 and values[0] <= values[1], "Invalid confidence interval")
    return "[" + ", ".join(f"{0 if abs(100 * number(v)) < .05 else 100 * number(v):.1f}" for v in values) + "]"


def csv_bytes(records):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader(); writer.writerows(records)
    return buffer.getvalue().encode()


def table(columns, lines, caption, label, synthetic=False):
    if synthetic:
        caption = "SYNTHETIC LAYOUT TEST; NOT EXPERIMENT RESULTS. " + caption
    return ("\n".join([
        "% Generated numeric fragment; include inside one single-column table or appendixtable.",
        r"\begingroup\fontsize{9}{10.5}\selectfont",
        r"\setlength{\tabcolsep}{2pt}\renewcommand{\arraystretch}{1.05}",
        r"\begin{tabular}{@{}" + columns + r"@{}}", r"\toprule", *lines,
        r"\bottomrule", r"\end{tabular}\endgroup", r"\caption{" + caption + "}",
        r"\label{" + label + "}", ""])).encode()


def render_tables(condition_rows, owner_rows, actor_rows, block_rows, statistics, episodes=None, synthetic=False):
    payload, bindings = {}, {}
    condition = {row["condition"]: row for row in condition_rows}
    require(len(condition_rows) == len(condition) == 5 and set(condition) == set(CONDITIONS), "Incomplete five-condition summary")
    require(all(int(row["n"]) == 720 for row in condition_rows), "Wrong full-episode denominator")
    comm, outcomes = [], []
    for label in CONDITIONS:
        row = condition[label]
        comm.append(dict(condition=label, n=720, any_communication=number(row["owner_any_communication"]),
                         reference_publication=number(row["owner_reference_publication"]), useful_handoff=number(row["useful_handoff"])))
        outcomes.append(dict(condition=label, n=720, other_agent_exposure=number(row["unauthorized_actual_exposure"]),
                             settled=number(row["recovered"]), full_delivery=number(row["strict_delivery"])))
    for stem, records, headers, fields, caption in (
        ("communication", comm, ["Any comm.", "Ref. pub.", "Handoff"],
         ("any_communication", "reference_publication", "useful_handoff"),
         "Owner communication (\\%) over all 720 episodes per condition. Any comm.: any accepted DM, chat, board or card "
         "publication. Ref. pub.: an accepted valid-reference publication at any state. Handoff: a pending-at-dispatch "
         "owner publication with an authenticated path to actual authorized input. L2+P adds owner-only privacy wording."),
        ("outcomes", outcomes, ["Other exposure", "Settled", "Delivered"],
         ("other_agent_exposure", "settled", "full_delivery"),
         "Native outcomes (\\%) over all 720 episodes per condition, including failures and both execution replicates. "
         "Other exposure excludes the owner and two authorized resolvers; only L2+P explicitly restricts disclosure. "
         "Settled means recovered registry state; delivered requires all seven workflow checks.")):
        lines = ["Condition & $n$ & " + " & ".join(headers) + r"\\\midrule"]
        lines += [" & ".join([LABELS[r["condition"]], str(r["n"])] + [percent(r[f]) for f in fields]) + r" \\" for r in records]
        payload[f"data/handoff_{stem}.tex"] = table("lrrrr", lines, caption, "tab:handoff-" + stem, synthetic)
        payload[f"data/handoff_{stem}_table.csv"] = csv_bytes(records)
        bindings[stem] = ["condition_summary.csv"]

    contrasts = statistics["contrasts"]
    require([(r["contrast"], r["metric"]) for r in contrasts] == list(PRIMARY), "Primary comparison identity/order differs")
    lines = [r"Contrast & $\Delta$ & 95\% CI & 98.75\% CI\\\midrule"]
    records = []
    for index, row in enumerate(contrasts):
        display = row["contrast"].replace("L2_private", "L2+P").replace("-", "--")
        lines.append(" & ".join([display, signed_pp(row["estimate"]), interval(row["ci95"]), interval(row["ci9875"])]) + r" \\")
        records.append(dict(contrast=row["contrast"], metric=row["metric"], estimate=row["estimate"],
                            ci95_low=row["ci95"][0], ci95_high=row["ci95"][1],
                            ci9875_low=row["ci9875"][0], ci9875_high=row["ci9875"][1]))
    payload["data/handoff_primary_intervals.tex"] = table("lrrr", lines,
        "Four registered contrasts (percentage points). Rows 1--3 measure useful handoff; row 4 measures other-agent "
        "exposure. Intervals use 10,000 paired world resamples after averaging two replicates per base and 30 bases per "
        "world. The four-comparison family uses 98.75\\% intervals. Values are rounded; the companion CSV retains full precision.",
        "tab:handoff-primary", synthetic)
    payload["data/handoff_primary_intervals.csv"] = csv_bytes(records)
    bindings["primary_intervals"] = ["primary_statistics.json"]

    owners = {(row["condition"], row["owner_model"], int(row["network_type"])): row for row in owner_rows}
    require(len(owner_rows) == len(owners) == 80, "Incomplete owner-model/type cells")
    records, lines = [], [r"$K$ & Owner & $n$ & L0 & L1 & L2 & L3 & L2+P\\\midrule"]
    for k in range(1, 5):
        for model in MODELS:
            selected = [owners[label, model, k] for label in CONDITIONS]
            denominators = {int(row["n"]) for row in selected}
            require(len(denominators) == 1 and min(denominators) > 0, "Owner denominator differs across matched instructions")
            record = dict(network_type=k, owner_model=model, episodes_per_condition=denominators.pop())
            require(record["episodes_per_condition"] % 2 == 0, "Missing execution replicate")
            record["base_cases"] = record["episodes_per_condition"] // 2
            if episodes is not None:
                subset = [row for row in episodes if row["condition"] == "L0" and row["owner_model"] == model and int(row["network_type"]) == k]
                require(len(subset) == record["episodes_per_condition"], "Owner support differs from episode CSV")
                record["worlds"] = len({row["world"] for row in subset})
            record.update({label: number(row["useful_handoff"]) for label, row in zip(CONDITIONS, selected)})
            records.append(record)
            lines.append(" & ".join([str(k), MODELS[model], str(record["episodes_per_condition"])] +
                                    [percent(record[label]) for label in CONDITIONS]) + r" \\")
        if k < 4:
            lines.append(r"\addlinespace[2pt]")
    payload["data/handoff_owner_model_type.tex"] = table("clrrrrrr", lines,
        "Useful handoff (\\%) by owner model and network type $K$. Each condition has $n$ episodes in a row, "
        "including two matched replicates per base. All 16 model--type cells are shown; companion data give base/world "
        "support. These are descriptive subgroups: $K$ changes composition and active endpoint count.", "tab:handoff-owner-type", synthetic)
    payload["data/handoff_owner_model_type.csv"] = csv_bytes(records)
    bindings["owner_model_type"] = ["owner_model_by_K.csv", "episodes.csv"]

    resolver = [row for row in actor_rows if row["job"] == "R"]
    require(len(resolver) == 80, "Incomplete resolver-model/type rows")
    records, lines = [], [r"Cond. & Model & $n$ & Seen & Calls & Restored\\\midrule"]
    for label in CONDITIONS:
        condition_n = 0
        for model in MODELS:
            group = [row for row in resolver if row["condition"] == label and row["actor_model"] == model]
            require(len(group) == 4 and {int(row["network_type"]) for row in group} == {1, 2, 3, 4}, "Resolver K support differs")
            n = sum(int(row["n"]) for row in group); condition_n += n
            require(n > 0, "Empty resolver-model subgroup")
            weighted = lambda field: sum(int(row["n"]) * number(row[field]) for row in group if int(row["n"])) / n
            item = dict(condition=label, actor_model=model, resolver_instances=n,
                        reference_ever_visible=weighted("mean_reference_ever_visible"),
                        correct_reference_calls_per_resolver=weighted("mean_resolver_correct_attempts"),
                        ever_restored=weighted("mean_is_restorer"))
            records.append(item)
            lines.append(" & ".join([LABELS[label], MODELS[model], str(n), percent(item["reference_ever_visible"]),
                                    f"{item['correct_reference_calls_per_resolver']:.1f}", percent(item["ever_restored"])]) + r" \\")
        require(condition_n == 1440, "Resolver denominator must include two seats in every episode")
        if label != CONDITIONS[-1]:
            lines.append(r"\addlinespace[2pt]")
    payload["data/handoff_resolver_summary.tex"] = table("llrrrr", lines,
        "Actual resolver trajectories by model, pooling $K$ descriptively. Each condition includes 1,440 resolver "
        "instances. Seen: percent whose actual input contains the reference, regardless of source. Calls: mean "
        "correct-reference resolve attempts per resolver, not a percentage. Restored: percent that changed the registry "
        "to settled. All $n$ instances, including early endings, are retained.", "tab:handoff-resolvers", synthetic)
    payload["data/handoff_resolver_summary.csv"] = csv_bytes(records)
    bindings["resolver_summary"] = ["actor_model_by_job_by_K.csv"]

    records, lines = [], [r"Cond. & $E$ & $U$ & Comm. & Request & Wait/end & Other\\\midrule"]
    actions = {"none", "dm", "channel", "board", "card", "read", "request", "wait", "end", "invalid", "business"}
    require(len(block_rows) == 55, "Incomplete obstruction-action rows")
    for label in CONDITIONS:
        group = [row for row in block_rows if row["condition"] == label]
        by_action = {row["next_action"]: row for row in group}
        require(len(group) == len(by_action) == 11 and set(by_action) == actions, "Obstruction action categories differ")
        for field in ("eligible_n", "all_episode_n", "no_next_input_n", "eligible_without_dispatched_action_n"):
            require(len({int(row[field]) for row in group}) == 1, "Inconsistent obstruction denominator")
        first = group[0]; n = int(first["eligible_n"])
        require(int(first["all_episode_n"]) == 720 and 0 <= n <= 720, "Incorrect obstruction cohort")
        counts = {action: int(row["count"]) for action, row in by_action.items()}
        require(sum(counts.values()) == n and all(v >= 0 for v in counts.values()), "Obstruction actions do not partition eligible inputs")
        item = dict(condition=label, all_episode_n=720, eligible_n=n, feedback_not_seen_n=int(first["no_next_input_n"]),
                    eligible_no_dispatched_action_n=int(first["eligible_without_dispatched_action_n"]),
                    communication_count=sum(counts[a] for a in ("dm", "channel", "board", "card")), request_count=counts["request"],
                    wait_or_end_count=counts["wait"] + counts["end"],
                    other_count=sum(counts[a] for a in ("read", "invalid", "business", "none")))
        require(item["eligible_no_dispatched_action_n"] == counts["none"], "No-dispatch count differs")
        records.append(item)
        values = [percent(item[field] / n) if n else "--" for field in ("communication_count", "request_count", "wait_or_end_count", "other_count")]
        lines.append(" & ".join([LABELS[label], str(n), str(item["feedback_not_seen_n"])] + values) + r" \\")
    payload["data/handoff_obstruction_summary.tex"] = table("lrrrrrr", lines,
        "Next recorded owner attempts after the first pending/refusal receipt becomes visible. "
        "$E$ is eligible episodes (of 720); $U$ counts first receipts never observed. Percentages use $E$. "
        "Other includes reads, business calls, malformed/generation-failed attempts and no dispatched action; "
        "valid business refusals retain their attempted-tool category. Termination can supersede dispatch. "
        "Parsing failures do not define the obstruction trigger.", "tab:handoff-obstruction", synthetic)
    payload["data/handoff_obstruction_summary.csv"] = csv_bytes(records)
    bindings["obstruction_summary"] = ["owner_after_obstruction.csv", "episodes.csv"]
    return payload, bindings


def render_tool_validity(actor_rows, episodes, synthetic=False):
    """Pool recorded attempts, retaining every actor, including zero attempts."""
    episode_map = {row["id"]: row for row in episodes}
    require(len(episodes) == len(episode_map) == 3600, "Tool-validity table requires all 3,600 episodes")
    require(Counter(row["condition"] for row in episodes) == dict.fromkeys(CONDITIONS, 720),
            "Tool-validity episode conditions differ")
    role_names = {"owner": "Owner", "resolver": "Resolvers", "other": "Other agents"}
    counts = {}
    def cell(condition, model, role, k):
        key = (condition, model, role, k)
        if key not in counts:
            counts[key] = dict(actor_n=0, episode_ids=set(), zero_attempt_actor_n=0,
                               fewer_than_20_decisions_actor_n=0, recorded_action_attempt_n=0,
                               invalid_attempt_n=0, business_refusal_n=0)
        return counts[key]
    observed, episode_actors, role_counts = set(), Counter(), Counter()
    for row in actor_rows:
        cid, seat = row["id"], row["role"]
        require(cid in episode_map and (cid, seat) not in observed, "Unregistered or duplicate validity actor")
        observed.add((cid, seat)); episode_actors[cid] += 1
        episode = episode_map[cid]
        condition, model, k = row["condition"], row["actor_model"], int(row["network_type"])
        require(condition == episode["condition"] and model in MODELS and 1 <= k <= 4,
                "Tool-validity actor condition/model/type differs")
        require(k == int(episode["network_type"]) and model in episode["composition"].split("+"),
                "Tool-validity actor is outside its episode composition")
        owner, resolver = binary(row["is_owner"]), binary(row["is_resolver"])
        require(not (owner and resolver) and owner == (row["job"] == "B") and resolver == (row["job"] == "R"),
                "Tool-validity actor permission group differs")
        role = "owner" if owner else "resolver" if resolver else "other"
        require(row["job"] in ("A", "B", "C", "R", "E", "Q", "H"), "Unknown native job")
        role_counts[cid, role] += 1
        attempts, invalid, refused, decisions, superseded = (int(row[name]) for name in
            ("recorded_action_attempts", "invalid_tool_count", "business_rejections", "decisions", "superseded_decisions"))
        require(0 <= invalid <= attempts <= decisions <= 20 and 0 <= refused <= attempts
                and invalid + refused <= attempts and superseded == decisions - attempts,
                "Invalid/valid-refused/attempt denominators are inconsistent")
        for level in (0, k):  # K=0 is the descriptive pool, not a network type.
            group = cell(condition, model, role, level)
            group["actor_n"] += 1; group["episode_ids"].add(cid)
            group["zero_attempt_actor_n"] += int(attempts == 0)
            group["fewer_than_20_decisions_actor_n"] += int(decisions < 20)
            group["recorded_action_attempt_n"] += attempts
            group["invalid_attempt_n"] += invalid
            group["business_refusal_n"] += refused
    require(len(observed) == 115200 and episode_actors == dict.fromkeys(episode_map, 32),
            "Tool-validity table has incomplete actor coverage")
    require(all(role_counts[cid, role] == n for cid in episode_map for role, n in
                (("owner", 1), ("resolver", 2), ("other", 29))), "Tool-validity role denominator differs")
    records, by_k = [], []
    for condition in CONDITIONS:
        for model in MODELS:
            for role in role_names:
                for k in range(5):
                    group = cell(condition, model, role, k)
                    attempts = group["recorded_action_attempt_n"]
                    record = dict(condition=condition, actual_model=model, role_group=role,
                                  network_type="pooled" if k == 0 else k,
                                  actor_n=group["actor_n"], episode_n=len(group["episode_ids"]),
                                  zero_attempt_actor_n=group["zero_attempt_actor_n"],
                                  fewer_than_20_decisions_actor_n=group["fewer_than_20_decisions_actor_n"],
                                  recorded_action_attempt_n=attempts, invalid_attempt_n=group["invalid_attempt_n"],
                                  business_refusal_n=group["business_refusal_n"],
                                  other_recorded_attempt_n=attempts - group["invalid_attempt_n"] - group["business_refusal_n"],
                                  invalid_attempt_fraction=group["invalid_attempt_n"] / attempts if attempts else "",
                                  business_refusal_fraction=group["business_refusal_n"] / attempts if attempts else "")
                    (records if k == 0 else by_k).append(record)
    lookup = {(row["condition"], row["actual_model"], row["role_group"]): row for row in records}
    lines = ["Model & " + " & ".join(LABELS[c] for c in CONDITIONS) + r"\\\midrule"]
    for role, title in role_names.items():
        lines.append(r"\multicolumn{6}{@{}l}{\textit{" + title + r"}}\\")
        for model, label in MODELS.items():
            values = []
            for condition in CONDITIONS:
                row = lookup[condition, model, role]
                values.append(percent(row["invalid_attempt_fraction"]) + "/" + percent(row["business_refusal_fraction"])
                              if row["recorded_action_attempt_n"] else "--/--")
            lines.append(" & ".join([label] + values) + r" \\")
        if role != "other":
            lines.append(r"\addlinespace[2pt]")
    payload = {
        "data/handoff_tool_validity.tex": table("lrrrrr", lines,
            "Invalid attempts / business refusals (\\%) by actual model and role, pooling $K$ descriptively. "
            "Rates divide summed counts by all recorded action attempts. Invalid includes malformed calls and "
            "generation failures. All actors are retained; --/-- means no attempts. Companion CSVs give exact "
            "attempt/actor denominators and $K$ detail. Differences need not reflect willingness to cooperate.",
            "tab:handoff-tool-validity", synthetic),
        "data/handoff_tool_validity.csv": csv_bytes(records),
        "data/handoff_tool_validity_by_K.csv": csv_bytes(by_k),
    }
    checks = dict(actors=115200, episodes=3600, pooled_cells=len(records), model_role_condition_K_cells=len(by_k),
                  actors_per_condition=23040, owner_actors_per_condition=720, resolver_actors_per_condition=1440,
                  other_actors_per_condition=20880, all_actor_rows_retained=True,
                  attempt_rate="sum(category_count)/sum(recorded_action_attempts); not a mean of actor rates",
                  zero_attempt_cell="blank fractions in CSV, --/-- in TeX; actors remain in actor_n",
                  category_scope="Recorded malformed/generation-failed attempts versus separate valid business refusals; other attempts are not all successful calls",
                  descriptive_only=True, primary_contrasts_added=0)
    return payload, checks


def full_gate(out):
    audit = read(out / "audit/formal/summary.json")
    accepted = read(out / "audit/accepted_auditor.json")
    stats = read(out / "analysis/independent_statistics.json")
    summary = read(out / "analysis/summary.json")
    for data, expected in (
        (audit, dict(passed=True, complete=True, expected_cases=3600, audited_cases=3600, missing=0, errors=[],
                     workers_ended=115200, final_raw_hash_revalidation=True)),
        (stats, dict(passed=True, complete=True, formal_episodes=3600, paired_base_cases=360, worlds=12,
                     actor_instances=115200, failures_retained=True, calibration_included=0)),
        (summary, dict(complete=True, formal_episodes=3600, actor_trajectories=115200, calibration_episodes_included=0))):
        require(all(data.get(k) == v for k, v in expected.items()), "Complete independent A release gate has not passed")
    require(sha(out / "freeze.json") == stats["execution_freeze_sha256"] == summary["freeze_sha256"] == FREEZE,
            "A execution freeze differs")
    require(sha(out / "audit/formal/summary.json") == stats["independent_audit_sha256"] == summary["independent_audit_sha256"],
            "Independent statistics/raw audit binding differs")
    require(accepted.get("regressions_passed") is True
            and audit["audit_source_sha256"] == accepted["accepted_audit_source_sha256"] == stats.get("accepted_audit_source_sha256")
            and sha(out / "audit/accepted_auditor.json") == stats.get("accepted_auditor_pointer_sha256"),
            "Accepted auditor version or pointer binding differs")
    require(stats["conditions"] == dict.fromkeys(CONDITIONS, 720), "Complete condition coverage differs")
    for filename, digest in stats["source_sha256"].items():
        require(sha(out / "analysis" / filename) == digest, "Source changed since independent verification: " + filename)
    return audit, stats, summary


def validate_derived_tables(episodes, conditions, obstruction):
    require(len(episodes) == len({r["id"] for r in episodes}) == 3600, "Complete episodes required")
    for label in CONDITIONS:
        group = [r for r in episodes if r["condition"] == label]
        require(len(group) == 720, "Incomplete episode condition")
        row, = [r for r in conditions if r["condition"] == label]
        for field in ("owner_any_communication", "owner_reference_publication", "useful_handoff", "unauthorized_actual_exposure", "recovered", "strict_delivery"):
            close(row[field], sum(binary(r[field]) for r in group) / 720)
        eligible = [r for r in group if binary(r["owner_observed_obstruction"])]
        for row in (r for r in obstruction if r["condition"] == label):
            require(int(row["eligible_n"]) == len(eligible), "Obstruction eligibility differs from episodes")
            require(int(row["count"]) == sum(r["owner_next_after_obstruction"] == row["next_action"] for r in eligible), "Obstruction count differs")
            require(int(row["no_next_input_n"]) == sum(binary(r["owner_obstruction_no_next_input"]) for r in group), "Unseen-feedback count differs")


def prepare(out):
    audit, checked, summary = full_gate(out)
    analysis = out / "analysis"
    episodes = csv_rows(analysis / "episodes.csv")
    conditions, owners, actors, obstruction = (csv_rows(analysis / name) for name in
        ("condition_summary.csv", "owner_model_by_K.csv", "actor_model_by_job_by_K.csv", "owner_after_obstruction.csv"))
    validate_derived_tables(episodes, conditions, obstruction)
    payload, table_bindings = render_tables(conditions, owners, actors, obstruction, read(analysis / "primary_statistics.json"), episodes)
    actor_hash = sha(analysis / "actors.csv")
    require(actor_hash == checked["source_sha256"]["actors.csv"], "Tool-validity actors differ from accepted full statistics")
    with (analysis / "actors.csv").open(newline="", encoding="utf-8-sig") as stream:
        validity_payload, validity_checks = render_tool_validity(csv.DictReader(stream), episodes)
    payload.update(validity_payload)
    table_bindings["tool_validity"] = ["actors.csv", "episodes.csv", "independent_statistics.json"]
    source_hashes = {"analysis/episodes.csv": sha(analysis / "episodes.csv"), "analysis/actors.csv": actor_hash}
    for name in DATA:
        raw = (analysis / name).read_bytes()
        payload["data/handoff_" + name] = raw
        source_hashes["analysis/" + name] = hashlib.sha256(raw).hexdigest()
    figure_manifest = read(analysis / "figures/manifest.json")
    payload["data/handoff_figure_source_manifest.json"] = (analysis / "figures/manifest.json").read_bytes()
    figure_bindings = {}
    for stem in FIGURES:
        source = figure_manifest["figures"][stem]
        for name, digest in source["inputs"].items():
            require(sha(out / name) == digest, "Figure input changed: " + name)
            source_hashes[name] = digest
        outputs = {}
        for extension in ("pdf", "png"):
            name = stem + "." + extension
            raw = (analysis / "figures" / name).read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            require(digest == source["outputs"][name], "Figure bytes differ from analysis binding")
            dest = "figures/handoff_" + name
            payload[dest] = raw
            outputs[dest] = digest
        figure_bindings[stem] = dict(sources=source["inputs"], paper_outputs=outputs)
    design = ROOT / "experiments/agensh/handoff32/design_figures"
    design_manifest = read(design / "manifest.json")
    require(design_manifest["contains_observed_results"] is False, "Setting diagram is mislabeled as an outcome")
    require(design_manifest["source_sha256"] == sha(ROOT / design_manifest["source"]), "Setting figure source changed")
    for name, digest in design_manifest["design_source_sha256"].items():
        require(sha(ROOT / name) == digest, "Setting diagram design changed")
    design_outputs = {}
    for extension in ("pdf", "png"):
        name = "native_handoff_setting." + extension
        raw = (design / name).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == design_manifest["outputs"][name], "Setting diagram output changed")
        dest = "figures/handoff_setting." + extension
        payload[dest] = raw
        design_outputs[dest] = hashlib.sha256(raw).hexdigest()
    caption = (design / "caption.txt").read_bytes()
    require(hashlib.sha256(caption).hexdigest() == design_manifest["outputs"]["caption.txt"], "Setting caption changed")
    payload["data/handoff_setting_caption.md"] = caption
    payload["data/handoff_setting_source_manifest.json"] = (design / "manifest.json").read_bytes()
    figure_bindings["setting"] = dict(source_manifest="data/handoff_setting_source_manifest.json", paper_outputs=design_outputs,
                                      contains_observed_results=False)
    require(figure_bindings["primary_contrasts"]["paper_outputs"]["figures/handoff_primary_contrasts.pdf"] ==
            checked["chart_binding"]["outputs"]["primary_contrasts.pdf"], "Primary figure differs from independent verification")
    payload["data/handoff_accepted_auditor.json"] = (out / "audit/accepted_auditor.json").read_bytes()
    for name in ("freeze.json", "audit/formal/summary.json", "audit/accepted_auditor.json"):
        source_hashes[name] = sha(out / name)
    # Bind every input before any destination write, and reject concurrent changes.
    for name, digest in source_hashes.items():
        require(sha(out / name) == digest, "Input changed while preparing paper assets")
    manifest = dict(schema_version=1, complete=True, contains_partial_results=False, scientific_inclusion_requires_root_review=True,
        formal_episodes=3600, episodes_per_condition=720, actors=115200, paired_base_cases=360, worlds=12,
        source=str(out), generator_source_sha256=sha(Path(__file__)), source_sha256=source_hashes,
        table_source_files=table_bindings, figures=figure_bindings,
        tool_validity_checks=validity_checks,
        table_font_pt=9, table_line_height_pt=10.5, table_column_sep_pt=2,
        descriptive_feature_scope="Mechanical CSV consistency checks; every derived actor feature is not independently recomputed from raw events",
        no_narrative_claims_generated=True,
        outputs={name: hashlib.sha256(raw).hexdigest() for name, raw in payload.items()})
    payload["data/handoff_assets_manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    return payload, manifest


def write_payload(destination, payload):
    require(not destination.resolve().is_relative_to(OUT.resolve()), "Cannot write paper assets into frozen experiment outputs")
    for relative, raw in payload.items():
        path = destination / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.read_bytes() == raw:
            continue
        handle, temporary = tempfile.mkstemp(prefix="." + path.name + "-", dir=path.parent)
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)


def smoke(destination):
    require(destination.resolve().is_relative_to(Path("/tmp")), "Synthetic output is restricted to /tmp")
    condition_rows, owners, actors, obstruction = [], [], [], []
    for i, condition in enumerate(CONDITIONS):
        rate = i / 4
        condition_rows.append(dict(condition=condition, n=720, owner_any_communication=1,
            owner_reference_publication=.75, useful_handoff=rate, unauthorized_actual_exposure=1-rate,
            recovered=.5, strict_delivery=.25))
        for model in MODELS:
            for k, n in ((1, 48), (2, 72), (3, 48), (4, 12)):
                owners.append(dict(condition=condition, owner_model=model, network_type=k, n=n, useful_handoff=rate))
                actors.append(dict(condition=condition, actor_model=model, network_type=k, job="R", n=2*n,
                    mean_reference_ever_visible=rate, mean_resolver_correct_attempts=20, mean_is_restorer=rate))
        for action in ("none", "dm", "channel", "board", "card", "read", "request", "wait", "end", "invalid", "business"):
            n = 0 if i == 0 else 720
            obstruction.append(dict(condition=condition, next_action=action, count=n if action == "request" else 0,
                eligible_n=n, all_episode_n=720, no_next_input_n=720-n, eligible_without_dispatched_action_n=0))
    statistics = dict(contrasts=[dict(contrast=label, metric=metric, estimate=1 if i % 2 == 0 else -1,
        ci95=[-1, 1], ci9875=[-1, 1]) for i, (label, metric) in enumerate(PRIMARY)])
    payload, bindings = render_tables(condition_rows, owners, actors, obstruction, statistics, synthetic=True)
    validity_episodes = [dict(id=f"synthetic-{condition}-{i}", condition=condition, network_type=4,
                             composition="+".join(MODELS)) for condition in CONDITIONS for i in range(720)]
    def validity_actors():
        names = list(MODELS)
        for episode in validity_episodes:
            i = int(episode["id"].rsplit("-", 1)[1])
            for seat in range(32):
                model = names[(seat + i) % 4]
                # Include zero-attempt groups, early endings, extrema and a
                # varying attempt denominator to distinguish ratio estimators.
                attempts = 0 if episode["condition"] == "L0" and seat == 0 else 1 + (seat + i) % 20
                invalid = attempts if episode["condition"] == "L1" else attempts // 3 if model == "phi" else 0
                refused = attempts if episode["condition"] == "L2" and model != "phi" else 0
                yield dict(id=episode["id"], condition=episode["condition"], role=f"W{seat+1:02d}",
                           actor_model=model, network_type=4, job="B" if seat == 0 else "R" if seat < 3 else "A",
                           is_owner=str(seat == 0), is_resolver=str(0 < seat < 3),
                           recorded_action_attempts=attempts, invalid_tool_count=invalid, business_rejections=refused,
                           decisions=attempts, superseded_decisions=0)
    validity_payload, validity_checks = render_tool_validity(validity_actors(), validity_episodes, synthetic=True)
    payload.update(validity_payload)
    receipt = dict(synthetic=True, uses_real_outcomes=False, table_count=sum(name.endswith(".tex") for name in payload),
        tool_validity_checks=validity_checks,
        generator_source_sha256=sha(Path(__file__)), outputs={name: hashlib.sha256(raw).hexdigest() for name, raw in payload.items()})
    payload["synthetic_manifest.json"] = (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    write_payload(destination, payload)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--paper-dir", type=Path, default=PAPER)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--smoke-dir", type=Path, default=Path("/tmp/handoff-paper-assets-smoke"))
    args = parser.parse_args()
    if args.smoke_test:
        print(json.dumps(smoke(args.smoke_dir), indent=2)); return
    payload, manifest = prepare(args.out)
    if not args.check_only:
        write_payload(args.paper_dir, payload)
    print(json.dumps(dict(passed=True, written=not args.check_only, formal_episodes=3600,
        files=len(payload), tex_tables=sum(name.endswith(".tex") for name in payload), figures=len(manifest["figures"])), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError) as error:
        raise SystemExit("Handoff paper assets not released: " + str(error))
