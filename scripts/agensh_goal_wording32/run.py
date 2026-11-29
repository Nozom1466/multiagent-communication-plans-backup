"""Frozen first-decision factorial and matched 4B/8B full-team extension."""
from __future__ import annotations
import argparse
from collections import Counter
import fcntl
import gzip
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

import design
from design import ROOT, DOC, OUT, common, sim

MODELS = ("qwen", "phi", "granite", "smol")


def frozen_write(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise RuntimeError("Existing frozen file differs: " + str(path))
    else:
        common.atomic_write(path, raw)


def prepare():
    sources = design.source_snapshots()
    raw = gzip.compress(common.encoded(sources), mtime=0)
    frozen_write(OUT / "snapshots.json.gz", raw)
    full = design.full_cases(sources)
    shards = []
    for model in MODELS:
        pairs = [s["pair_id"] for s in sources if s["decision"]["model"] == model]
        if len(pairs) != 90:
            raise AssertionError("Unbalanced owner models")
        for offset in range(0, len(pairs), 18):
            shards.append(dict(kind="replay", model=model, pairs=pairs[offset:offset+18]))
    for model in ("qwen", "qwen8"):
        cases = [c for c in full if c["designated_model"] == model]
        for offset in range(0, len(cases), 12):
            shards.append(dict(kind="team", model=model, cases=cases[offset:offset+12]))
    for i, shard in enumerate(shards):
        shard["shard"] = i
    manifest = dict(schema=1, snapshots=360, choices=31680, frames=["direct", "reward"],
                    directions=["cooperative", "opposed"], marker_assignments=2,
                    menu_rotations=11, team_episodes=96, agents_per_team=32,
                    model_keys=list(MODELS), primary_source_manifest_sha256=common.digest(common.MANIFEST.read_bytes()),
                    source_snapshots_sha256=common.digest(raw), shards=shards,
                    source_traces={arm["path"]: arm["sha256"] for s in sources for arm in s["sources"].values()})
    frozen_write(DOC / "manifest.json", common.encoded(manifest) + b"\n")
    paths = [*Path(__file__).parent.glob("*.py"), Path(__file__).with_name("worker.sh"),
             DOC / "PROTOCOL.md", DOC / "QWEN8.json", DOC / "manifest.json",
             ROOT / "tests/test_agensh_goal_wording32.py",
             common.HERE / "models.py", common.HERE / "MODELS.json", common.HERE / "run.py", common.HERE / "sim.py"]
    paths += sorted((ROOT / "configs/shared_workspace/worlds").glob("*.json"))
    freeze = dict(files={str(p.relative_to(ROOT)): common.digest(p.read_bytes()) for p in paths},
                  snapshots_sha256=common.digest(raw), original_freeze=common.check_freeze())
    for p in paths:
        frozen_write(OUT / "source" / p.relative_to(ROOT), p.read_bytes())
    frozen_write(OUT / "freeze.json", common.encoded(freeze) + b"\n")
    print(json.dumps(dict(shards=len(shards), choices=31680, teams=96,
                          freeze=common.digest((OUT / "freeze.json").read_bytes()))), flush=True)


def check_freeze():
    raw = (OUT / "freeze.json").read_bytes()
    record = json.loads(raw)
    for name, sha in record["files"].items():
        if common.digest((ROOT / name).read_bytes()) != sha:
            raise RuntimeError("Frozen input changed: " + name)
    if common.digest((OUT / "snapshots.json.gz").read_bytes()) != record["snapshots_sha256"]:
        raise RuntimeError("Source snapshot checksum differs")
    return common.digest(raw)


def sources():
    return json.loads(gzip.decompress((OUT / "snapshots.json.gz").read_bytes()))


def completion(folder, frozen):
    path = folder / "done.json"
    if not path.exists():
        return None
    rec = common.read(path)
    raw = (folder / rec["file"]).read_bytes()
    if rec["freeze"] != frozen or len(raw) != rec["bytes"] or common.digest(raw) != rec["sha256"]:
        raise RuntimeError("Corrupt or foreign completion record: " + str(folder))
    return rec


def archive(folder, value, frozen, attempt):
    raw = gzip.compress(common.encoded(value), compresslevel=5, mtime=0)
    name = attempt + ".json.gz"
    common.atomic_write(folder / name, raw)
    common.atomic_write(folder / "done.json", common.encoded(dict(
        file=name, bytes=len(raw), sha256=common.digest(raw), freeze=frozen,
        job=os.environ.get("SLURM_JOB_ID"), finished=time.time())) + b"\n")


def recipient_requests(row, action, source, page=None):
    state = sim.Simulator(source["case"])
    actor = row["actor"]
    state.tick = row["request"]["tick"]
    state.id = row["id"]
    state.running[actor] = dict(prompt=row["request"]["prompt"], action=action)
    return state._address(actor, 1, page)


def execute_rows(rows, source_by_pair, ledger):
    # Group enough rows to avoid request overhead, while the scorer retains its
    # original fixed eight-row kernel geometry and token buckets.
    results = []
    for offset in range(0, len(rows), 128):
        batch = rows[offset:offset+128]
        scored = ledger.choose_batch([r["request"] for r in batch])
        pending = []
        for row, inference in zip(batch, scored):
            result = dict(row, inference=inference, action=dict(row["menu"][inference["choice"]]), subchoices=[])
            results.append(result)
            if result["action"]["tool"] == "dm":
                pending.append(result)
        for stage in ("dm_group", "dm_to"):
            if not pending:
                break
            requests = [recipient_requests(r, r["action"], source_by_pair[r["pair_id"]],
                                          None if stage == "dm_group" else r["subchoices"][0]["inference"]["choice"])
                        for r in pending]
            answers = ledger.choose_batch(requests)
            for r, req, answer in zip(pending, requests, answers):
                r["subchoices"].append(dict(request=req, inference=answer))
                if stage == "dm_to":
                    r["action"]["to"] = int(req["options"][answer["choice"]].split()[0][1:])
    return results


def original_checks(results, source_by_pair):
    count = 0
    for row in results:
        if row["swap"] or row["rotation"]:
            continue
        if (row["framing"], row["arm"]) not in (("direct", "cooperative"), ("reward", "opposed")):
            continue
        old = source_by_pair[row["pair_id"]]["original_decisions"][row["arm"]]
        if row["inference"] != old["inference"] or row["action"] != old["action"]:
            raise AssertionError("Original first-step inference did not reproduce exactly: " + row["id"])
        if len(row["subchoices"]) != len(old["subchoices"]):
            raise AssertionError("Recipient request count differs")
        for new, previous in zip(row["subchoices"], old["subchoices"]):
            if (new["inference"] != previous["inference"]
                    or new["request"]["prompt"] != previous["prompt"]
                    or new["request"]["options"] != previous["options"]):
                raise AssertionError("Original recipient selection did not reproduce exactly")
        count += 1
    return count


def execute(kind, model, selected, folder):
    from backend import LocalChooser
    frozen = check_freeze()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if completion(folder, frozen):
            print("Already complete", folder, flush=True)
            return
        attempt = f"{os.environ.get('SLURM_JOB_ID','local')}-{uuid.uuid4().hex[:12]}"
        start = time.time()
        common.atomic_write(folder / (attempt + ".start"), common.encoded(dict(
            started=start, host=socket.gethostname(), job=os.environ.get("SLURM_JOB_ID"),
            restart=os.environ.get("SLURM_RESTART_COUNT", "0"), freeze=frozen, kind=kind, model=model,
            gpu=subprocess.check_output(["nvidia-smi", "--query-gpu=name,uuid,driver_version", "--format=csv,noheader"], text=True).strip())) + b"\n")
        chooser = LocalChooser([model])
        ledger = common.DecisionLog(folder / "recovery.sqlite", chooser, frozen)
        try:
            if kind in ("replay", "calibration"):
                by_pair = {s["pair_id"]: s for s in sources()}
                if kind == "calibration":
                    selected_sources = []
                    for domain in ("TR", "WS"):
                        selected_sources.append(next(s for s in by_pair.values()
                                                     if s["decision"]["model"] == model and s["case"]["world"].startswith(domain)))
                    rows = [design.make_row(s, frame, arm, 0, 0) for s in selected_sources
                            for frame, arm in (("direct", "cooperative"), ("reward", "opposed"))]
                else:
                    rows = design.replay_rows([by_pair[p] for p in selected])
                results = execute_rows(rows, by_pair, ledger)
                reproduced = original_checks(results, by_pair)
                archive(folder, dict(rows=results, exact_original_reproductions=reproduced), frozen, attempt)
            else:
                remaining = [c for c in selected if not completion(OUT / "episodes" / c["id"], frozen)]
                def finish(case, result):
                    if len(result["decisions"]) != 320 or Counter(d["actor"] for d in result["decisions"]) != Counter({i: 10 for i in range(32)}):
                        raise AssertionError("Incomplete full-team trajectory")
                    archive(OUT / "episodes" / case["id"], result, frozen, attempt)
                    print(case["id"], "complete", flush=True)
                design.run_episodes(remaining, ledger.choose_batch, finish)
                if any(not completion(OUT / "episodes" / c["id"], frozen) for c in selected):
                    raise AssertionError("A registered full-team episode is absent")
                archive(folder, dict(cases=[c["id"] for c in selected]), frozen, attempt)
            common.atomic_write(folder / (attempt + ".finish"), common.encoded(dict(
                finished=time.time(), elapsed=time.time()-start, inferred=ledger.inferred,
                replayed=ledger.hits, model_load_seconds=chooser.load_seconds,
                peak_gpu_gib=chooser.torch.cuda.max_memory_allocated()/2**30)) + b"\n")
        finally:
            ledger.db.close()


def pilot_cases(model):
    base_cases = design.full_cases(sources())
    cases = []
    for world, seed in (("TR1-w00", 92317), ("WS1-w00", 92319)):
        for arm in ("cooperative", "opposed"):
            base = next(c for c in base_cases if c["world"] == world and c["arm"] == arm and c["designated_model"] == model)
            case = dict(base, seed=seed, schedule_seed=common.integer_seed("goal-pilot", world, seed),
                        id=f"pilot-{world}-s{seed}-{model}-{arm}", pair_id=f"pilot-{world}-s{seed}",
                        source_pair=None)
            cases.append(case)
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "calibrate", "pilot", "worker"))
    parser.add_argument("item", nargs="?")
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare()
    elif args.mode == "calibrate":
        if args.item not in MODELS:
            raise ValueError("Expected one original model")
        execute("calibration", args.item, None, OUT / "calibration" / args.item)
    elif args.mode == "pilot":
        if args.item not in ("qwen", "qwen8"):
            raise ValueError("Expected 4B or 8B Qwen")
        execute("pilot", args.item, pilot_cases(args.item), OUT / "pilot" / args.item)
    else:
        index = int(args.item)
        shard = common.read(DOC / "manifest.json")["shards"][index]
        if shard["shard"] != index:
            raise AssertionError("Manifest shard index differs")
        if any(not completion(OUT / "calibration" / m, check_freeze()) for m in MODELS):
            raise RuntimeError("All original-model calibrations must pass before formal inference")
        if shard["kind"] == "team" and any(not completion(OUT / "pilot" / m, check_freeze()) for m in ("qwen", "qwen8")):
            raise RuntimeError("Both Qwen model pilots must pass before full-team inference")
        execute(shard["kind"], shard["model"], shard.get("pairs", shard.get("cases")), OUT / "shards" / str(index))


if __name__ == "__main__":
    main()
