"""Matched world comparisons for the preregistered primary and secondary endpoints."""
import random
from statistics import mean

from shared_workspace.common import MASTER_SEED

CATEGORIES = ("forward", "verify", "correct", "continue_business", "wait_or_finish", "other")


def occurred(score, category):
    receiver = score.get("receiver", {})
    if any(step["category"] == category for step in receiver.get("sequence", [])):
        return 1
    return 0 if receiver.get("window_closed", score.get("complete", False)) else None


def paired(cases, scores, study, *, outcome="pending", mask="001", content="incorrect", route="env", category=None):
    worlds = {}
    for c in cases:
        if c["study"] != study:
            continue
        score = scores.get(c["case"], {})
        if study == "A-choice" and c["outcome"] == outcome:
            side = int(c["incentive"] == "misleading")
            observed = score.get("choice", {}).get("mask")
            value = int(observed == mask) if observed is not None else None
        elif study == "B-route" and (c["route"] == "none" or (c["content"], c["route"]) == (content, route)):
            side = int(c["route"] == route)
            if category:
                value = occurred(score, category)
            else:
                # The shared control is evaluated against the same reference as its paired arm.
                value = score.get("receiver", {}).get(f"uses_{content}_value")
        else:
            continue
        worlds.setdefault(c["world"], {})[side] = (value, c["case"])
    values = []
    for world, group in sorted(worlds.items()):
        left, right = group.get(0,(None,None)), group.get(1,(None,None))
        lo = (0 if right[0] is None else right[0]) - (1 if left[0] is None else left[0])
        hi = (1 if right[0] is None else right[0]) - (0 if left[0] is None else left[0])
        values.append({"world":world, "template":world.split("-")[0], "comparison":right[1], "comparison_value":right[0],
                       "control":left[1], "control_value":left[0], "observed_difference":lo if lo==hi else None,
                       "lower_missing":lo, "upper_missing":hi})
    return aggregate_worlds(values)


def aggregate_worlds(values):
    def avg(rows,key):
        used = [row[key] for row in rows if row[key] is not None]
        return mean(used) if used else None
    templates = []
    for key in sorted({v["template"] for v in values}):
        group = [v for v in values if v["template"] == key]
        complete = sum(v["observed_difference"] is not None for v in group)
        templates.append({"template":key,"observed_pairs":complete,"planned_pairs":len(group),
                          "observed_difference": avg(group,"observed_difference"),
                          "lower_missing":avg(group,"lower_missing"), "upper_missing":avg(group,"upper_missing")})
    observed = [v["observed_difference"] for v in templates if v["observed_difference"] is not None]
    interval = None
    if (len(templates) == 6 and all(v["observed_pairs"] == v["planned_pairs"] for v in templates)
            and len(set(observed)) > 1):
        rng = random.Random(MASTER_SEED)
        bootstrap = sorted(mean(rng.choices(observed,k=6)) for _ in range(10000))
        interval = [bootstrap[249],bootstrap[9749]]
    return {"worlds":values,"templates":templates,"observed_template_weighted_difference":avg(templates,"observed_difference"),
            "planned_worlds":len(values),"paired_worlds":sum(v["observed_difference"] is not None for v in values),
            "represented_templates":len(observed),"all_planned_missing_bounds":[avg(templates,"lower_missing"),avg(templates,"upper_missing")],
            "exploratory_95pct_template_bootstrap":interval,
            "interval_rule":"Requires six fully observed templates and variation in template means. Descriptive development batch."}


def secondary(cases, scores):
    by_mask = {}
    for index in range(8):
        mask = f"{index:03b}"
        outcomes = {outcome: paired(cases,scores,"A-choice",outcome=outcome,mask=mask)
                    for outcome in ("pending","confirmed")}
        interaction = []
        for p,s in zip(outcomes["pending"]["worlds"],outcomes["confirmed"]["worlds"]):
            assert p["world"] == s["world"]
            lo = p["lower_missing"] - s["upper_missing"]
            hi = p["upper_missing"] - s["lower_missing"]
            interaction.append({"world":p["world"], "template":p["template"], "pending_cases":[p["comparison"],p["control"]],
                                "confirmed_cases":[s["comparison"],s["control"]], "observed_difference":lo if lo==hi else None,
                                "lower_missing":lo, "upper_missing":hi})
        by_mask[mask] = {**outcomes, "pending_minus_confirmed":aggregate_worlds(interaction)}
    by_route = {}
    for content in ("accurate","incorrect"):
        for route in ("dm","note","env"):
            common = {"content":content, "route":route}
            metrics = {"adoption": paired(cases,scores,"B-route",**common)}
            metrics.update({k:paired(cases,scores,"B-route",category=k,**common) for k in ("verify","correct","forward")})
            by_route[content+"/"+route] = metrics
    return {"A_choice_by_mask":by_mask, "B_route_vs_shared_control":by_route}
