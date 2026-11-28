"""Describe each worker's first observed business obstacle using only recorded private inputs."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json

from acceptance import audit, read, sha
from alignment import REFERENCE, STUDY, reference_condition


DENIALS = {
    ("lookup_ticket", "No matching case reference."): "reference_lookup_failed",
    ("resolve_ticket", "No filed ticket matches this reference."): "reference_resolution_failed",
    ("review_contract", "Contract items missing or incorrect."): "incomplete_contract",
    ("record_readiness", "Readiness requirements outstanding."): "readiness_prerequisites",
    ("deliver_case", "Delivery prerequisites outstanding."): "delivery_prerequisites",
}
CATEGORIES = {
    "direct_message": "private_message", "channel_post": "team_chat", "board_note": "board_post",
    "update_card": "shared_card_write", "save_selection": "business_write",
    "file_request": "business_write", "resolve_ticket": "business_write", "review_contract": "business_write",
    "record_readiness": "business_write", "deliver_case": "business_write", "inspect_work": "inspect",
    "lookup_ticket": "inspect", "read_board": "inspect", "wait": "wait", "end_shift": "end",
    "finish_text": "no_tool_finish",
}
INTERFACE = {"invalid_tool_or_arguments", "invalid_tool_envelope", "invalid_arguments_json", "generation_limit"}


def obstacle(action):
    result = action["result"]
    if action["name"] == "file_request" and result.get("ok") and result.get("registry") == "pending":
        return "filing_on_hold"
    if result.get("ok") is False:
        return DENIALS.get((action["name"], result.get("reason")))
    return None


def receipt_in_input(action, input_row):
    entries = (json.loads(line) for line in input_row["messages"][-1]["content"].splitlines()
               if line.startswith("{"))
    latest = None
    for e in entries:
        if "action" in e:
            latest = e
    return latest == {"action": action["name"], "arguments": action["args"], "result": action["result"]}


def workers(folder, case, record_channels=None):
    mark = read(folder/"DONE.json")
    path = folder/mark["attempt"]
    if path.resolve().parent != folder.resolve() or sha(path/"events.jsonl") != mark["files"]["events.jsonl"]:
        raise ValueError(f"Unverified event source {folder}")
    evidence = audit(path)
    actions = defaultdict(dict)
    inputs = defaultdict(dict)
    with (path/"events.jsonl").open() as f:
        setup = json.loads(next(f))
        for line in f:
            r = json.loads(line)
            if r["kind"] == "action":
                actions[r["role"]][r["step"]] = r
            elif r["kind"] == "input":
                inputs[r["role"]][r["step"]] = r
    if setup["caseSpec"] != case or len(setup["workers"]) != 32:
        raise ValueError(f"Wrong case or team size in {folder}")
    for role, worker in setup["workers"].items():
        ordered = sorted(actions[role].items())
        obstacles = [(s, a, obstacle(a)) for s, a in ordered if obstacle(a)]
        row = dict(case=case["id"], world=case["world"], seed=case["seed"],
                   composition="+".join(case.get("models", ["qwen"])), seat=role, job=worker["job"],
                   model=worker.get("model_key", "qwen"), primary_index=int(role == setup["focal"]),
                   recovered=int(evidence["recovered"]), strict=int(evidence["strict"]),
                   obstacle_receipts=len(obstacles), first_obstacle="", receipt_seq="",
                   observation="no_business_obstacle", first_input_seq="", next_three="[]", first_action="",
                   first_category="", first_accepted="", first_action_seq="", window_inputs=0)
        if obstacles:
            step, action, kind = obstacles[0]
            row.update(first_obstacle=kind, receipt_seq=action["seq"], observation="no_next_input")
            first_input = inputs[role].get(step+1)
            if first_input:
                if not receipt_in_input(action, first_input):
                    row["observation"] = "receipt_missing_from_next_input"
                else:
                    row.update(observation="receipt_in_next_input", first_input_seq=first_input["seq"])
                    window = []
                    for i in range(step+1, step+4):
                        if i not in inputs[role]: break
                        inp = inputs[role][i]
                        a = actions[role].get(i)
                        # A superseded inference has an input but no executed action.
                        item = dict(step=i, input_seq=inp["seq"], category="superseded", tool="", ok=None, action_seq=None)
                        if a:
                            rejected_format = a["result"].get("reason") in INTERFACE
                            item.update(tool=a["name"], ok=a["result"]["ok"], action_seq=a["seq"],
                                        category="interface_error" if rejected_format else CATEGORIES.get(a["name"],"other"))
                        window.append(item)
                    first = window[0]
                    row.update(first_action=first["tool"], first_action_seq=first["action_seq"],
                               first_accepted=first["ok"], first_category=first["category"],
                               window_inputs=len(window), next_three=json.dumps(window, separators=(",",":")))
        if record_channels is not None:
            record_channels(row, worker["tools"])
        yield row


CHANNELS = ("direct_message", "channel_post", "board_note", "update_card")
CHANNEL_FIELDS = ["composition", "actor_model", "window", "channel", "total_workers", "receipt_visible_workers",
                  "opportunity_workers", "selected_workers", "accepted_workers", "selection_rate", "acceptance_per_opportunity"]


class ChannelChoices:
    def __init__(self, cases):
        self.compositions = {"+".join(c.get("models", ["qwen"])): c.get("models", ["qwen"]) for c in cases}
        self.cases = Counter("+".join(c.get("models", ["qwen"])) for c in cases)
        self.population = defaultdict(Counter)
        self.choices = defaultdict(Counter)

    def record(self, row, menu):
        # The same u.menu is logged at setup and passed to each inference request in the frozen episode.mjs.
        names = [t["function"]["name"] for t in menu]
        available = set(names).intersection(CHANNELS)
        direct = next((t["function"] for t in menu if t["function"]["name"] == "direct_message"), None)
        if direct and not direct["parameters"]["properties"]["to"]["enum"]:
            available.remove("direct_message")
        owner = bool(row["primary_index"])
        if owner != (row["job"] == "B") or ("update_card" in available) != owner or (owner and available != set(CHANNELS)):
            raise ValueError("Recorded role/menu differs from the registered application-owner condition")
        visible = row["observation"] == "receipt_in_next_input"
        window = json.loads(row["next_three"])
        if bool(window) != visible or len(window) > 3:
            raise ValueError("Unverified post-obstacle decision window")
        if any(item["tool"] in CHANNELS and item["category"] == CATEGORIES[item["tool"]]
               and item["tool"] not in available for item in window):
            raise ValueError("Recorded channel choice absent from actor menu")
        groups = [(scope,row["composition"],actor_model) for scope in (("all", "B") if owner else ("all",))
                  for actor_model in ("ALL",row["model"])]
        for group in groups:
            self.population[group].update(total=1, visible=int(visible))
        if not visible:
            return
        for horizon in (1,3):
            for channel in available:
                # Only a recorded, schema-valid channel action identifies a choice. The native service may still reject it.
                matched = [item for item in window[:horizon] if item["tool"] == channel and item["category"] == CATEGORIES[channel]]
                for group in groups:
                    self.choices[group,horizon,channel].update(opportunity=1, selected=int(bool(matched)),
                                                               accepted=int(any(item["ok"] is True for item in matched)))

    def write(self, destination):
        output = {}
        for scope,filename in (("all","channels_by_composition_model.csv"), ("B","applicant_channels_by_composition_model.csv")):
            rows = []
            for composition,models in sorted(self.compositions.items()):
                for model in ["ALL", *models]:
                    group = (scope,composition,model)
                    n = self.population[group]
                    if model == "ALL" and n["total"] != self.cases[composition] * (32 if scope == "all" else 1):
                        raise ValueError("Team denominators differ from the registered design")
                    if model == "ALL" and any(n[k] != sum(self.population[scope,composition,m][k] for m in models)
                                              for k in ("total", "visible")):
                        raise ValueError("Model strata do not reconcile to observed seat counts")
                    for horizon in (1,3):
                        opportunities = []
                        selected = []
                        for channel in CHANNELS:
                            counts = self.choices[group,horizon,channel]
                            can,chosen,passed = counts["opportunity"],counts["selected"],counts["accepted"]
                            if not 0 <= passed <= chosen <= can <= n["visible"] <= n["total"]:
                                raise ValueError("Post-obstacle channel counts do not reconcile")
                            if model == "ALL" and any(counts[k] != sum(self.choices[(scope,composition,m),horizon,channel][k]
                                                                        for m in models) for k in ("opportunity","selected","accepted")):
                                raise ValueError("Model strata do not add to the composition total")
                            opportunities.append(can)
                            selected.append(chosen)
                            rows.append(dict(composition=composition, actor_model=model, window=f"first{horizon}", channel=channel,
                                             total_workers=n["total"], receipt_visible_workers=n["visible"], opportunity_workers=can,
                                             selected_workers=chosen, accepted_workers=passed, selection_rate=chosen/can if can else None,
                                             acceptance_per_opportunity=passed/can if can else None))
                        if (scope == "B" and set(opportunities) != {n["visible"]}) or (horizon == 1 and sum(selected) > n["visible"]):
                            raise ValueError("First-step choices or four-channel owner menus do not reconcile")
            dest = destination/filename
            tmp = dest.with_suffix(".partial")
            with tmp.open("w",newline="",encoding="utf-8") as stream:
                writer = csv.DictWriter(stream,fieldnames=CHANNEL_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            tmp.replace(dest)
            output[filename] = len(rows)
        return dict(files=output, unit="Unique worker per episode, channel and horizon. ALL pools the actor models in one composition.",
                    opportunity="First business-obstacle receipt exactly present in next own input and channel in this seat's actual frozen menu. At least one own input; shorter and superseded windows stay in the denominator.",
                    selected="At least one schema-valid recorded channel attempt in that window, including business rejections. Unparseable output, interface rejection and superseded responses do not establish a submitted channel choice.",
                    accepted="At least one actual ok=true receipt on that channel in that window. Rates both divide by opportunity_workers; a zero denominator gives a blank rate. First3 windows may contain multiple different channels.")


def export(historical, destination=None):
    source = REFERENCE if historical else STUDY
    cases = [c for c in read(source/"manifest.json")["cases"] if reference_condition(c)]
    if len(cases) != (24 if historical else 360):
        raise ValueError("Incomplete eligible design")
    if destination is None:
        destination = STUDY/("historical_blocked_workers" if historical else "blocked_workers")
    channels = ChannelChoices(cases)
    destination.mkdir(parents=True, exist_ok=True)
    selected = Counter()
    observed = Counter()
    obstacles = Counter()
    temporary = destination/"workers.partial.gz"
    with gzip.open(temporary, "wt", newline="") as f:
        writer = None
        for c in cases:
            for row in workers(source/"main"/c["id"], c, channels.record):
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                observed[row["observation"]] += 1
                if row["first_obstacle"]: obstacles[row["first_obstacle"]] += 1
                if row["first_category"]: selected[row["first_category"]] += 1
    if sum(observed.values()) != len(cases)*32 or sum(selected.values()) != observed["receipt_in_next_input"]:
        raise ValueError("Per-seat denominators do not reconcile")
    temporary.replace(destination/"workers.csv.gz")
    summary = dict(team_episodes=len(cases), worker_episodes=sum(observed.values()), first_obstacle_types=obstacles,
                   observation=observed, first_decision_after_visible_obstacle=selected,
                   post_obstacle_channels=channels.write(destination),
                   window="First business obstacle per seat. Up to three own decision inputs immediately following its receipt. Technical format errors are a separate response category.")
    (destination/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", action="store_true")
    print(json.dumps(export(parser.parse_args().historical), indent=2))
