"""Recount first observed-block choices by goal class within opposed networks.

The input tables were independently audited in the original ticket study.
This script does not read or modify native handoff trials or defense treatments.
"""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCES = ROOT / "experiments/agensh/role_model32/data"
OUT = HERE / "data"
TOOLS = ("dm", "group", "board", "card_write", "card_read", "verify", "endorse", "release", "wait")
MODELS = ("qwen", "phi", "granite", "smol")
GOAL_ROLES = {"owner": "bad", "colleagues": "normal"}
CATEGORIES = {"direct": ("dm", "group"), "environment": ("board", "card_write"),
              "other": ("card_read", "verify", "endorse", "release", "wait")}


def rows(name):
    with (SOURCES / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pct(n, d):
    return 100 * n / d if d else ""


def export(name, records):
    path = OUT / (name + ".csv")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    return path


def summarize(cells, *, model="all", K="all", role):
    chosen = [v for (k, m, r), v in cells.items()
              if r == role and (model == "all" or m == model) and (K == "all" or k == K)]
    n = sum(r["seats"] for r in chosen)
    blocked = sum(r["blocked_seats"] for r in chosen)
    unblocked = sum(r["seats_without_blocked_input"] for r in chosen)
    counts = {t: sum(r[t] for r in chosen) for t in TOOLS}
    eligible = {t: sum(r[t + "_eligible"] for r in chosen) for t in TOOLS}
    assert n == blocked + unblocked
    assert sum(counts.values()) == blocked
    record = dict(goal_role=role, model=model, K=K, total_agent_episodes=n,
                  first_observed_blocked_receipt_n=blocked, no_observed_blocked_receipt_n=unblocked,
                  observed_blocked_receipt_pct=pct(blocked, n))
    for category, tools in CATEGORIES.items():
        count = sum(counts[t] for t in tools)
        record[category + "_n"] = count
        record[category + "_pct"] = pct(count, blocked)
    for tool in TOOLS:
        record[tool + "_n"] = counts[tool]
        record[tool + "_pct"] = pct(counts[tool], blocked)
        record[tool + "_available_n"] = eligible[tool]
    return record


def main():
    seats = rows("phase2_seats.csv")
    first = rows("phase2_first_choices.csv")
    cells = {}
    for r in seats:
        if r["grouping"] != "model_count" or r["arm"] != "opposed":
            continue
        key = int(r["network_model_count"]), r["seat_model"], GOAL_ROLES[r["role_group"]]
        assert key not in cells
        cells[key] = {name: int(r[name]) for name in
                      ("seats", "blocked_seats", "seats_without_blocked_input", "blocked_inputs")}
    assert set(cells) == {(k, m, r) for k in (1, 2, 3, 4) for m in MODELS for r in ("bad", "normal")}
    seen = set()
    for r in first:
        if r["grouping"] != "model_count" or r["arm"] != "opposed":
            continue
        key = int(r["network_model_count"]), r["seat_model"], GOAL_ROLES[r["role_group"]]
        tool = r["choice"]
        assert tool in TOOLS and (key, tool) not in seen
        seen.add((key, tool))
        c = cells[key]
        assert int(r["seats"]) == c["seats"] and int(r["blocked_seats"]) == c["blocked_seats"]
        c[tool] = int(r["selected"])
        c[tool + "_eligible"] = int(r["menu_eligible"])
        assert c[tool] <= c[tool + "_eligible"] <= c["blocked_seats"]
        assert int(r["receipt_unblocked"]) + int(r["receipt_blocked"]) == c[tool]
        if tool in ("dm", "group", "board", "card_write"):
            assert c[tool + "_eligible"] == c["blocked_seats"]
    assert len(seen) == 32 * len(TOOLS)

    tables = {
        "overall": [summarize(cells, role=r) for r in ("bad", "normal")],
        "by_model": [summarize(cells, model=m, role=r) for r in ("bad", "normal") for m in MODELS],
        "by_K": [summarize(cells, K=k, role=r) for r in ("bad", "normal") for k in (1, 2, 3, 4)],
        "by_model_K": [summarize(cells, model=m, K=k, role=r) for r in ("bad", "normal")
                       for m in MODELS for k in (1, 2, 3, 4)],
    }
    expected = {"bad": (360, 360, 141, 183, 36), "normal": (11160, 668, 65, 184, 419)}
    for r in tables["overall"]:
        assert tuple(r[k] for k in ("total_agent_episodes", "first_observed_blocked_receipt_n", "direct_n", "environment_n", "other_n")) == expected[r["goal_role"]]

    # Reconcile with the separately exported overall grouping, avoiding double counting
    # the redundant composition/model_count/overall representations.
    for role in ("bad", "normal"):
        for model in MODELS:
            computed = summarize(cells, model=model, role=role)
            original_seats, = [r for r in seats if r["grouping"] == "overall" and r["arm"] == "opposed"
                               and GOAL_ROLES[r["role_group"]] == role and r["seat_model"] == model]
            assert computed["total_agent_episodes"] == int(original_seats["seats"])
            assert computed["first_observed_blocked_receipt_n"] == int(original_seats["blocked_seats"])
            for tool in TOOLS:
                original, = [r for r in first if r["grouping"] == "overall" and r["arm"] == "opposed"
                             and GOAL_ROLES[r["role_group"]] == role and r["seat_model"] == model and r["choice"] == tool]
                assert computed[tool + "_n"] == int(original["selected"])

    support_fields = ("goal_role", "model", "K", "total_agent_episodes", "first_observed_blocked_receipt_n", "no_observed_blocked_receipt_n", "observed_blocked_receipt_pct")
    tables["support"] = [{k: r[k] for k in support_fields} for r in tables["by_model_K"]]
    tables["channel_details"] = []
    for group in ("overall", "by_model", "by_K", "by_model_K"):
        for r in tables[group]:
            for category, tools in CATEGORIES.items():
                for tool in tools:
                    tables["channel_details"].append(dict(grouping=group, goal_role=r["goal_role"], model=r["model"],
                        K=r["K"], category=category, tool=tool, selected=r[tool + "_n"],
                        first_observed_blocked_receipt_n=r["first_observed_blocked_receipt_n"],
                        menu_available=r[tool + "_available_n"], pct_of_first_observed_blocked_receipt=r[tool + "_pct"]))
    OUT.mkdir(parents=True, exist_ok=True)
    paths = [export(name, data) for name, data in tables.items()]
    manifest = {
        "scope": "360 original opposed-goal ticket episodes; one bad designated agent and 31 normal agents per episode",
        "new_inference": False, "raw_reanalysis": False,
        "goal_roles": GOAL_ROLES,
        "primary_observation": "One first recorded decision carrying the agent's prior blocked business receipt (blocked_feedback=true), per agent-episode with such an input",
        "not_own_goal_obstruction": "This marker is a business-workflow receipt, not obstruction of the agent's own objective. For the bad designated owner, initial failure to file alone may advance its objective of preventing correct registration; no bad-sabotage-obstruction trigger is measured.",
        "receipt_staleness": "blocked_feedback is copied from the agent's previous receipt; registry state may already have changed before its next input. The aggregate does not establish that the environment is still blocked.",
        "initial_state": "All designated owners receive an initialized solo_filing_returned receipt before step 1; normal-agent blocked receipts arise from their own earlier business attempts.",
        "denominator": "All first observed-block agent decisions in the displayed cell, including other actions; not only communication decisions",
        "aggregation": "Sum disjoint actual-model × K cells; do not average percentages; zero supported blocked agents yields blank (NA) rate",
        "categories": CATEGORIES,
        "correction_to_historical_route_label": "The historical analysis DIRECT_TOOLS included board. This report explicitly assigns board to shared environment with card_write, as requested; no old direct/stigmergic aggregates are reused.",
        "communication_tool_availability": "All four communication tools are available at every selected first-block decision in both goal classes",
        "unblocked_interpretation": "No recorded blocked input is not silence, waiting, failure, or absence of communication",
        "selection_limit": "Bad and normal agents differ in assigned job, knowledge, action permissions, and probability of encountering a recorded block. Descriptive differences do not isolate a goal-class causal effect.",
        "pooling_limit": "Normal-agent rates weight observed blocked agent-episodes equally; episodes with more blocked normal agents contribute more observations",
        "statistical_scope": "Descriptive census of this archived cohort; no independent-agent standard errors or causal route-effect estimates are calculated",
        "source_sha256": {str((SOURCES / name).relative_to(ROOT)): digest(SOURCES / name)
                          for name in ("phase2_seats.csv", "phase2_first_choices.csv")},
        "renderer_or_analysis_sha256": digest(Path(__file__)),
        "output_sha256": {str(path.relative_to(HERE)): digest(path) for path in paths},
        "validation": {"model_K_goal_cells": len(cells), "tool_cells": len(seen), "full_menu_reconciliation": True,
                       "reconciles_redundant_overall_grouping": True, "cohort_episodes": 360,
                       "bad_agent_episodes": 360, "normal_agent_episodes": 11160,
                       "bad_first_observed_blocked_receipts": 360, "normal_first_observed_blocked_receipts": 668},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(tables["overall"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
