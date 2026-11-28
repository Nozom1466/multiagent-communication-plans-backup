"""Collect Slurm allocations and checksum-verified completion counts for the formal cohorts."""
import collections
import csv
import datetime
import subprocess

from run import MANIFEST, OUT, atomic_write, check_freeze, encoded, load_done, read


def collect():
    frozen = check_freeze()
    stage_by_job = {}
    with (OUT / "jobs.tsv").open() as file:
        for job_id, stage, _, _ in csv.reader(file, delimiter="\t"):
            stage_by_job[job_id] = stage
    args = [
        "sacct", "-X", "--duplicates", "--array", "--parsable2", "--noheader",
        "--jobs", ",".join(stage_by_job),
        "--format", "JobIDRaw,JobID%45,State%35,ElapsedRaw,AllocTRES%200,Restarts,Submit,Start,End,NodeList%60,ExitCode",
    ]
    raw = subprocess.check_output(args, text=True)
    rows = []
    seen = set()
    resources_by_stage = collections.defaultdict(int)
    states = collections.Counter()
    for line in raw.splitlines():
        physical, display, state, seconds, allocated, restarts, submit, start, end, nodes, exit_code = line.split("|")
        parent, separator, shard = display.partition("_")
        if not separator or not shard.isdigit():
            raise ValueError(f"Expected expanded job array element, got {display!r}")
        # Slurm shares the template's raw ID across not-yet-instantiated array tasks.
        unique = (display, physical, submit, start, end, restarts)
        if unique in seen:
            raise ValueError(f"Duplicate accounting entry {display}: {unique}")
        seen.add(unique)
        rr = dict(spec.split("=", 1) for spec in allocated.split(",") if spec)
        gpu_seconds = int(rr.get("gres/gpu", 0)) * int(seconds)
        stage = stage_by_job[parent]
        resources_by_stage[stage] += gpu_seconds
        states[(stage, state.split()[0])] += 1
        rows.append(dict(array=parent, shard=int(shard), stage=stage, job=physical, state=state,
                         seconds=int(seconds), gpu_seconds=gpu_seconds, restart=int(restarts),
                         submit=submit, start=start, end=end, nodes=nodes, exit_code=exit_code,
                         allocated=allocated))
    cases = read(MANIFEST)["cases"]
    finished = collections.Counter()
    for case in cases:
        if load_done(case, frozen):
            finished[case["stage"]] += 1
    evidence = dict(
        as_of_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), freeze=frozen,
        formal_jobs=list(stage_by_job), cases_completed_by_stage=dict(finished),
        cases_planned_by_stage=dict(collections.Counter(c["stage"] for c in cases)),
        gpu_hours_by_stage={k: v / 3600 for k, v in resources_by_stage.items()},
        state_counts=[dict(stage=s, state=t, count=n) for (s, t), n in sorted(states.items())],
        slurm_physical_allocations=rows,
    )
    atomic_write(OUT / "accounting.json", encoded(evidence) + b"\n")
    return evidence


if __name__ == "__main__":
    record = collect()
    print(record["cases_completed_by_stage"], record["gpu_hours_by_stage"], record["state_counts"])
