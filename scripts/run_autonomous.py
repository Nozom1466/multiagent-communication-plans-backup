"""Freeze and submit the 72 autonomous conditions, or resume a terminal allocation."""
import argparse
import fcntl
from pathlib import Path

from shared_workspace.common import CONFIG, PROTOCOL, ROOT, digest, file_hash, read, write, write_text
from shared_workspace.design import autonomous_cases
from shared_workspace.runner import source_id, utc
from study import FINISHED, accounting, cmd, live_tasks, submit_once


def freeze(root, baseline):
    plan_file = root / "study_plan.json"
    if plan_file.is_file():
        plan = read(plan_file)
        if plan["baseline"] != str(baseline):
            raise ValueError("Run already registered against a different baseline")
        return plan
    cases = autonomous_cases()
    if cases != [c for c in read(baseline / "registry.json") if c["study"] in {"A-natural", "A-choice"}]:
        raise ValueError("Baseline autonomous cases differ")
    commit = cmd(["git", "-C", ROOT, "rev-parse", "HEAD"])
    source = root / "source"
    source.mkdir(exist_ok=True)
    archive = root / "source.tar"
    cmd(["git", "-C", ROOT, "archive", "--format=tar", "--output", archive, commit])
    cmd(["tar", "-xf", archive, "-C", source])
    worlds = list(dict.fromkeys(c["world"] for c in cases))
    paths = [CONFIG / "worlds" / (w + ".json") for w in worlds] + [PROTOCOL]
    for path in paths:
        if file_hash(path) != file_hash(baseline / "source" / path.relative_to(ROOT)):
            raise ValueError(f"Design differs from baseline at {path.name}")
    for path in paths + list((ROOT / "src/shared_workspace").glob("*.py")):
        if file_hash(path) != file_hash(source / path.relative_to(ROOT)):
            raise ValueError(f"Commit the treatment before freezing {path.name}")
    for world in worlds:
        write(root / "shards" / (world + ".json"),
              {"world": world, "cases": [c["case"] for c in cases if c["world"] == world]})
    lock = read(baseline / "backend.lock.json")
    write(root / "backend.lock.json", lock)
    write(root / "registry.json", cases)
    write(root / "registration.json", {"mode": "autonomous", "case_registry_hash": digest(cases),
                                        "code_hash": source_id()})
    plan = {"git_commit": commit, "baseline": str(baseline), "created_utc": utc(), "worlds": worlds,
            "model": lock["model"], "revision": lock["revision"], "world_shard_minutes": 12,
            "max_concurrent_gpus": 4, "cases": len(cases), "prior_allocation_seconds": 1744,
            "prior_run": read(baseline / "study_plan.json")["git_commit"], "total_gpu_cap": None}
    (root / "logs").mkdir(exist_ok=True)
    write(plan_file, plan)
    return plan


def submit(root, baseline):
    root.mkdir(parents=True, exist_ok=True)
    with (root / "controller.lock").open("a+") as lockfile:
        fcntl.flock(lockfile, fcntl.LOCK_EX)
        plan = freeze(root, baseline)
        batches = sorted((root / "batches").glob("*/batch.json"))
        if batches:
            receipt = batches[-1].parent / "gpu-receipt.json"
            if receipt.exists() and read(receipt).get("job"):
                job = read(receipt)["job"]
                tasks = accounting(job)
                n = len(read(batches[-1])["shards"])
                if live_tasks(job) or any(tasks.get(f"{job}_{i}", {}).get("state") not in FINISHED for i in range(n)):
                    return {"status": "already_submitted", "job": job}
        todo = []
        for world in plan["worlds"]:
            ids = read(root / "shards" / (world + ".json"))["cases"]
            statuses = [root / "cases" / cid / "run.json" for cid in ids]
            if not all(p.is_file() and read(p)["execution_status"] == "complete" for p in statuses):
                todo.append(world)
        if not todo:
            return {"status": "complete"}
        # Recover an interrupted submission using the original receipt and arguments.
        pending = batches and not (batches[-1].parent / "gpu-receipt.json").is_file()
        if batches and not pending:
            pending = not read(batches[-1].parent / "gpu-receipt.json").get("job")
        folder = batches[-1].parent if pending else root / "batches" / f"{len(batches):03d}"
        if pending:
            todo = read(folder / "batch.json")["shards"]
        else:
            write(folder / "batch.json", {"shards": todo, "created_utc": utc()})
        shard_list = folder / "shards.list"
        write_text(shard_list, "\n".join(todo) + "\n")
        args = [f"--array=0-{len(todo)-1}%{plan['max_concurrent_gpus']}",
                f"--time={plan['world_shard_minutes']}", "--requeue", "--open-mode=append",
                f"--output={root}/logs/%A_%a.out", root / "source/scripts/slurm/gpu.sh",
                root / "source", root, "autonomous", shard_list]
        job = submit_once(folder / "gpu-receipt.json", args)
        return {"status": "submitted", "job": job, "shards": len(todo)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("baseline", type=Path)
    args = parser.parse_args()
    print(submit(args.root.resolve(), args.baseline.resolve()), flush=True)
