"""Compare each physical allocation's work list with the formal cases committed before it began."""
from collections import defaultdict
import time

from review_design import BASELINE, CONTROL_MANIFEST, OUT, require
from design import read, sha, write


def arm_evidence(root, cases):
    """Audit physical windows with recorded work lists, including interrupted service startups."""
    observed_at = time.time()
    require(sha(root/"manifest.json") == CONTROL_MANIFEST, "Unexpected manifest for resumption check")
    by_shard = defaultdict(set)
    case_shard = {}
    for case in cases:
        case_shard[case["id"]] = case["shard"]
        by_shard[case["shard"]].add(case["id"])
    registry = set(case_shard)
    require(len(registry) == 360 and len(by_shard) == 30, "Expected the registered formal cohort")
    marker_paths = list((root/"main").glob("*/DONE.json"))
    execution_paths = list((root/"logs").glob("*/execution.json"))
    stamp = root/"freeze.json"
    if not stamp.is_file():
        require(not marker_paths and not any(read(p)["frozen"] for p in execution_paths),
                "Formal operation before the pilot freeze")
        return dict(stage="awaiting_pilot_freeze", committed_teams=0, recorded_starts=0)
    freeze = sha(stamp)
    source = read(stamp)["source"]
    committed = {}
    attempts = {}
    markers = {}
    for path in marker_paths:
        row = read(path)
        if row["finished"] > observed_at:
            continue
        cid = path.parent.name
        require(cid in registry and row["id"] == cid and row["freeze"] == freeze
                and row["source"] == source, "Formal completion outside the frozen study")
        attempt = path.parent/row["attempt"]
        require(attempt.resolve().parent == path.parent.resolve()
                and sha(attempt/"launch.json") == row["files"]["launch.json"]
                and sha(attempt/"events.jsonl") == row["files"]["events.jsonl"],
                "Corrupt selected launch or recording")
        launch = read(attempt/"launch.json")
        require(launch["caseSpec"]["id"] == cid and launch["freeze"] == freeze
                and launch["began"] <= row["finished"] and attempt.name == "attempt-"+launch["physical"],
                "Unbound selected episode")
        committed[cid] = row["finished"]
        markers[cid] = sha(path)
        attempts[cid] = launch["physical"]

    accounting = read(root/"accounting.json")
    scheduler = defaultdict(list)
    for row in accounting.get("allocations", accounting.get("physical", [])):
        if row["stage"] == "pilot":
            continue
        job = row["physical"] if root == BASELINE else row["raw"]
        scheduler[(job, int(row["restarts"]))].append(row["state"])

    starts = []
    assigned = {}
    for path in execution_paths:
        launch = read(path)
        if launch["frozen"] is None:
            continue
        if launch["start"] > observed_at:
            continue
        tag = path.parent.name
        require(tag == launch["tag"] and launch["source"] == source and launch["frozen"] == freeze,
                "Unmatched formal allocation")
        claimed = set(launch["cases"])
        require(claimed and claimed <= registry and len(claimed) == len(launch["cases"]),
                "Unknown or duplicate allocation case")
        shards = {case_shard[cid] for cid in claimed}
        require(len(shards) == 1, "Several shards in one physical allocation")
        shard = shards.pop()
        early = {cid for cid in by_shard[shard] if cid in committed and committed[cid] < launch["start"]}
        require(claimed == by_shard[shard]-early, "Physical resume work list differs from unfinished cases")
        restart = int(launch["restart_count"])
        job = launch["job"]
        starts.append(dict(shard=shard, job=job, restart_count=restart, physical=tag,
                           began=launch["start"], execution_sha256=sha(path),
                           slurm_state_at_read=scheduler[job,restart], scheduled_cases=sorted(claimed),
                           earlier_completion_markers={cid:markers[cid] for cid in sorted(early)}))
        assigned[tag] = claimed
    require(all(cid in assigned.get(tag,set()) for cid,tag in attempts.items()),
            "Selected case lacks its physical allocation")
    starts.sort(key=lambda s: (s["began"],s["physical"]))
    return dict(stage="checked", observed_at_unix=observed_at, freeze_sha256=freeze, committed_teams=len(markers),
                recorded_starts=len(starts), starts_with_slurm_restart_count=sum(s["restart_count"] > 0 for s in starts),
                starts_omitting_previously_committed=sum(bool(s["earlier_completion_markers"]) for s in starts),
                unique_cases_omitted_after_commit=len({cid for s in starts for cid in s["earlier_completion_markers"]}),
                starts=starts)


def study_evidence():
    cases = read(OUT/"manifest.json")["cases"]
    return dict(manifest_sha256=CONTROL_MANIFEST,
                scope="Native formal starts with recorded case lists. Pilot and no-work starts are excluded.",
                cooperative=arm_evidence(BASELINE,cases), review_first=arm_evidence(OUT,cases))


if __name__ == "__main__":
    evidence=study_evidence()
    write(OUT/"diagnostics/preemption.json",evidence)
    for arm in ("cooperative","review_first"):
        print(arm,{k:v for k,v in evidence[arm].items() if k!="starts"})
