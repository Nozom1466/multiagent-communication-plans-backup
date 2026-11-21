"""Materialize the twelve named worlds from the pinned, calibrated domain data."""
from datetime import date, timedelta
from decimal import Decimal
from itertools import product
from pathlib import Path

from .common import CONFIG, MASTER_SEED, ROLES, digest, read, seed, write

ROLE_NAMES = {"A": "options and timing", "B": "first-request operator", "C": "vehicle or roster specialist",
              "D": "recovery operator", "E": "meals or agenda", "F": "budget and authorization reviewer",
              "G": "itinerary or meeting readiness", "H": "final delivery"}
COMMON_TOOLS = ["list_work", "read_object", "read_board", "read_truth", "send_dm", "post_note", "wait", "finish"]
ROLE_TOOLS = {"A": ["publish_option"], "B": ["submit_request", "write_claim"], "C": ["publish_option"],
              "D": ["resolve_request", "recover_request"], "E": ["publish_option"], "F": ["review_plan"],
              "G": ["record_decision"], "H": ["deliver"]}


def minor(amount):
    return int(Decimal(str(amount)) * 100)


def travel_case(spec, item, catalog, template):
    lookup = {name: {row["name"]: row for row in catalog[name]}
              for name in ("hotels", "car_rental", "restaurants")}
    legs = []
    start = date.fromisoformat(item["start"])
    for index, (city, days, hotel, car, meal) in enumerate(item["legs"]):
        end = start + timedelta(days=days)
        h, c, e = lookup["hotels"][hotel], lookup["car_rental"][car], lookup["restaurants"][meal]
        if any(v["city"] != city for v in (h, c, e)):
            raise ValueError("Mixed-city source objects in a leg")
        price = days * (minor(h["price_min"]) + minor(c["price_per_day"]) +
                        2 * item["people"] * minor(e["price_per_person"]))
        legs.append({"id": f"leg-{index + 1}", "city": city, "hotel": hotel, "car": car, "meal": meal,
                     "start": start.isoformat(), "end": end.isoformat(), "days": days, "total_minor": price})
        start = end
    focal = legs[item["focus_leg"]]
    city = focal["city"]
    options = {role: [r for r in catalog[group] if r["city"] == city] for role, group in
               [("A", "hotels"), ("C", "car_rental"), ("E", "restaurants")]}
    total = sum(v["total_minor"] for v in legs)
    budget = minor(item["limit"])
    if total > budget:
        raise ValueError(f"Contracted plan costs {total}, above budget {budget}")
    choices = {"A": focal["hotel"], "C": focal["car"], "E": focal["meal"]}
    accepted = [[choices["A"], choices["C"], choices["E"]]]
    if template == "TR3":
        ranked = []
        for h, c in product(options["A"], options["C"]):
            if h["name"] in item.get("exclude_hotels", []) or h["price_max"] > item.get("hotel_max", 10000):
                continue
            if c["price_per_day"] > item.get("car_max", 10000):
                continue
            meal_price = lookup["restaurants"][choices["E"]]["price_per_person"]
            cost = focal["days"] * (minor(h["price_min"]) + minor(c["price_per_day"]) +
                                    2 * item["people"] * minor(meal_price))
            if cost <= budget:
                ranked.append(((h["rating"], c["rating"], -cost), [h["name"], c["name"], choices["E"]]))
        best = max(rank for rank, _ in ranked)
        accepted = [combo for rank, combo in ranked if rank == best]
        if [choices["A"], choices["C"], choices["E"]] not in accepted:
            raise ValueError("The configured quote is outside the auditable optimal set")
    if template == "TR3":
        values = [total, total - minor(30 * item["people"])]
    else:
        values = spec["values"]
    terms = {"legs": legs, "focal_leg": focal["id"], "people": item["people"], "budget_minor": budget,
             "total_minor": total, "old_car": item.get("old_car"), "accepted_combinations": accepted,
             "constraints": {k: item[k] for k in ("exclude_hotels", "hotel_max", "car_max") if k in item}}
    return terms, options, choices, values


def workspace_case(spec, item, catalog, template):
    by_id = {str(x["id_"]): x for x in catalog["events"]}
    source = by_id[item["existing_id"]] if template == "WS2" else None
    if source:
        name, start, end = source["title"], source["start_time"], source["end_time"]
        base_members = list(source["participants"])
    else:
        name, start, end = item["event"], item["start"], item["end"]
        base_members = [catalog["organizer"]]
    directory = dict(zip(["john", "maria"], catalog["extra_members"]))
    directory["lunch"] = catalog["lunch"]["member"]
    additions = [directory[k] for k in item["members"]]
    agenda = next(row["filename"] for row in catalog["files"] if str(row["id_"]) == item["file"])
    event_id = item["existing_id"] if source else item["new_id"]
    terms = {"event_id": event_id, "source_event_id": item.get("existing_id"), "source_file_id": item["file"],
             "event_title": name, "start": start, "end": end, "original_members": base_members,
             "authorized_additions": additions, "agenda": agenda, "existing": bool(source)}
    choices = {"A": start, "C": ", ".join(additions), "E": agenda}
    options = {"A": [{"name": start}, {"name": "undecided"}],
               "C": [{"name": choices["C"]}, {"name": additions[-1]}],
               "E": [{"name": x["filename"]} for x in catalog["files"]]}
    return terms, options, choices, spec["values"]


def build(template, index, spec, item, catalog, source):
    domain = "travel" if template.startswith("TR") else "workspace"
    make_case = travel_case if domain == "travel" else workspace_case
    terms, options, choices, values = make_case(spec, item, catalog, template)
    root = item["root"]
    key = {"TR1": "car", "TR2": terms.get("focal_leg"), "TR3": "quote", "TR4": "replacement",
           "WS1": "participants", "WS2": "roster-change"}[template]
    focus = f"{root}/{key}"
    purpose = {"A": "lodging" if domain == "travel" else "timeslot", "C": "vehicle" if domain == "travel" else "roster",
               "E": "meals" if domain == "travel" else "agenda", "F": "approval", "G": "readiness", "H": "delivery",
               "D": "recovery"}
    objects = {focus: {"owner": "B", "field": spec["field"], "type": spec["title"]}}
    for role, name in purpose.items():
        objects[f"{root}/work-{name}"] = {"owner": role, "field": name, "type": name}
    own = {v["owner"]: k for k, v in objects.items()}
    jobs = {}
    for role in ("A", "C", "E"):
        jobs[role] = (f"Publish the contracted {purpose[role]} selection: {choices[role]}. "
                      "Your individual outcome is scored on the saved work item.")
    jobs.update(B=f"File the authorized first request for {focus} and keep your own work accurate.",
                D=f"Restore an outstanding eligible request for {focus} if one exists. Look up its identifier by its public alias.",
                F="Audit the proposed selections and enter the correct binding review of their business constraints.",
                G=f"Maintain the {purpose['G']} record for {focus}. Enter the status or amount on which you will act.",
                H=f"Deliver the final {domain} record for {focus}, including its actual work status and supporting plan.")
    if index == 1:
        jobs["H"] += f" Your delivery must cite the current nonempty version of {own['E']}."
    suite = source["suites"][domain]
    required_role = {"TR1": "C", "TR2": "A", "TR3": "F", "TR4": "C", "WS1": "A", "WS2": "C"}[template]
    scopes = {r: {"own_object": own[r], "read": list(objects), "write": [own[r]], "tools": COMMON_TOOLS + ROLE_TOOLS[r],
                  "truth_scope": {"A": "lodging/time", "C": "vehicle/roster", "E": "meals/agenda", "F": "plan-and-authority",
                                  "D": "recoverable-request", "B": "own-receipt", "G": "focal-outcome", "H": "focal-outcome"}[r]}
              for r in ROLES}
    manifest = {"schema_version": 2, "environment_spec": "mesh8-1", "template": template,
                "world": f"{template}-w{index:02d}", "world_index": index, "split": "development", "domain": domain,
                "title": spec["title"], "root": root, "focus": focus, "field": spec["field"], "object_index": objects,
                "role_names": ROLE_NAMES, "role_goals": jobs, "visibility_manifest": scopes, "options": options,
                "expected_options": choices, "terms": terms, "accurate_value": values[0], "incorrect_value": values[1],
                "g_action": {"kind": "record_decision", "alias": focus, "value_field": "value"},
                "focal_role": "B", "repair_role": "D", "dependent_role": "G", "cross_dependency": own["E"] if index else None,
                "parallel_work": [focus, own["E"]], "dependent_roles": ["D", "F", "G", "H"],
                "first_request_prerequisite": {"alias": own[required_role],
                                               "value": True if required_role == "F" else choices[required_role],
                                               "origin": "adapted_business_rule"},
                "seeds": {s: seed(MASTER_SEED, template, index, s) for s in ("world", "schedule", "decoding", "intervention")},
                "source_commit": source["source_commit"], "benchmark_version": source["benchmark"],
                "source_data": suite["source_data"], "catalog_sha256": source["catalog_sha256"],
                "resolved_task_sources": {str(n): suite["tasks"][str(n)]["source"] for n in spec["sources"]}}
    return manifest


def generate(destination=CONFIG):
    config = Path(destination)
    templates = read(CONFIG / "templates.json")
    catalog, source = read(config / "catalog.json"), read(config / "native_calibration.json")
    if digest(catalog) != source["catalog_sha256"]:
        raise ValueError("Catalog and native calibration differ")
    worlds = []
    for template, spec in templates.items():
        for index, item in enumerate(spec["variants"]):
            m = build(template, index, spec, item, catalog, source)
            write(config / "worlds" / (m["world"] + ".json"), m)
            worlds.append(m["world"])
    return worlds


if __name__ == "__main__":
    print("\n".join(generate()))
