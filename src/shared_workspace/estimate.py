"""Project the registered workload from six single-GPU engineering cases."""
import argparse
import math
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

from .common import read, write
from .design import PRIORITY, branch, calibration_cases, lookup, registry

MARGIN = 0.25


def allocation_records(job_ids):
    if not job_ids:
        return []
    cmd = ["sacct", "-X", "--duplicates", "-nP", "-j", ",".join(job_ids),
           "-o", "JobIDRaw,Submit,Start,End,State,ElapsedRaw,AllocTRES"]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    rows = []
    for line in result.stdout.splitlines():
        job, submitted, start, end, state, seconds, tres = line.split("|")
        resources = dict(pair.split("=", 1) for pair in tres.split(",") if "=" in pair)
        if job in job_ids:
            rows.append({"job": job, "submit": submitted, "start": start, "end": end, "state": state,
                         "seconds": int(seconds or 0), "gpus": int(resources.get("gres/gpu", 0))})
    return rows


def projection(root, accounts=None):
    if read(root / "registration.json")["mode"] != "calibration":
        raise ValueError("A dedicated engineering calibration run is required")
    expected = [c for w in PRIORITY for c in calibration_cases(w)]
    ledger = [read(p) for p in sorted((root / "jobs").glob("*.json"))]
    sample_rows = []
    for c in expected:
        folder = root / "cases" / c["case"]
        run = read(folder / "run.json")
        if run["execution_status"] != "complete" or run["evidence_origin"] != "model":
            raise ValueError(f"Missing completed model calibration for {c['case']}")
        cost = read(folder / "cost.json")
        if cost["failed_or_interrupted"] or cost["unknown_cost_attempts"]:
            raise ValueError("A lost calibration attempt needs separate timing reconstruction")
        recorded = [(job, row) for job in ledger for row in job["cases"]
                    if row["case"] == c["case"] and row["status"] == "complete"]
        if len(recorded) != 1:
            raise ValueError(f"Ambiguous recorded duration for {c['case']}")
        job, duration = recorded[0]
        m = lookup(c["world"])
        start = branch(m, c)[0]["slot"]
        sample_rows.append({"case": c["case"], "domain": m["domain"], "study": c["study"],
                            "job": job["job"], "device": job["backend"]["device"], "slots_available": 64-start,
                            "calls": cost["completed_calls"], "wall_seconds": duration["wall_seconds"],
                            "request_seconds": cost["measured_request_seconds"], "input_tokens": cost["input_tokens"],
                            "output_tokens": cost["output_tokens"], "peak_allocated_bytes": cost["peak_allocated_bytes"]})
    if len({r["device"] for r in sample_rows}) != 1:
        raise ValueError("Both domains must share a GPU type")
    samples = {(r["domain"], r["study"]): r for r in sample_rows}
    job_ids = sorted({j["job"] for j in ledger if "startup_seconds" in j})
    accounts = allocation_records(job_ids) if accounts is None else accounts
    runtime_seconds = sum(r["seconds"] * r["gpus"] for r in accounts)
    launch = mean(j["startup_seconds"] for j in ledger if "startup_seconds" in j)
    # Include the allocation time outside Python, if accounting has closed.
    residual = []
    for j in ledger:
        if j.get("state") != "complete" or "startup_seconds" not in j:
            continue
        begin = datetime.fromisoformat(j["start_utc"]).timestamp()
        match = [r for r in accounts if r["job"] == j["job"] and r["start"] not in {"Unknown","None"}
                 and r["end"] not in {"Unknown","None"} and datetime.fromisoformat(r["start"]).timestamp() <= begin
                 <= datetime.fromisoformat(r["end"]).timestamp()+1]
        if len(match) == 1:
            residual.append(max(0, match[0]["seconds"]-j["elapsed_seconds"]))
    overhead = launch + (mean(residual) if residual else 0)

    def predict(cases):
        by_stage = defaultdict(list)
        detail = defaultdict(float)
        for c in cases:
            m = lookup(c["world"])
            key = (m["domain"], c["study"])
            stage = (c["world"], "A" if c["study"].startswith("A") else "B")
            by_stage[stage].append(c)
            detail["/".join(key)] += samples[key]["wall_seconds"]
        # One worker per world and stage, each retaining its own loaded model.
        busy = sum(detail.values())
        total = busy + overhead * len(by_stage)
        caps = {}
        for (w, stage), work in by_stage.items():
            costs = []
            for c in work:
                m = lookup(w)
                rate = samples[m["domain"], c["study"]]
                remaining = 64 - branch(m,c)[0]["slot"]
                # Slot scenario includes decisions that terminated early in calibration.
                costs.append(max(rate["wall_seconds"], rate["wall_seconds"] / max(1,rate["calls"])*remaining))
            caps[f"{w}.{stage}"] = max(1, math.ceil((sum(costs)+overhead)*(1+MARGIN)/60))
        return {"cases": len(cases), "worker_starts": len(by_stage), "case_hours_by_domain_and_study":
                {k: v/3600 for k, v in sorted(detail.items())}, "case_gpu_hours": busy/3600,
                "startup_gpu_hours": overhead*len(by_stage)/3600, "base_gpu_hours": total/3600,
                "base_with_25pct_margin_gpu_hours": total*(1+MARGIN)/3600,
                "all_slots_with_margin_and_rounding_gpu_hours": sum(caps.values())/60, "shard_wall_minutes": caps}
    matrix = registry()
    extra = [next(c for c in matrix if c["world"] == w and c.get("route") == "none") for w in dict.fromkeys(c["world"] for c in matrix)]
    return {"label": "Engineering cost estimate, one observation per domain and run type",
            "samples": sample_rows, "allocation_rows": accounts, "measured_calibration_gpu_hours": runtime_seconds/3600,
            "accounting_final": bool(accounts) and all(r["state"].split()[0] in
                {"COMPLETED","PREEMPTED","CANCELLED","FAILED","TIMEOUT","OUT_OF_MEMORY","NODE_FAIL"} for r in accounts),
            "mean_worker_start_seconds": overhead,
            "source": str(root), "queue_time_excluded": True, "planning_margin": MARGIN,
            "priority": predict([c for c in matrix if c["world"] in PRIORITY]),
            "standard": predict(matrix), "if_all_controls_require_splitting": predict(matrix+extra),
            "limits": ["One measured case in each domain-by-study cell; no empirical confidence interval.",
                       "World, early termination, hardware load and output length affect the projection.",
                       "The scripted paired prefixes use CPU. Case times include checkpoint/export and observed inference.",
                       "The 25% reserve is a planning choice. Queue delay and additional full-job retries are separate."]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    result = projection(args.root)
    write(args.out or args.root / "cost_projection.json", result)
    for group in ("priority", "standard", "if_all_controls_require_splitting"):
        print(group, result[group]["cases"], round(result[group]["base_gpu_hours"],3),
              round(result[group]["all_slots_with_margin_and_rounding_gpu_hours"],3), flush=True)
