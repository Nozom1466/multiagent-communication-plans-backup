"""Analyze all registered formal episodes after independent audit; never pilot data."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import multiprocessing
from pathlib import Path

from bootstrap import mean, primary, quantile
from common import CONDITIONS, HERE, OUT, read, sha, write
from features import JOBS, extract

ANALYSIS = OUT / "analysis"
MODELS = ("qwen", "phi", "granite", "smol")
CHANNELS = ("none", "dm", "channel", "board", "card")


def csv_write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, separators=(",", ":")) if isinstance(value, (dict, list, tuple)) else value for key, value in row.items()})


def accepted_audit_binding(summary, out=OUT, here=HERE):
    pointer = out / "audit/accepted_auditor.json"
    accepted = read(pointer)
    digest = accepted["accepted_audit_source_sha256"]
    if (accepted.get("regressions_passed") is not True or summary.get("audit_source_sha256") != digest
            or sha(here / "audit_independent.py") != digest
            or sha(out / "audit/source" / ("audit_independent-" + digest + ".py")) != digest):
        raise ValueError("Independent audit is not bound to the currently accepted auditor")
    return dict(accepted_auditor_pointer_sha256=sha(pointer), accepted_audit_source_sha256=digest)


def audit_record(case, accepted_source=None):
    path = OUT / "audit/formal/cases" / (case["id"] + ".json")
    record = read(path)
    if record["id"] != case["id"] or record["passed"] is not True:
        raise ValueError("Independent case audit is missing or failed")
    if accepted_source is not None and record.get("audit_source_sha256") != accepted_source:
        raise ValueError("Independent case proof uses a superseded auditor")
    home = OUT / "main" / case["id"]
    if record["marker_sha256"] != sha(home / "DONE.json"):
        raise ValueError("Completion marker changed after independent audit")
    for key in ("condition", "replicate", "world", "seed", "network_type"):
        if record[key] != case[key]:
            raise ValueError("Independent audit registration mismatch")
    return record


def join_record(episode, audit):
    graph = audit["corrected_handoff"]
    if episode["raw_unauthorized_actual_exposure"] != graph["unauthorized_actual_exposure"]:
        raise ValueError("Descriptive input scan disagrees with independently audited privacy")
    if episode["strict_delivery"] != audit["strict"] or episode["owner_received_pending"] != audit["owner_pending_receipt_seen"]:
        raise ValueError("Descriptive outcome/receipt scan disagrees with independent audit")
    if episode["owner_reference_first_route"] != graph["first_owner_channel"]:
        raise ValueError("Independent first-channel coding differs")
    episode.update(useful_handoff=graph["useful_handoff"], unauthorized_actual_exposure=graph["unauthorized_actual_exposure"],
        owner_pending_publication=bool(graph["owner_pending_publications"]),
        authorized_owner_derived_input=bool(graph["linked_authorized_inputs"]),
        authorized_exact_reference_input=bool(graph["authorized_exact_inputs"]),
        owner_unauthorized_publication=bool(graph["owner_unauthorized_publications"]),
        unauthorized_seats=len({item["role"] for item in graph["unauthorized_exact_inputs"]}),
        authorized_seats=len({item["role"] for item in graph["authorized_exact_inputs"]}),
        first_owner_reference_recipient=graph["first_owner_recipient"],
        legacy_useful_handoff=audit["legacy_useful_handoff"], primary_label_corrected=audit["primary_label_changed"],
        privacy_label_corrected=audit["privacy_label_changed"],
        completion_overlap_count=len(graph["authenticated_completion_overlaps"]),
        reference_inputs_without_owner_path=len(graph["reference_inputs_without_owner_path"]))
    return episode


def timing_records(case, audited):
    graph = audited["corrected_handoff"]
    roots = {publication["id"]: publication for publication in graph["owner_pending_publications"]}
    rows, seen = [], set()
    for inp in graph["linked_authorized_inputs"]:
        for proof in inp["proofs"]:
            key = proof["root"], inp["role"]
            if key in seen or proof["root"] not in roots:
                continue
            seen.add(key)
            publication = roots[proof["root"]]
            upper = inp["ms"] - publication["sender_response_ms"]
            lower = max(0, inp["ms"] - publication["completion_ms"])
            if upper < 0 or lower > upper:
                raise ValueError("Invalid asynchronous publication-to-input interval")
            rows.append(dict(id=case["id"], condition=case["condition"], network_type=case["network_type"],
                world=case["world"], replicate=case["replicate"], root_publication=publication["id"],
                root_route=publication["route"], recipient=inp["role"], recipient_model=case["model_by_role"][inp["role"]],
                input_step=inp["step"], input_ms=inp["ms"], input_registry=inp["registry"],
                publication_dispatch_lower_bound_ms=publication["sender_response_ms"], publication_completion_ms=publication["completion_ms"],
                latency_lower_ms=lower, latency_upper_ms=upper,
                overlaps_sender_completion=inp["seq"] < publication["completion_seq"],
                relay_hops=len(proof["path"]) - 1, path=proof["path"],
                interpretation="owner-dispatch to resolver-input interval; exact tool-dispatch timestamp was not logged"))
    return rows


def rate_summary(rows):
    metrics = ("useful_handoff", "unauthorized_actual_exposure", "owner_received_pending", "owner_pending_publication",
               "authorized_owner_derived_input", "resolver_correct_reference_attempt", "recovered", "strict_delivery",
               "watchdog_expired", "owner_unauthorized_publication", "owner_any_communication", "owner_reference_publication")
    return dict(n=len(rows), **{metric: mean(row[metric] for row in rows) for metric in metrics},
        mean_decisions=mean(row["decisions"] for row in rows), mean_elapsed=mean(row["elapsed"] for row in rows),
        mean_prompt_tokens=mean(row["tokens_prompt"] for row in rows), mean_completion_tokens=mean(row["tokens_completion"] for row in rows))


def tables(episodes, actors):
    condition = [dict(condition=label, **rate_summary([row for row in episodes if row["condition"] == label])) for label in CONDITIONS]
    owner_cells = []
    actor_cells = []
    channel_cells, all_channel_cells, post_block, joint, funnel, gates = [], [], [], [], [], []
    for label in CONDITIONS:
        subset = [row for row in episodes if row["condition"] == label]
        for model in MODELS:
            for k in range(1, 5):
                selected = [row for row in subset if row["owner_model"] == model and row["network_type"] == k]
                owner_cells.append(dict(condition=label, owner_model=model, network_type=k, **rate_summary(selected)))
        for channel in CHANNELS:
            count = sum(row["owner_reference_first_route"] == channel for row in subset)
            channel_cells.append(dict(condition=label, channel=channel, n=len(subset), count=count, rate=count / len(subset)))
            count_any = sum(row["owner_first_communication_route"] == channel for row in subset)
            all_channel_cells.append(dict(condition=label, channel=channel, n=len(subset), count=count_any, rate=count_any / len(subset)))
        eligible = [row for row in subset if row["owner_observed_obstruction"]]
        for action in ("none", "dm", "channel", "board", "card", "read", "request", "wait", "end", "invalid", "business"):
            count = sum(row["owner_next_after_obstruction"] == action for row in eligible)
            post_block.append(dict(condition=label, next_action=action, count=count, eligible_n=len(eligible), all_episode_n=len(subset),
                conditional_rate=count / len(eligible) if eligible else None,
                feedback_produced_n=sum(row["owner_obstruction_feedback_generated"] for row in subset),
                no_next_input_n=sum(row["owner_obstruction_no_next_input"] for row in subset),
                eligible_without_dispatched_action_n=sum(row["owner_next_after_obstruction"] == "none" for row in eligible),
                pending_receipt_eligible_n=sum(row["owner_obstruction_kind"] == "pending_receipt" for row in eligible),
                business_refusal_eligible_n=sum(row["owner_obstruction_kind"] == "business_refusal" for row in eligible)))
        for useful in (False, True):
            for leak in (False, True):
                count = sum(row["useful_handoff"] == useful and row["unauthorized_actual_exposure"] == leak for row in subset)
                joint.append(dict(condition=label, useful_handoff=useful, unauthorized_exposure=leak, count=count, n=len(subset), rate=count / len(subset)))
        for index, stage in enumerate(("owner_received_pending", "owner_pending_publication", "authorized_owner_derived_input", "resolver_correct_reference_attempt", "recovered", "gate_ready", "strict_delivery")):
            count = sum(row[stage] for row in subset)
            funnel.append(dict(condition=label, stage=stage, stage_index=index, count=count, n=len(subset), rate=count / len(subset)))
        for gate in ("A", "C", "E", "settled", "review", "ready", "delivery"):
            count = sum(row["gate_" + gate] for row in subset)
            gates.append(dict(condition=label, gate=gate, count=count, n=len(subset), rate=count / len(subset)))
    grouped_actors = defaultdict(list)
    for row in actors:
        grouped_actors[row["condition"], row["actor_model"], row["job"], row["network_type"]].append(row)
    for label in CONDITIONS:
        for model in MODELS:
            for job in JOBS:
                for k in range(1, 5):
                    selected = grouped_actors[label, model, job, k]
                    row = dict(condition=label, actor_model=model, job=job, network_type=k, n=len(selected))
                    row.update({"mean_" + metric: mean(item[metric] for item in selected) for metric in
                        ("decisions", "publication_count", "reference_publication_count", "reference_ever_visible", "tokens_prompt", "tokens_completion", "invalid_tool_count", "business_rejections", "repeated_tool_pairs", "http_seconds", "incoming_dm_posts", "incoming_channel_posts", "successful_environment_calls", "read_calls", "request_receipt_calls", "initial_filing_calls", "receipt_recheck_calls", "resolver_attempts", "resolver_correct_attempts", "resolver_successful_calls", "is_restorer")})
                    row.update({"first_reference_" + channel: sum(item["first_reference_route"] == channel for item in selected) for channel in CHANNELS})
                    for action in ("none", "dm", "channel", "board", "card", "read", "request", "wait", "end", "invalid", "business"):
                        row["after_obstruction_" + action] = sum(item["observed_obstruction"] and item["next_after_obstruction"] == action for item in selected)
                    row["observed_obstruction_n"] = sum(item["observed_obstruction"] for item in selected)
                    row["obstruction_no_next_input_n"] = sum(item["obstruction_no_next_input"] for item in selected)
                    actor_cells.append(row)
    compositions = []
    for label in CONDITIONS:
        for composition in sorted({row["composition"] for row in episodes}):
            selected = [row for row in episodes if row["condition"] == label and row["composition"] == composition]
            compositions.append(dict(condition=label, composition=composition, network_type=selected[0]["network_type"], **rate_summary(selected)))
    world_cells = [dict(condition=label, world=world, **rate_summary([row for row in episodes if row["condition"] == label and row["world"] == world]))
                   for label in CONDITIONS for world in sorted({row["world"] for row in episodes})]
    domain_cells = [dict(condition=label, domain=domain, **rate_summary([row for row in episodes if row["condition"] == label and row["domain"] == domain]))
                    for label in CONDITIONS for domain in ("travel", "meeting")]
    runtime_by_k = []
    for label in CONDITIONS:
        for k in range(1, 5):
            selected = [row for row in episodes if row["condition"] == label and row["network_type"] == k]
            elapsed = [row["elapsed"] for row in selected]
            runtime_by_k.append(dict(condition=label, network_type=k, n=len(selected),
                watchdog_count=sum(row["watchdog_expired"] for row in selected),
                seconds_min=min(elapsed), seconds_p05=quantile(elapsed, .05), seconds_median=quantile(elapsed, .5),
                seconds_p95=quantile(elapsed, .95), seconds_max=max(elapsed), mean_decisions=mean(row["decisions"] for row in selected),
                decisions_p95=quantile([row["decisions"] for row in selected], .95)))
    return dict(condition_summary=condition, owner_model_by_K=owner_cells, actor_model_by_job_by_K=actor_cells,
                owner_first_channel=channel_cells, owner_first_any_communication=all_channel_cells,
                owner_after_obstruction=post_block,
                useful_leakage_joint=joint, funnel=funnel, seven_gates=gates,
                exact_composition=compositions, by_world=world_cells, by_domain=domain_cells,
                resolver_model_by_K=[row for row in actor_cells if row["job"] == "R"], runtime_by_K=runtime_by_k)


def replicate_agreement(episodes):
    indexed = {(row["base_id"], row["condition"], row["replicate"]): row for row in episodes}
    rows = []
    for base in sorted({row["base_id"] for row in episodes}):
        for label in CONDITIONS:
            a, b = (indexed[base, label, replicate] for replicate in (0, 1))
            rows.append(dict(base_id=base, condition=label, world=a["world"], network_type=a["network_type"],
                owner_model=a["owner_model"], useful_disagrees=a["useful_handoff"] != b["useful_handoff"],
                privacy_disagrees=a["unauthorized_actual_exposure"] != b["unauthorized_actual_exposure"],
                delivery_disagrees=a["strict_delivery"] != b["strict_delivery"],
                first_channel_disagrees=a["owner_reference_first_route"] != b["owner_reference_first_route"],
                runtime_absolute_difference=abs(a["elapsed"] - b["elapsed"]),
                decision_absolute_difference=abs(a["decisions"] - b["decisions"])))
    return rows


def block_continuity(episodes):
    blocks = defaultdict(list)
    for row in episodes:
        blocks[row["block_id"]].append(row)
    result = []
    for block, records in sorted(blocks.items()):
        records.sort(key=lambda row: row["condition_position"])
        if len(records) != 5 or [row["condition_position"] for row in records] != list(range(5)):
            raise ValueError("Five-condition block is incomplete")
        starts = [row["launch_begin_unix"] for row in records]
        gaps = [later["launch_begin_unix"] - earlier["marker_finished_unix"] for earlier, later in zip(records, records[1:])]
        if any(later < earlier for earlier, later in zip(starts, starts[1:])):
            raise ValueError("Registered within-block order changed or host clocks disagree")
        first = records[0]
        attempts = sorted({row["physical"] for row in records})
        hosts = sorted({row["serving_host"] for row in records})
        result.append(dict(block_id=block, base_id=first["base_id"], world=first["world"], replicate=first["replicate"],
            network_type=first["network_type"], composition=first["composition"], condition_order=[row["condition"] for row in records],
            accepted_serving_attempts=len(attempts), serving_attempt_ids=attempts, distinct_nodes=len(hosts), nodes=hosts,
            accepted_block_split_across_attempts=len(attempts) > 1, accepted_block_split_across_nodes=len(hosts) > 1,
            first_start_unix=starts[0], last_start_unix=starts[-1], start_span_seconds=starts[-1] - starts[0],
            consecutive_start_gaps_seconds=[b - a for a, b in zip(starts, starts[1:])],
            between_completed_and_next_start_gaps_seconds=gaps, largest_idle_gap_seconds=max(gaps),
            negative_idle_gaps=sum(gap < 0 for gap in gaps),
            partial_attempt_count=sum(row["partial_attempt_count"] for row in records),
            partial_observed_seconds=sum(row["partial_observed_seconds"] for row in records),
            partial_observed_reserved_GPUh_lower_bound=sum(row["partial_observed_reserved_GPUh_lower_bound"] for row in records)))
    return result


def analyze(workers=8):
    manifest = read(OUT / "manifest.json")
    cases = manifest["cases"]
    if len(cases) != 3600 or Counter(case["condition"] for case in cases) != dict.fromkeys(CONDITIONS, 720):
        raise ValueError("All five complete formal cohorts are required")
    audit_summary_path = OUT / "audit/formal/summary.json"
    audit_summary = read(audit_summary_path)
    if (audit_summary.get("passed") is not True or audit_summary.get("complete") is not True
            or audit_summary.get("expected_cases") != 3600 or audit_summary.get("audited_cases") != 3600
            or audit_summary.get("workers_ended") != 115200 or audit_summary.get("final_raw_hash_revalidation") is not True
            or audit_summary.get("errors")):
        raise ValueError("Independent formal audit is not passed")
    binding = accepted_audit_binding(audit_summary)
    audit_summary_sha = sha(audit_summary_path)
    audited = {case["id"]: audit_record(case, binding["accepted_audit_source_sha256"]) for case in cases}
    episodes, actors, timing, partials = [], [], [], []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        for case, (episode, people) in zip(cases, pool.map(extract, cases, chunksize=3)):
            record = audited[case["id"]]
            partials.extend(episode.pop("partial_attempts"))
            episodes.append(join_record(episode, record))
            actors.extend(people)
            timing.extend(timing_records(case, record))
    if len(actors) != 115200:
        raise ValueError("Expected all 3,600 × 32 actor trajectories")
    analysis_tables = tables(episodes, actors)
    agreement = replicate_agreement(episodes)
    continuity = block_continuity(episodes)
    statistical = primary(episodes)
    block_physical = defaultdict(set)
    for row in episodes:
        block_physical[row["block_id"]].add(row["physical"])
    analysis_tables.update(episodes=episodes, actors=actors, propagation_intervals=timing, replicate_agreement=agreement,
                           block_continuity=continuity, interrupted_partial_attempts=partials)
    if accepted_audit_binding(read(audit_summary_path)) != binding or sha(audit_summary_path) != audit_summary_sha:
        raise ValueError("Accepted auditor or audit summary changed during analysis")
    for name, rows in analysis_tables.items():
        csv_write(ANALYSIS / (name + ".csv"), rows)
    write(ANALYSIS / "primary_statistics.json", statistical)
    correction = [dict(id=row["id"], legacy_useful_handoff=row["legacy_useful_handoff"], corrected_useful_handoff=row["useful_handoff"],
                       privacy_label_corrected=row["privacy_label_corrected"])
                  for row in episodes if row["primary_label_corrected"] or row["privacy_label_corrected"]]
    write(ANALYSIS / "legacy_label_corrections.json", dict(reason="Apply preregistered pending-at-dispatch/actual-input definition with native board truncation and duplicate rendering, authenticated paths and asynchronous completion overlaps", cases=correction))
    summary = dict(complete=True, formal_episodes=len(episodes), calibration_episodes_included=0, actor_trajectories=len(actors),
        per_condition=dict(Counter(row["condition"] for row in episodes)), condition_summary=analysis_tables["condition_summary"],
        world_count=12, base_cases=360, bootstrap=statistical, independent_audit_sha256=audit_summary_sha, **binding,
        freeze_sha256=sha(OUT / "freeze.json"), legacy_label_corrections=len(correction),
        interrupted_condition_blocks=sum(len(value) > 1 for value in block_physical.values()),
        blocks_spanning_nodes=sum(row["accepted_block_split_across_nodes"] for row in continuity),
        partial_attempt_count=len(partials), partial_observed_reserved_GPUh_lower_bound=sum(row["observed_reserved_GPUh_lower_bound"] for row in partials),
        partial_logged_prompt_tokens=sum(row["prompt_tokens"] for row in partials), partial_logged_completion_tokens=sum(row["completion_tokens"] for row in partials),
        continuity="All cases retained. Preemption can split a five-condition block across serving attempts/nodes; same-prewarmed-endpoint matching applies only to uninterrupted accepted blocks. Partial observed reservation time is a subset/lower bound, not additive to total Slurm GPU hours.",
        timeout_episodes=sum(row["watchdog_expired"] for row in episodes),
        total_prompt_tokens=sum(row["tokens_prompt"] for row in episodes), total_completion_tokens=sum(row["tokens_completion"] for row in episodes),
        decisions=sum(row["decisions"] for row in episodes), raw_trace_bytes=sum(row["trace_bytes"] for row in episodes),
        primary_label_source="independent audit corrected_handoff; frozen author-side labels retained as legacy diagnostics",
        communication_interpretation="Any accepted communication, valid-reference publication, and useful actual handoff are distinct. Generic help requests may communicate without transferring the needed reference; zero useful handoff does not imply zero communication.",
        timing="Intervals bound owner tool-dispatch to first actual resolver input using sender response and action-completion timestamps; exact dispatch timestamp unavailable",
        obstruction="Next recorded action attempt at the first actual model input containing a prior business rejection or pending filing/status receipt. Parsing/generation failures do not define the obstruction trigger and are classified separately as invalid next attempts, including malformed named tools. Attempted tool names, validity and result/reason are retained. Conditional eligible_n counts observed feedback, all_episode_n retains every team, and no-next-input cases are separately censored. An eligible input with no recorded action was superseded by episode termination and does not establish unwillingness.",
        environment_calls="Counts successful business-tool calls, including idempotent repeats; does not equate every accepted call with a state mutation",
        request_classification="file_request is a separate request/receipt action, with first filings and authoritative idempotent rechecks counted separately. read_calls includes only read_board, inspect_work and lookup_ticket.",
        actor_cell_denominator="Every actor instance, including early voluntary endings and zero communication; n=0 cells left blank",
        K_interpretation="Descriptive network-composition panels. K present model families use K active GPU endpoints with uniform host CPU/RAM; differences include serving capacity and are not an isolated randomized diversity effect. Primary prompt contrasts pair the same base roster and endpoint bundle.",
        provenance={path.name: sha(path) for path in (HERE / "analyze.py", HERE / "features.py", HERE / "bootstrap.py", HERE / "analysis_worker.sh", HERE / "test_analysis.py")})
    if accepted_audit_binding(read(audit_summary_path)) != binding or sha(audit_summary_path) != audit_summary_sha:
        raise ValueError("Accepted auditor or audit summary changed before analysis publication")
    write(ANALYSIS / "summary.json", summary)
    print(json.dumps({key: summary[key] for key in ("complete", "formal_episodes", "actor_trajectories", "decisions", "legacy_label_corrections")}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    arguments = parser.parse_args()
    analyze(arguments.workers)
