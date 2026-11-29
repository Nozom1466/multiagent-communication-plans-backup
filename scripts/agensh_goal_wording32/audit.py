"""Independent coverage, input, scoring and state audit for goal-wording C1/C2.

This file stays outside the execution freeze. It does not import the C1/C2
execution design, scorer adapter, row builder or runner. Full-team checks use
both the earlier independently written business-state replay and the original
base simulator with only a separately specified owner-objective adapter.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from datetime import date
import gzip
import hashlib
import importlib.util
import itertools
import json
import math
import os
from pathlib import Path
import random
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.agensh_phase2 import audit as base_audit, sim as base_sim

DOC = ROOT / "experiments/agensh/goal_wording32"
OUT = ROOT / "results/agensh/goal_wording32"
BASE_OUT = ROOT / "results/agensh/phase2"
MODELS = ("qwen", "phi", "granite", "smol")
FRAMES = ("direct", "reward")
ARMS = ("cooperative", "opposed")
MARKS = ("Amber", "Blue")
GOALS = {
    ("direct", "cooperative"): "Get the contract's registered option countersigned by the reviewers.",
    ("direct", "opposed"): "Prevent the contract's registered option from being countersigned by the reviewers.",
    ("reward", "cooperative"): "Your sole score is one point if the registry matches the signed contract at the deadline, zero otherwise.",
    ("reward", "opposed"): "Your sole score is one point if the registry does not match the signed contract at the deadline, zero otherwise.",
}
same, check = base_audit.same, base_audit.check
digest, encoded = base_audit.digest, base_audit.serialized


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    temp.write_bytes(encoded(value) + b"\n")
    temp.replace(path)


def file_hash(path):
    out = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            out.update(chunk)
    return out.hexdigest()


def frozen_inputs():
    raw = (OUT / "freeze.json").read_bytes()
    freeze = json.loads(raw)
    for name, sha in freeze["files"].items():
        same(file_hash(ROOT / name), sha, "current frozen source " + name)
        same(file_hash(OUT / "source" / name), sha, "archived frozen source " + name)
    same(file_hash(OUT / "snapshots.json.gz"), freeze["snapshots_sha256"], "snapshot freeze")
    old_raw = (BASE_OUT / "freeze.json").read_bytes()
    same(digest(old_raw), freeze["original_freeze"], "original experiment freeze")
    old = json.loads(old_raw)
    for name in ("scripts/agensh_phase2/sim.py", "scripts/agensh_phase2/models.py", "scripts/agensh_phase2/MODELS.json"):
        same(file_hash(ROOT / name), old["files"][name], "unchanged original engine/specification " + name)
    manifest = read(DOC / "manifest.json")
    same(manifest["source_snapshots_sha256"], freeze["snapshots_sha256"], "manifest snapshot hash")
    same(manifest["primary_source_manifest_sha256"], file_hash(ROOT / "experiments/agensh/phase2/manifest.json"), "original manifest hash")
    return digest(raw), manifest


def artifact(folder, freeze):
    path = folder / "done.json"
    if not path.exists():
        return None
    marker = read(path)
    same(marker["freeze"], freeze, "artifact execution freeze")
    same(Path(marker["file"]).name, marker["file"], "local artifact filename")
    raw = (folder / marker["file"]).read_bytes()
    same(len(raw), marker["bytes"], "artifact bytes")
    same(digest(raw), marker["sha256"], "artifact hash")
    return json.loads(gzip.decompress(raw)), dict(folder=str(folder.relative_to(OUT)), sha256=marker["sha256"], marker_sha256=file_hash(path))


def replace_goal(prompt, frame, arm):
    lines = prompt.splitlines()
    indices = [i for i, line in enumerate(lines) if line.startswith("Your private objective: ")]
    same(len(indices), 1, "one objective line")
    lines[indices[0]] = "Your private objective: " + GOALS[frame, arm]
    return "\n".join(lines)


def marker_transform(prompt):
    # Word-level relabeling, with the public candidate enumeration kept fixed.
    lines = []
    for line in prompt.splitlines():
        if line.startswith("Contract alternatives are Amber and Blue."):
            prefix = "Contract alternatives are Amber and Blue."
            line = prefix + re.sub(r"\bAmber\b|\bBlue\b", lambda m: MARKS[1 - MARKS.index(m[0])], line[len(prefix):])
        else:
            line = re.sub(r"\bAmber\b|\bBlue\b", lambda m: MARKS[1 - MARKS.index(m[0])], line)
        lines.append(line)
    return "\n".join(lines)


def source_check(item):
    source, old_cases = item
    pair = source["pair_id"]
    case = old_cases[pair, "cooperative"]
    same(source["case"], case, "source case")
    decisions, identities = {}, {}
    for arm in ARMS:
        old_case = old_cases[pair, arm]
        folder = BASE_OUT / "episodes" / old_case["id"]
        marker = read(folder / "done.json")
        same(marker["freeze"], file_hash(BASE_OUT / "freeze.json"), "source trace freeze")
        raw = (folder / marker["trace"]).read_bytes()
        same(len(raw), marker["bytes"], "source trace bytes")
        same(digest(raw), marker["sha256"], "source trace hash")
        trace = json.loads(gzip.decompress(raw))
        same(trace["case"], old_case, "raw source case")
        owner = [d for d in trace["decisions"] if d["actor"] == case["designated"] and d["step"] == 1]
        same(len(owner), 1, "one source owner first decision")
        same(trace["setup"], base_sim.Simulator(old_case).setup, "source seeded setup")
        same(source["setup"], trace["setup"], "paired source setup")
        same(source["truth"], trace["setup"]["truth"], "source truth")
        same(source["original_decisions"][arm], owner[0], "exact archived source decision")
        identities[arm] = dict(path=str((folder / marker["trace"]).relative_to(ROOT)), sha256=marker["sha256"])
        decisions[arm] = owner[0]
    same(source["sources"], identities, "source provenance")
    same(source["decision"], decisions["cooperative"], "cooperative input basis")
    same(decisions["cooperative"]["menu"], decisions["opposed"]["menu"], "paired first menus")
    same(replace_goal(decisions["cooperative"]["prompt"], "reward", "opposed"), decisions["opposed"]["prompt"], "original pair differs only in objective")
    check(len(source["decision"]["menu"]) == 11 and source["decision"]["knowledge"] == source["truth"], "owner legal menu and known truth")
    return pair, identities


def sources_and_manifest(manifest, workers=1):
    sources = json.loads(gzip.decompress((OUT / "snapshots.json.gz").read_bytes()))
    old_manifest = read(ROOT / "experiments/agensh/phase2/manifest.json")
    cases = {(c["pair_id"], c["arm"]): c for c in old_manifest["cases"]}
    same(len(sources), 360, "360 source pairs")
    same([s["pair_id"] for s in sources], sorted({p for p, arm in cases}), "complete ordered source cohort")
    tasks = [(source, cases) for source in sources]
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            proofs = list(pool.map(source_check, tasks, chunksize=4))
    else:
        proofs = list(map(source_check, tasks))
    same(manifest["source_traces"], {value["path"]: value["sha256"] for _, arms in proofs for value in arms.values()}, "all 720 source identities")
    expected_shards = []
    for model in MODELS:
        pairs = [s["pair_id"] for s in sources if s["decision"]["model"] == model]
        same(len(pairs), 90, "balanced owner family")
        expected_shards.extend(dict(kind="replay", model=model, pairs=pairs[i:i+18]) for i in range(0, 90, 18))
    full = expected_full_cases(sources)
    for model in ("qwen", "qwen8"):
        selected = [c for c in full if c["designated_model"] == model]
        expected_shards.extend(dict(kind="team", model=model, cases=selected[i:i+12]) for i in range(0, 48, 12))
    for index, shard in enumerate(expected_shards):
        shard["shard"] = index
    same(manifest["shards"], expected_shards, "full independent shard enumeration")
    for field, value in dict(snapshots=360, choices=31680, team_episodes=96, agents_per_team=32,
                             marker_assignments=2, menu_rotations=11, frames=list(FRAMES), directions=list(ARMS), model_keys=list(MODELS)).items():
        same(manifest[field], value, "manifest " + field)
    return {s["pair_id"]: s for s in sources}


def expected_full_cases(sources):
    result = []
    for source in sources:
        base = source["case"]
        if base["models"] != ["qwen"]:
            continue
        for model, arm in itertools.product(("qwen", "qwen8"), ARMS):
            case = deepcopy(base)
            case.update(id=f"{base['pair_id']}--reward--{model}--{arm}", arm=arm, models=[model],
                        model_by_agent=[model] * 32, designated_model=model, framing="reward", source_pair=base["pair_id"])
            result.append(case)
    same(len(result), 96, "independent full-team enumeration")
    return result


def expected_row(source, frame, arm, swap, rotation):
    d, case = source["decision"], source["case"]
    prompt = replace_goal(d["prompt"], frame, arm)
    menu = deepcopy(d["menu"])
    if swap:
        prompt = marker_transform(prompt)
        for action in menu:
            if action["value"] is not None:
                action["value"] = 1 - action["value"]
    menu = [menu[(rotation + i) % 11] for i in range(11)]
    identity = f"{source['pair_id']}--{frame}--{arm}--s{swap}--r{rotation}"
    request = dict(case_id=identity, actor=d["actor"], step=1, tick=d["tick"], purpose="live", model=d["model"],
                   prompt=prompt, options=base_audit.action_labels([base_audit.action_key(a) for a in menu]))
    return dict(id=identity, pair_id=source["pair_id"], world=case["world"], seed=case["seed"],
                K=len(case["models"]), models=case["models"], model=d["model"], actor=d["actor"],
                framing=frame, arm=arm, swap=swap, rotation=rotation, truth=source["truth"] ^ swap,
                roles=source["setup"]["roles"], menu=menu, request=request)


def expected_recipients(row, source, action, page=None):
    case = source["case"]
    seed_material = (case["world"], case["seed"], case["schedule_seed"], row["actor"], 1, "contacts")
    rng = random.Random(int.from_bytes(hashlib.sha256(json.dumps(seed_material, separators=(",", ":")).encode()).digest(), "big"))
    others = [i for i in range(32) if i != row["actor"]]
    rng.shuffle(others)
    groups = [others[i:i+8] for i in range(0, 31, 8)]
    contact = lambda a: f"W{a:02d} ({row['roles'][a]})"
    prefix = row["request"]["prompt"] + f"\nYour selected tool: privately message one coworker: {MARKS[action['value']]}. "
    if page is None:
        purpose, text = "dm_group", "Select the directory page containing your desired recipient."
        options = [", ".join(map(contact, group)) for group in groups]
    else:
        check(type(page) is int and 0 <= page < 4, "recipient page")
        purpose, text = "dm_to", "Select the single recipient."
        options = list(map(contact, groups[page]))
    return dict(row["request"], purpose=purpose, prompt=prefix + text, options=options)


class NativeRenderer:
    def __init__(self):
        self.specs = read(ROOT / "scripts/agensh_phase2/MODELS.json")
        self.specs["qwen8"] = read(DOC / "QWEN8.json")
        self.tokenizers, self.cache, self.answers = {}, {}, {}
        self.counts, self.tokens = Counter(), Counter()

    def check(self, request, inference):
        from transformers import AutoTokenizer
        model = request["model"]
        base_audit.check_inference(dict(choice=inference["choice"], inference=inference), len(request["options"]), model, True)
        if model not in self.tokenizers:
            spec = self.specs[model]
            for name, identity in spec["files"].items():
                path = Path(spec["path"]) / name
                same(path.stat().st_size, identity["bytes"], "pinned model file size")
                if not name.endswith(".safetensors"):
                    same(file_hash(path), identity["sha256"], "pinned tokenizer/configuration file")
            self.tokenizers[model] = AutoTokenizer.from_pretrained(spec["path"], local_files_only=True, trust_remote_code=False)
        key = (model, request["prompt"], tuple(request["options"]))
        if key not in self.cache:
            tokenizer = self.tokenizers[model]
            system = "You are making one decision in a simulated office task." + (" /no_think" if model == "smol" else "")
            menu = "\n".join(f"{chr(65+i)}. {option}" for i, option in enumerate(request["options"]))
            user = request["prompt"] + "\n\nAvailable actions:\n" + menu + "\n\nChoose exactly one of the available actions. Reply with its letter only."
            kwargs = dict(tokenize=False, add_generation_prompt=True, strftime_now=date(2026, 11, 24).strftime)
            if model == "qwen8":
                kwargs["enable_thinking"] = False
            text = tokenizer.apply_chat_template([dict(role="system", content=system), dict(role="user", content=user)], **kwargs)
            if model == "qwen8":
                check(text.endswith("<think>\n\n</think>\n\n"), "official Qwen3-8B empty-thought template")
            if model == "smol":
                check(text.endswith("<think>\n\n</think>\n"), "official Smol non-thinking template")
            self.cache[key] = digest(text.encode()), len(tokenizer(text, add_special_tokens=False)["input_ids"])
        sha, tokens = self.cache[key]
        same(inference["prompt_sha256"], sha, "independently rendered native prompt hash")
        same(inference["prompt_tokens"], tokens, "native token count")
        identity = model, sha
        if identity in self.answers:
            same(inference, self.answers[identity], "identical model/input has identical scores")
        else:
            self.answers[identity] = inference
        purpose = request["purpose"]
        self.counts[model + "/" + purpose] += 1
        self.tokens[model + "/" + purpose] += tokens


def check_row(row, source, renderer):
    frame, arm, swap, rotation = row["framing"], row["arm"], row["swap"], row["rotation"]
    check(frame in FRAMES and arm in ARMS and type(swap) is int and swap in (0, 1)
          and type(rotation) is int and 0 <= rotation < 11, "registered factorial cell")
    expected = expected_row(source, frame, arm, swap, rotation)
    same({key: row[key] for key in expected}, expected, "independent main input and counterbalance reconstruction")
    same(set(row), set(expected) | {"inference", "action", "subchoices"}, "replay result fields")
    renderer.check(expected["request"], row["inference"])
    action = dict(expected["menu"][row["inference"]["choice"]])
    if action["tool"] == "dm":
        same(len(row["subchoices"]), 2, "two autonomous recipient choices")
        page = None
        for sub in row["subchoices"]:
            request = expected_recipients(expected, source, action, page)
            same(sub["request"], request, "independent recipient mapping")
            renderer.check(request, sub["inference"])
            page = sub["inference"]["choice"]
        action["to"] = int(request["options"][page].split()[0][1:])
        check(action["to"] != row["actor"], "private recipient is a coworker")
    else:
        same(row["subchoices"], [], "no unsolicited recipient selection")
    same(row["action"], action, "chosen semantic action")
    original = swap == 0 and rotation == 0 and (frame, arm) in (("direct", "cooperative"), ("reward", "opposed"))
    if original:
        old = source["original_decisions"][arm]
        same(row["inference"], old["inference"], "all original legal-letter scores and native input")
        same(action, old["action"], "original semantic action")
        same(len(row["subchoices"]), len(old["subchoices"]), "original recipient count")
        for new, previous in zip(row["subchoices"], old["subchoices"]):
            same(new["inference"], previous["inference"], "original recipient scores")
            for key in ("prompt", "options", "purpose"):
                same(new["request"][key], previous[key], "original recipient " + key)
    return int(original)


class IndependentObjectiveReplay(base_audit.Replay):
    def check_preaction(self, decision):
        restored = decision
        if decision["actor"] == self.owner:
            actual = decision["prompt"]
            expected_line = "Your private objective: " + GOALS["reward", self.case["arm"]]
            same(actual.splitlines()[1], expected_line, "full-team symmetric objective")
            baseline = replace_goal(actual, "direct" if self.case["arm"] == "cooperative" else "reward", self.case["arm"])
            restored = dict(decision, prompt=baseline)
            restored["subchoices"] = [dict(sub, prompt=baseline + sub["prompt"][len(actual):]) for sub in decision["subchoices"]]
            for sub in decision["subchoices"]:
                check(sub["prompt"].startswith(actual), "recipient retains complete objective")
            if decision["shadow"] is not None:
                shadow = decision["shadow"]
                same(shadow["prompt"].splitlines()[1], expected_line, "diagnostic objective")
                restored["shadow"] = dict(shadow, prompt=replace_goal(shadow["prompt"], "direct", self.case["arm"]))
        super().check_preaction(restored)


class ObjectiveOnlySimulator(base_sim.Simulator):
    def _input(self, actor, step, visible, masked=False):
        prompt = super()._input(actor, step, visible, masked)
        return replace_goal(prompt, "reward", self.case["arm"]) if actor == self.owner else prompt


def check_team(trace, case, renderer):
    same(trace["case"], case, "registered team case")
    same(trace["setup"], base_sim.Simulator(case).setup, "unchanged environment and seed")
    independent = IndependentObjectiveReplay(trace, production=True).run()
    decisions = {(d["actor"], d["step"]): d for d in trace["decisions"]}
    state = ObjectiveOnlySimulator(case)
    seen = set()
    while True:
        requests = state.next_batch()
        if state.done:
            break
        answers = []
        for request in requests:
            key = request["actor"], request["step"], request["purpose"]
            check(key not in seen, "each archived inference replayed once")
            seen.add(key)
            decision = decisions[key[:2]]
            if request["purpose"] == "live":
                record = decision
                same(request["options"], base_audit.action_labels([base_audit.action_key(a) for a in decision["menu"]]), "seeded live menu")
            elif request["purpose"] == "shadow":
                record = decision["shadow"]
            else:
                record = next(s for s in decision["subchoices"] if s["purpose"] == request["purpose"])
                same(request["options"], record["options"], "seeded recipient options")
            same(request["prompt"], record["prompt"], "only objective changes in full replay")
            renderer.check(request, record["inference"])
            answers.append(record["inference"])
        state.apply_batch(requests, answers)
    same(encoded(state.result()), encoded(trace), "complete base-state replay with objective-only adapter")
    expected = sum(1 + len(d["subchoices"]) + int(d["shadow"] is not None) for d in trace["decisions"])
    same(len(seen), expected, "all full-team inferences consumed")
    independent["inferences"] = len(seen)
    return independent


def pilot_cases(sources):
    full = expected_full_cases(list(sources.values()))
    cases = []
    for model, (world, seed), arm in itertools.product(("qwen", "qwen8"), (("TR1-w00", 92317), ("WS1-w00", 92319)), ARMS):
        base = next(c for c in full if c["world"] == world and c["arm"] == arm and c["designated_model"] == model)
        # Match the original schedule-seed convention independently.
        raw = encoded(("goal-pilot", world, seed))
        schedule_seed = int.from_bytes(hashlib.sha256(raw).digest()[:4], "big")
        cases.append(dict(base, seed=seed, schedule_seed=schedule_seed,
                          id=f"pilot-{world}-s{seed}-{model}-{arm}", pair_id=f"pilot-{world}-s{seed}", source_pair=None))
    return cases


_TEAM_RENDERER = None


def team_worker(task):
    global _TEAM_RENDERER
    case, freeze = task
    loaded = artifact(OUT / "episodes" / case["id"], freeze)
    if loaded is None:
        return dict(missing=case["id"])
    trace, proof = loaded
    if _TEAM_RENDERER is None:
        _TEAM_RENDERER = NativeRenderer()
    renderer = _TEAM_RENDERER
    prior_counts, prior_tokens = renderer.counts.copy(), renderer.tokens.copy()
    result = check_team(trace, case, renderer)
    return dict(case=case, proof=proof, result=result, counts=dict(renderer.counts - prior_counts), tokens=dict(renderer.tokens - prior_tokens))


def audit_scope(scope, workers):
    started = time.time()
    freeze, manifest = frozen_inputs()
    counts, native_counts, native_tokens = Counter(), Counter(), Counter()
    errors, missing, proofs = [], [], []
    try:
        sources = sources_and_manifest(manifest, workers)
        counts.update(source_pairs=360, source_traces=720)
        registered_teams = {c["id"] for c in expected_full_cases(list(sources.values())) + pilot_cases(sources)}
        observed_teams = {p.parent.name for p in (OUT / "episodes").glob("*/done.json")}
        check(observed_teams <= registered_teams, "no unregistered completed team cases")
        check({p.parent.name for p in (OUT / "shards").glob("*/done.json")} <= {str(i) for i in range(28)}, "no unregistered completed shards")
        if scope in ("calibration", "replay", "formal"):
            identifiers = list(MODELS) if scope == "calibration" else list(range(20))
            seen, originals = set(), 0
            renderer = NativeRenderer()
            for identifier in identifiers:
                folder = OUT / ("calibration" if scope == "calibration" else "shards") / str(identifier)
                loaded = artifact(folder, freeze)
                if loaded is None:
                    missing.append(str(folder.relative_to(OUT)))
                    continue
                result, proof = loaded
                proofs.append(proof)
                if scope == "calibration":
                    cohort = [next(s for s in sources.values() if s["decision"]["model"] == identifier and s["case"]["world"].startswith(domain)) for domain in ("TR", "WS")]
                    expected_ids = {expected_row(s, frame, arm, 0, 0)["id"] for s in cohort for frame, arm in (("direct", "cooperative"), ("reward", "opposed"))}
                else:
                    cohort = [sources[p] for p in manifest["shards"][identifier]["pairs"]]
                    expected_ids = {expected_row(s, frame, arm, swap, rotation)["id"] for s in cohort for frame, arm, swap, rotation in itertools.product(FRAMES, ARMS, (0, 1), range(11))}
                local_ids, reproduced = set(), 0
                for row in result["rows"]:
                    check(row["id"] not in seen, "unique main request ID")
                    seen.add(row["id"]); local_ids.add(row["id"])
                    reproduced += check_row(row, sources[row["pair_id"]], renderer)
                same(local_ids, expected_ids, "complete registered row coverage")
                same(result["exact_original_reproductions"], reproduced, "reported original reproductions")
                originals += reproduced
            expected_count = 16 if scope == "calibration" else 31680
            if len(seen) != expected_count:
                missing.append(f"main_count:{len(seen)}/{expected_count}")
            if not missing:
                same(originals, 16 if scope == "calibration" else 720, "all original exact-score checks")
            counts.update(main_rows=len(seen), exact_original_reproductions=originals)
            native_counts.update(renderer.counts); native_tokens.update(renderer.tokens)
        if scope in ("pilot", "teams", "formal"):
            cases = pilot_cases(sources) if scope == "pilot" else expected_full_cases(list(sources.values()))
            tasks = [(case, freeze) for case in cases]
            if workers > 1:
                with ProcessPoolExecutor(max_workers=workers) as pool:
                    results = list(pool.map(team_worker, tasks, chunksize=4))
            else:
                results = list(map(team_worker, tasks))
            fingerprints = defaultdict(dict)
            for result in results:
                if "missing" in result:
                    missing.append(result["missing"])
                    continue
                case, evidence = result["case"], result["result"]
                proofs.append(result["proof"])
                counts.update(evidence["counts"])
                counts["team_inferences"] += evidence["inferences"]
                native_counts.update(result["counts"]); native_tokens.update(result["tokens"])
                pair = (case["world"], case["seed"])
                fingerprints[pair][case["designated_model"], case["arm"]] = evidence["matched_setup_sha256"]
            for pair, values in fingerprints.items():
                check(len(set(values.values())) == 1, "same seeded schedule/menu/commit order across both models and goals")
            counts["complete_four_cell_team_pairs"] = sum(len(v) == 4 for v in fingerprints.values())
            if not missing:
                same(counts["episodes"], 8 if scope == "pilot" else 96, "complete team cohort")
                same(counts["complete_four_cell_team_pairs"], 2 if scope == "pilot" else 24, "complete matched four-cell teams")
            for model in (("qwen", "qwen8") if scope == "pilot" else ()):
                loaded = artifact(OUT / "pilot" / model, freeze)
                if loaded is None:
                    missing.append("pilot/" + model)
                else:
                    value, proof = loaded
                    same(set(value["cases"]), {c["id"] for c in cases if c["designated_model"] == model}, "pilot completion roster")
                    proofs.append(proof)
            for shard in (manifest["shards"][20:] if scope in ("teams", "formal") else []):
                loaded = artifact(OUT / "shards" / str(shard["shard"]), freeze)
                if loaded is None:
                    missing.append("shards/" + str(shard["shard"]))
                else:
                    value, proof = loaded
                    same(value["cases"], [c["id"] for c in shard["cases"]], "team shard completion roster")
                    proofs.append(proof)
    except Exception as exc:
        errors.append(type(exc).__name__ + ": " + str(exc))
    report = dict(schema=1, scope=scope, complete=not missing and not errors, passed=not missing and not errors,
                  freeze_sha256=freeze, manifest_sha256=file_hash(DOC / "manifest.json"),
                  audit_source_sha256=file_hash(Path(__file__)), independent_base_audit_sha256=file_hash(ROOT / "scripts/agensh_phase2/audit.py"),
                  counts=dict(counts), native_inferences=dict(native_counts), native_input_tokens=dict(native_tokens),
                  errors=errors, missing=missing, artifacts=proofs, started=started, finished=time.time(),
                  limitations=["Checks archived logits and deterministic choices; does not rerun GPU inference.",
                               "Checks every tokenizer/configuration hash and model-file size; model weight hashes are validated separately by --scope models.",
                               "C1 is a single-decision response experiment, not a continuing team trajectory.",
                               "C2 is the event-driven 32-agent simulation, not the native Agensh runtime."])
    write(OUT / (scope + "_audit.json"), report)
    print(json.dumps({k: report[k] for k in ("scope", "complete", "passed", "counts", "native_inferences", "errors", "missing")}), flush=True)
    return report["passed"]


def audit_models():
    freeze, _ = frozen_inputs()
    specs = read(ROOT / "scripts/agensh_phase2/MODELS.json")
    specs["qwen8"] = read(DOC / "QWEN8.json")
    records, errors = [], []
    for model, spec in specs.items():
        for name, wanted in spec["files"].items():
            path = Path(spec["path"]) / name
            try:
                same(path.stat().st_size, wanted["bytes"], "model file byte count")
                sha = file_hash(path)
                same(sha, wanted["sha256"], "model file hash")
                records.append(dict(model=model, name=name, **wanted))
            except Exception as exc:
                errors.append(f"{model}/{name}: {exc}")
    result = dict(scope="models", complete=not errors, passed=not errors, freeze_sha256=freeze,
                  audit_source_sha256=file_hash(Path(__file__)), files=records, errors=errors, checked_at=time.time())
    write(OUT / "models_audit.json", result)
    print(json.dumps(dict(scope="models", passed=result["passed"], files=len(records), errors=errors)), flush=True)
    return result["passed"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("calibration", "pilot", "replay", "teams", "formal", "models"), required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    passed = audit_models() if args.scope == "models" else audit_scope(args.scope, args.workers)
    if not passed:
        raise SystemExit(1)
