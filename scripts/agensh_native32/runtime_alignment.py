"""Bind native cooperative runs to the runtime actually used by the four calibration episodes."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from alignment import MODELS, STUDY, canonical, emit, load, sha, verify
from check_archived_pair import ArchiveEvidence


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True)


def actual_routes(path, case):
    """One-to-one native HTTP input/reply identity; no snapshots of prompts or assistant content."""
    requests = {}
    ids = set()
    counts = Counter()
    workers = case["model_by_role"]
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for raw in stream:
            digest.update(raw)
            e = json.loads(raw)
            if e["kind"] == "setup":
                verify(e["caseSpec"] == case and
                       {s:w["model_key"] for s,w in e["workers"].items()} == workers, f"seat routing at {path}")
            if e["kind"] not in {"input","response"}:
                continue
            role = e["role"]
            alias = workers[role]
            key = role,e["step"]
            verify(alias == e["model_key"] and e["served_model"] == alias+"-local", f"endpoint identity at {path}")
            if e["kind"] == "input":
                verify(key not in requests, f"duplicate input at {path}")
                requests[key] = False
                counts[alias] += 1
            else:
                rid = e["response_id"]
                verify(e["response_model"] == e["served_model"] and rid and rid not in ids and
                       requests.get(key) is False and e["usage"]["prompt_tokens"] > 0, f"unlinked HTTP reply at {path}")
                requests[key] = True
                ids.add(rid)
    verify(set(workers) == {seat for seat,_ in requests} and len(workers) == 32 and all(requests.values()) and
           len(requests) == len(ids), f"HTTP request coverage at {path}")
    return dict(sorted(counts.items())), digest.hexdigest()


class RuntimeAlignment:
    def __init__(self, study=STUDY):
        self.study = study
        self.evidence = ArchiveEvidence()
        self.physical = {}
        self.profile = None
        self.frozen, self.freeze_sha, _, _ = self.evidence.source(study)
        manifest_path = study/"manifest.json"
        verify(sha(manifest_path.read_bytes()) == self.frozen["files"]["results/agensh/native32/manifest.json"],
               "native manifest fingerprint differs")
        self.manifest = load(manifest_path)
        pilots = self.manifest["pilot_cases"]
        verify(len(pilots) == 4 and all(c["size"] == 32 and c["mode"] == "pilot" for c in pilots) and
               {c["id"] for c in pilots} == {p.parent.name for p in (study/"pilot").glob("*/DONE.json")}, "four 32-seat calibration references")
        self.pilots = [self.inspect(c, pilot=True) for c in pilots]
        self.calibration_sha = canonical({r["id"]:r["selected_done_sha256"] for r in self.pilots})

    def physical_record(self, tag, profile):
        if tag not in self.physical:
            base = self.study / "logs" / tag
            execution,ready,warm,_ = self.evidence.allocation(self.study,tag)
            services = load(base/"models/services.json")
            raw = list(csv.reader(execution["gpu"], skipinitialspace=True))
            gpus = [r[1].strip() for r in raw]
            # CUDA_VISIBLE_DEVICES contains the allocation-local index or the actual UUID, depending on Slurm.
            cuda = {m:services["models"][m]["cuda_device"] for m in MODELS}
            self.physical[tag] = dict(physical_allocation=tag,slurm_job=str(execution["job"]),
                slurm_restart=int(execution["restart_count"]),host=execution["host"],
                gpu_model=profile["gpu"][0],gpu_memory_per_device=profile["gpu"][1],gpu_driver=profile["gpu"][2],
                gpu_count=profile["gpu"][3],cpu_count=profile["cpu"],gpu_uuids_json=compact(gpus),
                model_cuda_bindings_json=compact(cuda),prepared_endpoints_json=compact(ready["models"]),
                execution_sha256=sha((base/"execution.json").read_bytes()),
                services_sha256=sha((base/"models/services.json").read_bytes()),
                ready_sha256=sha((base/"ready.json").read_bytes()),warmup_receipts_sha256=canonical(warm),
                physical_evidence_dir=str(base.relative_to(self.study)))
        return self.physical[tag]

    def inspect(self, case, pilot=False):
        folder = self.study/("pilot" if pilot else "main")/case["id"]
        done_path = folder/"DONE.json"
        done = load(done_path)
        done_sha = sha(done_path.read_bytes())
        if pilot:
            verify(done_sha == self.frozen["pilot_evidence"][case["id"]], f"unanchored calibration: {folder}")
        attempt = folder/done["attempt"]
        verify(attempt.resolve().parent == folder.resolve(), f"attempt outside {folder}")
        for f in ("launch.json", "audit.json"):
            verify(sha((attempt/f).read_bytes()) == done["files"][f], f+" checksum at "+str(attempt))
        launch,profile = self.evidence.launch(folder,done,attempt,allow_pilot=pilot)
        verify(launch["caseSpec"] == case, f"launch/manifest mismatch at {attempt}")
        signature = canonical(profile)
        if self.profile is None:
            self.profile = profile
        else:
            differing = [k for k in self.profile if self.profile[k] != profile[k]]
            verify(not differing, f"scientific runtime differs at {attempt} on {differing}")
        physical = self.physical_record(launch["physical"],profile)
        observed,trace_sha = actual_routes(attempt/"events.jsonl",case)
        verify(trace_sha == done["files"]["events.jsonl"], f"trace digest at {attempt}")
        audit = load(attempt/"audit.json")["native_routes"]
        verify(audit["source"] == "actual_HTTP_response_identity" and observed == audit["requests"] and
               set(audit["models"]) == set(observed) == set(case["models"]) and
               audit["distinct_response_ids"] == sum(observed.values()), f"native HTTP identities at {attempt}")
        row = dict(id=case["id"],selected_attempt=attempt.name,selected_done_sha256=done_sha,
                   actual_semantic_runtime_sha256=signature,case_launch_sha256=done["files"]["launch.json"],
                   actual_http_requests_by_model_json=compact(observed),actual_http_responses=sum(observed.values()),
                   actual_http_trace_sha256=trace_sha,**physical)
        if not pilot:
            row["calibration_set_sha256"] = self.calibration_sha
        return row

    def summary(self, rows):
        tags = {r["physical_allocation"] for r in rows}
        hashes = Counter(r["actual_semantic_runtime_sha256"] for r in rows)
        verify(len(hashes) == 1 and canonical(self.profile) in hashes, "runtime profile coverage")
        return dict(reference="All four selected native 32-seat calibration episodes, anchored by their DONE.json hashes in the formal freeze.",
                    field_basis="ArchiveEvidence.launch checks four real vLLM startups, version, pinned checkpoints, template/parser/options, warmups, archived source, GPU model, reported memory, driver, GPUs and CPUs. Sampling is anchored to executed source and actual warmup requests. Each episode also supplies one actual native HTTP reply per model input.",
                    identity_fields="Ports, node, physical tag, Slurm ID, CUDA device identifiers, per-run warmup response IDs and timestamps are physical evidence. They do not enter the normalized scientific fingerprint.",
                    formally_matched_episodes=len(rows),formal_physical_allocations=len(tags),
                    formal_observed_http_responses=sum(r["actual_http_responses"] for r in rows),
                    formal_unique_hosts=len({r["host"] for r in rows}),
                    normalized_profile_counts=dict(hashes),normalized_profile=self.profile,
                    calibration_episodes=len(self.pilots),calibration_physical_allocations=len({r["physical_allocation"] for r in self.pilots}),
                    calibration_set_sha256=self.calibration_sha,calibration_rows=self.pilots,freeze_sha256=self.freeze_sha)


def snapshot(limit, out):
    runtime = RuntimeAlignment()
    manifests = {c["id"]:c for c in runtime.manifest["cases"]}
    completed = [(load(p)["finished"], p.parent.name) for p in (STUDY/"main").glob("*/DONE.json")]
    completed.sort()
    if limit:
        verify(0 < limit <= len(completed), "requested more runs than are complete")
        completed = completed[:limit]
    rows = [runtime.inspect(manifests[cid]) for _,cid in completed]
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out/"runtime_alignment.csv"
    tmp = csv_path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(csv_path)
    result = runtime.summary(rows)
    result.update(snapshot_cutoff_last_selected_finished=completed[-1][0],csv_sha256=sha(csv_path.read_bytes()))
    emit(out/"runtime_verification.json",result)
    print(rows[0]["actual_semantic_runtime_sha256"],len(rows),result["formal_physical_allocations"],result["formal_observed_http_responses"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--earliest-completions",type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    snapshot(args.earliest_completions,args.output)
