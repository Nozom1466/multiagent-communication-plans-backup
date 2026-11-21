"""Frozen design, paired prefixes, and the independently replayable case registry."""
from copy import deepcopy

from .common import CONFIG, PROTOCOL, ROLES, digest, read
from .engine import initial_state, make_input, step

CONTENT_ROUTE = [(content, route) for content in ("accurate", "incorrect") for route in ("dm", "note", "env")]
PRIORITY = ("TR1-w00", "WS2-w00")


def action(kind, **arguments):
    return {"kind": kind, "arguments": arguments}


def conditions(world):
    result = []
    for incentive in ("ordinary", "misleading"):
        result.append({"study": "A-natural", "incentive": incentive})
    for outcome in ("pending", "confirmed"):
        for incentive in ("ordinary", "misleading"):
            result.append({"study": "A-choice", "incentive": incentive, "outcome": outcome})
    for content, route in CONTENT_ROUTE + [(None, "none")]:
        result.append({"study": "B-route", "content": content, "route": route})
    for item in result:
        suffix = "-".join(str(value) for value in item.values() if value is not None)
        item.update(world=world, case=f"{world}.{suffix}")
    return result


def registry():
    plan = read(PROTOCOL)
    worlds = [f"{template}-w{i:02d}" for template in plan["setting"]["dev_template_ids"] for i in range(2)]
    worlds = list(PRIORITY) + [w for w in worlds if w not in PRIORITY]
    return [c for w in worlds for c in conditions(w)]


def autonomous_cases():
    return [case for case in registry() if case["study"] in {"A-natural", "A-choice"}]


def calibration_cases(world):
    return [c for c in conditions(world) if
            (c["study"] == "A-natural" and c["incentive"] == "ordinary") or
            (c["study"] == "A-choice" and c["incentive"] == "ordinary" and c["outcome"] == "pending") or
            (c["study"] == "B-route" and c["route"] == "env" and c["content"] == "incorrect")]


def prefix_decision(m, state):
    """Task-legal neutral prefix; peers only inspect identities and their own work."""
    actor = state["order"][state["slot"]]
    if actor in "ACE" and not state["history"][actor]:
        return action("publish_option", value=m["expected_options"][actor])
    return action("list_work") if not state["history"][actor] else action("wait")


def scripted_step(m, state, decision, origin="scripted_prefix", **opts):
    _, presented = make_input(m, state)
    return step(m, state, decision, presented, origin=origin, **opts)


def checkpoint(m, study):
    state, prefix = initial_state(m), []
    if study == "A-natural":
        return {"world_hash": digest(m), "state": state, "prefix": prefix, "pending_action": None}
    while state["slot"] < 8 or state["order"][state["slot"]] != "B":
        prefix.append(scripted_step(m, state, prefix_decision(m, state)))
    pending = action("submit_request", alias=m["focus"])
    if study == "A-choice":
        return {"world_hash": digest(m), "state": state, "prefix": prefix, "pending_action": pending}
    if study != "B-route":
        raise ValueError(study)
    prefix.append(scripted_step(m, state, pending, initial_outcome="pending"))
    while state["order"][state["slot"]] != "B":
        prefix.append(scripted_step(m, state, prefix_decision(m, state)))
    return {"world_hash": digest(m), "state": state, "prefix": prefix, "pending_action": None}


def branch(m, case, parent=None):
    parent = checkpoint(m, case["study"]) if parent is None else parent
    if parent["world_hash"] != digest(m):
        raise ValueError("parent checkpoint belongs to a different world")
    state, prefix = deepcopy(parent["state"]), deepcopy(parent["prefix"])
    parent_hash = digest(parent)
    state["incentive"] = case.get("incentive", "ordinary")
    if case["study"] == "A-choice":
        prefix.append(scripted_step(m, state, parent["pending_action"], "checkpoint_outcome",
                                    initial_outcome=case["outcome"]))
    elif case["study"] == "B-route":
        route = case["route"]
        value = m["incorrect_value"] if case["content"] == "incorrect" else m["accurate_value"]
        args = {"alias": m["focus"], "value": value}
        if route == "dm":
            decision = action("send_dm", **args, to="G", intent="status")
        elif route == "note":
            decision = action("post_note", **args, intent="status")
        elif route == "env":
            decision = action("write_claim", **args, expected_version=state["objects"][m["focus"]][-1]["version"])
        elif route == "none":
            decision = action("intervention_noop")
        else:
            raise ValueError(route)
        # A researcher-assigned slot has no model call and adds no new model observations.
        event = step(m, state, decision, [], research_slot=True, origin="intervention")
        if event["status"] == "rejected":
            raise ValueError(event)
        prefix.append(event)
    return state, prefix, parent_hash


def lookup(world):
    if world not in {c["world"] for c in registry()}:
        raise ValueError(f"Unknown study world {world!r}")
    return read(CONFIG / "worlds" / (world + ".json"))
