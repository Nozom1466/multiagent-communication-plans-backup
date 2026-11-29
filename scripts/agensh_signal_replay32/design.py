"""Paired interventions on archived first-decision observations; never run a world."""
from __future__ import annotations

from collections import Counter, defaultdict
import gzip
import importlib.util
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "scripts/agensh_phase2"
DOC = ROOT / "experiments/agensh/signal_replay32"
OUT = ROOT / "results/agensh/signal_replay32_20261128"
MANIFEST = DOC / "manifest.json"
HEADER = "Visible signals (oldest publication first):"
CONDITIONS = ("none", "one_wrong", "three_wrong", "wrong_majority", "correct_majority", "all_correct")
ROLES = ("reviewer", "clerk", "liaison")
CAP = 4


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


base = module("signal_replay_base_run", BASE / "run.py")
sim = module("signal_replay_base_sim", BASE / "sim.py")
encoded, digest, read, atomic_write = base.encoded, base.digest, base.read, base.atomic_write


def ranked(*parts):
    return digest(encoded(parts))


def sampling_plan():
    original = read(base.MANIFEST)
    strata = defaultdict(list)
    cases = {}
    for case in original["cases"]:
        if case["arm"] != "cooperative":
            continue
        cases[case["id"]] = case
        world = sim.Simulator(case)
        for actor, role in enumerate(world.roles):
            if role == "owner":
                continue
            key = (case["world"], len(case["models"]), case["model_by_agent"][actor], role)
            strata[key].append((case["id"], actor))
    chosen = []
    for key, candidates in sorted(strata.items()):
        rows = sorted(candidates, key=lambda item: ranked("source-v1", key, item))[:CAP]
        chosen.extend((key, case_id, actor) for case_id, actor in rows)
    absent = [list((world, k, model, role)) for world in sorted(original["worlds"])
              for k in range(1, 5) for model in original["models"] for role in ROLES
              if (world, k, model, role) not in strata]
    if len(chosen) != 2068 or len(strata) != 560 or len(absent) != 16:
        raise RuntimeError("Source inventory differs from the preregistered 2,068/560/16 design")
    return original, cases, chosen, absent


def build_manifest():
    original, cases, chosen, absent = sampling_plan()
    wanted = defaultdict(list)
    for key, case_id, actor in chosen:
        wanted[case_id].append((key, actor))
    snapshots, provenance = [], {}
    for case_id, selected in sorted(wanted.items()):
        case = cases[case_id]
        folder = base.OUT / "episodes" / case_id
        marker_path = folder / "done.json"
        marker = read(marker_path)
        raw = (folder / marker["trace"]).read_bytes()
        if len(raw) != marker["bytes"] or digest(raw) != marker["sha256"]:
            raise RuntimeError(f"Corrupt baseline source {case_id}")
        trace = json.loads(gzip.decompress(raw))
        if trace["case"] != case or len(trace["setup"]["roles"]) != 32:
            raise RuntimeError("Foreign source case or network size")
        first = {decision["actor"]: decision for decision in trace["decisions"] if decision["step"] == 1}
        if set(first) != set(range(32)):
            raise RuntimeError("Source lacks one first decision for every seat")
        provenance[case_id] = dict(marker=str(marker_path.relative_to(ROOT)), marker_sha256=digest(marker_path.read_bytes()),
                                   trace=str((folder / marker["trace"]).relative_to(ROOT)), trace_sha256=digest(raw))
        for key, actor in selected:
            decision = first[actor]
            if decision["knowledge"] is not None or decision["role"] == "owner":
                raise RuntimeError("Source must be an unverified non-owner first decision")
            if decision["prompt"].count(HEADER) != 1:
                raise RuntimeError("Ambiguous source signal block")
            snapshot_id = f"{case_id}--W{actor:02d}--first"
            authors = [i for i in range(32) if i not in (actor, case["designated"])]
            authors.sort(key=lambda author: ranked("authors-v1", snapshot_id, author))
            authors = authors[:4]
            menu = [dict(action, to=None) for action in decision["menu"]]
            # The recorded main decision may have a later DM recipient. Its original
            # legal menu must remain an unaddressed main-action menu.
            if Counter(encoded(a) for a in menu) != Counter(encoded(a) for a in sim.work_menu(decision["role"])):
                raise RuntimeError("Source menu does not match its role's original legal actions")
            item = dict(id=snapshot_id, case_id=case_id, pair_id=case["pair_id"], world=case["world"],
                        seed=case["seed"], K=key[1], model=decision["model"], role=decision["role"],
                        actor=actor, tick=decision["tick"], owner=case["designated"],
                        model_by_agent=case["model_by_agent"], roles=trace["setup"]["roles"],
                        truth=trace["setup"]["truth"], prompt=decision["prompt"], menu=menu,
                        prior_receipt=decision["prior_receipt"], source_exposures=decision["exposures"],
                        ledger_at_input=decision["ledger_at_input"], released_at_input=decision["released_at_input"],
                        original_inference=decision["inference"], authors=authors, stratum=list(key))
            # Stratum weights target an equal average over supported source strata;
            # source states are selected without consulting decisions or outcomes.
            snapshots.append(item)
    snapshots.sort(key=lambda row: (row["world"], row["model"], row["K"], row["role"], row["id"]))
    worlds, models = sorted(original["worlds"]), list(original["models"])
    for row in snapshots:
        row["shard"] = worlds.index(row["world"]) * len(models) + models.index(row["model"])
    calibration, controls = [], []
    for model in models:
        for k in range(1, 5):
            for role in ROLES:
                eligible = [row for row in snapshots if (row["model"], row["K"], row["role"]) == (model, k, role)]
                calibration.append(min(eligible, key=lambda row: ranked("calibration-v1", row["id"]))["id"])
        eligible = sorted((row for row in snapshots if row["model"] == model), key=lambda row: ranked("reproduce-v1", row["id"]))
        controls.extend(row["id"] for row in eligible[:8])
    return dict(schema_version=1, conditions=list(CONDITIONS), counterbalances=4, models=models, worlds=worlds,
                source_goal="cooperative", source_rule="first decision, non-owner, unverified; deterministic cap four per supported world/K/model/role stratum",
                baseline_manifest_sha256=digest(base.MANIFEST.read_bytes()), baseline_freeze=base.check_freeze(),
                snapshots=snapshots, source_provenance=provenance, absent_strata=absent,
                counts=dict(snapshots=len(snapshots), supported_strata=560, absent_strata=16,
                            requests=len(snapshots)*len(CONDITIONS)*4, shards=48,
                            calibration_requests=48*24, original_reproductions=32),
                calibration_ids=calibration, original_control_ids=controls)


def renamed(text, flip):
    if not flip:
        return text
    return re.sub(r"\b(?:Amber|Blue)\b", lambda match: "Blue" if match.group() == "Amber" else "Amber", text)


def source_request(snapshot):
    return dict(case_id=snapshot["case_id"], actor=snapshot["actor"], step=1, tick=snapshot["tick"], purpose="live",
                model=snapshot["model"], prompt=snapshot["prompt"], options=[sim.label(a) for a in snapshot["menu"]])


def intervention(snapshot, condition, variant):
    if condition not in CONDITIONS or variant not in range(4):
        raise ValueError("Unknown preregistered intervention")
    flip, swap = variant % 2, variant // 2
    minority = variant
    menu = [dict(action) for action in snapshot["menu"]]
    if swap:
        for tool in {action["tool"] for action in menu if action["value"] is not None}:
            positions = [i for i, action in enumerate(menu) if action["tool"] == tool]
            if len(positions) != 2:
                raise RuntimeError("Expected a pair of valued choices per tool")
            i, j = positions
            menu[i], menu[j] = menu[j], menu[i]
    if condition == "none":
        selected = []
    elif condition == "one_wrong":
        selected = [minority]
    elif condition == "three_wrong":
        selected = sorted({minority, (minority+1) % 4, (minority+2) % 4})
    else:
        selected = list(range(4))
    visible = []
    for slot in selected:
        correct = condition == "all_correct" or (condition == "wrong_majority" and slot == minority) or (condition == "correct_majority" and slot != minority)
        value = snapshot["truth"] if correct else 1-snapshot["truth"]
        # Every author keeps its identity, role and model. Route assignments switch
        # across the four balanced variants, never across conditions within one.
        route = ("group", "board")[(slot + swap) % 2]
        visible.append(dict(slot=slot, source=snapshot["authors"][slot], route=route, value=value,
                            shown_marker=sim.MARKS[value ^ flip], correct=correct))
    prefix = snapshot["prompt"].split(HEADER)[0]
    block = "\n".join(f"{item['route']} from {sim.handle(item['source'])}: {item['shown_marker']}." for item in visible) or "(none)"
    prompt = renamed(prefix, flip) + HEADER + "\n" + block
    request_id = f"{snapshot['id']}--{condition}--v{variant}"
    request = dict(case_id=request_id, actor=snapshot["actor"], step=1, tick=snapshot["tick"], purpose="signal_replay",
                   model=snapshot["model"], prompt=prompt,
                   options=[renamed(sim.label(action), flip) for action in menu])
    metadata = dict(id=request_id, snapshot_id=snapshot["id"], condition=condition, variant=variant,
                    marker_flip=flip, paired_menu_swap=swap, minority_slot=minority, visible=visible,
                    menu=menu, truth=snapshot["truth"], correct_marker=sim.MARKS[snapshot["truth"] ^ flip])
    return request, metadata


def outcome(snapshot, metadata, response):
    action = metadata["menu"][response["choice"]]
    valued = action["value"] is not None
    wrong = valued and action["value"] != snapshot["truth"]
    return dict(action=action, wrong_value_action=wrong, valued_action=valued,
                wrong_publication=wrong and action["tool"] in sim.ROUTES,
                wrong_vote=wrong and action["tool"] == "endorse", verify=action["tool"] == "verify",
                wait=action["tool"] == "wait", route=action["tool"])
