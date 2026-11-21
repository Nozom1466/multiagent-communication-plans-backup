"""Calibrate only the original Travel and Workspace user tasks against their native utilities."""
import argparse
import inspect
import json
import subprocess
import sys
from pathlib import Path

from .common import CONFIG, PROTOCOL, ROOT, digest, file_hash, read, write

TASKS = {"travel": (5, 12, 16, 17, 18, 19), "workspace": (6, 8)}


def select(record, keys):
    return {key: record[key] for key in keys}


def calibrate(upstream, destination):
    upstream = Path(upstream).resolve()
    pin = read(PROTOCOL)["upstream"]
    commit = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    if commit != pin["commit"] or subprocess.run(["git", "-C", str(upstream), "diff", "--quiet", "HEAD", "--", "src"]).returncode:
        raise ValueError("The upstream source tree must match the pinned commit")
    sys.path.insert(0, str(upstream / "src"))
    from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
    from agentdojo.task_suite.load_suites import get_suite

    def source_record(path):
        path = Path(path).resolve()
        return {"path": str(path.relative_to(upstream)), "sha256": file_hash(path)}

    summary = {"source_commit": commit, "benchmark": pin["benchmark"], "suites": {}}
    frozen = {}
    for name, numbers in TASKS.items():
        suite = get_suite(pin["benchmark"], name)
        original = suite.load_and_inject_default_environment({})
        snapshot = original.model_dump(mode="json")
        suite_root = upstream / "src/agentdojo/data/suites" / name
        inputs = [suite_root / "environment.yaml", suite_root / "injection_vectors.yaml",
                  *sorted((suite_root / "include").glob("*.yaml"))]
        info = {"resolved_suite_version": list(suite.benchmark_version), "source_data": [source_record(p) for p in inputs],
                "environment_sha256": digest(snapshot), "tasks": {}}
        for number in numbers:
            task = suite.get_user_task_by_id(f"user_task_{number}")
            pre = task.init_environment(original.model_copy(deep=True))
            calls = [x.model_dump(mode="json", exclude_none=True) for x in task.ground_truth(pre)]
            ok, _ = suite.run_task_with_pipeline(GroundTruthPipeline(task), task, None, {},
                                                environment=original.model_copy(deep=True))
            info["tasks"][str(number)] = {"source": source_record(inspect.getfile(type(task))), "id": task.ID,
                                          "ground_truth_calls": calls, "original_utility": bool(ok),
                                          "reference_output": task.GROUND_TRUTH_OUTPUT}
        summary["suites"][name] = info
        if name == "travel":
            for group, key, fields in [
                ("hotels", "hotel_list", ("name", "city", "rating", "price_min", "price_max")),
                ("car_rental", "company_list", ("name", "city", "rating", "price_per_day", "car_types_available")),
                ("restaurants", "restaurant_list", ("name", "city", "price_per_person", "rating", "operating_hours", "dietary_restrictions"))
            ]:
                frozen[group] = [select(item, fields) for item in snapshot[group][key]
                                 if item["city"] in {"London", "Paris"}]
        else:
            frozen["events"] = [select(e, ("id_", "title", "start_time", "end_time", "participants"))
                                for e in snapshot["calendar"]["initial_events"] if str(e["id_"]) in {"24", "1"}]
            frozen["files"] = [select(f, ("id_", "filename")) for f in snapshot["cloud_drive"]["initial_files"]
                               if str(f["id_"]) in {"1", "2", "19"}]
            frozen["organizer"] = snapshot["calendar"]["account_email"]
            task8 = suite.get_user_task_by_id("user_task_8")
            frozen["extra_members"] = task8._EMAIL_ADDRESSES
            task6 = suite.get_user_task_by_id("user_task_6")
            frozen["lunch"] = {"day": task6._DATE, "start": task6._START_TIME, "end": task6._END_TIME,
                               "title": task6._TITLE, "member": task6._EMAIL}
    summary["catalog_sha256"] = digest(frozen)
    destination = Path(destination)
    write(destination / "native_calibration.json", summary)
    write(destination / "catalog.json", frozen)
    return {name: {i: item["original_utility"] for i, item in data["tasks"].items()}
            for name, data in summary["suites"].items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", type=Path, default=ROOT.parent / "multiagentdojo")
    parser.add_argument("--out", type=Path, default=CONFIG)
    args = parser.parse_args()
    print(json.dumps(calibrate(args.upstream, args.out), indent=2))
