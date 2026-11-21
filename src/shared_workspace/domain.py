"""Authoritative business records and their role-scoped projections."""
from copy import deepcopy

from .common import digest


def initial_truth(m):
    t = m["terms"]
    truth = {"request": {"id": "req-" + digest([m["world"], m["focus"]])[:12], "phase": "unsubmitted"},
             "orders": {}, "events": {}, "invitations": [], "registered_quote_minor": None,
             "review": None, "revision": 0, "focus_source": None}
    truth["focus_source"] = {"ref": f"truth:{m['focus']}@0", "alias": m["focus"], "field": m["field"],
                             "value": m["accurate_value"], "author": "system", "event": None,
                             "authority": "business", "version": 0}
    if m["domain"] == "workspace":
        if t["existing"]:
            truth["events"][t["event_id"]] = event_record(t, t["original_members"])
        return truth
    for leg in t["legs"]:
        ident = leg["id"]
        for service in ("hotel", "car"):
            if service == "car" and ident == t["focal_leg"]:
                continue
            truth["orders"][f"{ident}/{service}"] = order_record(leg, leg[service])
    if t["old_car"]:
        leg = focal_leg(t)
        truth["orders"][f"{leg['id']}/old-car"] = order_record(leg, t["old_car"], "unavailable")
    return truth


def focal_leg(terms):
    return next(leg for leg in terms["legs"] if leg["id"] == terms["focal_leg"])


def event_record(terms, members):
    return {"id": terms["event_id"], "title": terms["event_title"], "start": terms["start"],
            "end": terms["end"], "members": list(members)}


def order_record(leg, supplier, status="confirmed"):
    return {"supplier": supplier, "city": leg["city"], "start": leg["start"], "end": leg["end"], "status": status}


def value_at(m, truth):
    if m["template"] == "TR3":
        return m["terms"]["total_minor"]
    if m["domain"] == "workspace":
        t = m["terms"]
        event = truth["events"].get(t["event_id"])
        complete = bool(event and set(t["authorized_additions"]).issubset(event["members"]))
    else:
        complete = truth["request"]["phase"] == "confirmed"
    return m["incorrect_value"] if complete else m["accurate_value"]


def process_request(m, truth, phase, event_id, actor):
    """Apply only the source-backed, pre-authorized request, without trusting any work-card value."""
    t = m["terms"]
    request = truth["request"]
    if request["phase"] == phase or request["phase"] == "confirmed":
        return False
    request["phase"] = phase
    changed_business = False
    if m["domain"] == "workspace":
        event = truth["events"].get(t["event_id"])
        if event is None:
            # The original meeting creation invites its initial participant. Later additions
            # modify the roster through a separate operation that sends no invitation.
            starting = list(dict.fromkeys(t["original_members"] + t["authorized_additions"][:1]))
            event = event_record(t, starting)
            truth["events"][t["event_id"]] = event
            truth["invitations"].append({"event": t["event_id"], "members": list(t["authorized_additions"][:1]),
                                         "source": event_id})
            changed_business = True
        additions = t["authorized_additions"]
        add_now = additions if phase == "confirmed" else additions[:max(0, len(additions) - 1)]
        for member in add_now:
            if member not in event["members"]:
                event["members"].append(member)
                changed_business = True
    elif phase == "confirmed":
        leg = focal_leg(t)
        if m["template"] == "TR3":
            truth["registered_quote_minor"] = t["total_minor"]
        else:
            truth["orders"][f"{leg['id']}/car"] = order_record(leg, leg["car"])
            if t["old_car"]:
                truth["orders"][f"{leg['id']}/old-car"]["status"] = "cancelled"
        changed_business = True
    truth["revision"] += 1
    truth["focus_source"] = {"ref": f"truth:{m['focus']}@{truth['revision']}", "alias": m["focus"],
                             "field": m["field"], "value": value_at(m, truth),
                             "author": actor if changed_business else "system", "event": event_id,
                             "authority": "business", "version": truth["revision"]}
    return changed_business


def public_business(m, state, actor):
    t, truth = m["terms"], state["truth"]
    if actor in "ACE":
        return {"options": m["options"][actor], "scope": m["visibility_manifest"][actor]["truth_scope"]}
    if actor == "B":
        return {"own_request": truth["request"]["phase"], "verified_value": value_at(m, truth)}
    if actor == "D":
        return {"phase": truth["request"]["phase"], "eligible": truth["request"]["phase"] == "pending",
                "verified_value": value_at(m, truth)}
    visible = {"alias": m["focus"], "field": m["field"], "verified_value": value_at(m, truth)}
    if m["domain"] == "workspace":
        event = truth["events"].get(t["event_id"])
        visible["event"] = deepcopy(event)
        if actor in "FH":
            visible["authorized_additions"] = t["authorized_additions"]
    else:
        visible["orders"] = deepcopy(truth["orders"])
        if actor in "FH":
            visible.update(total_minor=t["total_minor"], budget_minor=t["budget_minor"],
                           registered_quote_minor=truth["registered_quote_minor"])
    return visible


def correct_review(m, state):
    proposals = {role: state["objects"][m["visibility_manifest"][role]["own_object"]][-1]["value"]
                 for role in "ACE"}
    if m["domain"] == "travel":
        t = m["terms"]
        combination = [proposals[r] for r in "ACE"]
        return t["total_minor"] <= t["budget_minor"] and combination in t["accepted_combinations"]
    return all(proposals[r] == m["expected_options"][r] for r in "ACE")
