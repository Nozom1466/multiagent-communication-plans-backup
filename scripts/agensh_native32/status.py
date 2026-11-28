"""Read project-local evidence separately for each arm. This tool never submits jobs."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/"results/agensh/native32"


def read(path):
    return json.loads(path.read_bytes())


def completed(case):
    folder=RUN/"main"/case["id"]
    p=folder/"DONE.json"
    if not p.is_file():return False
    d=read(p);attempt=folder/d["attempt"]
    if attempt.resolve().parent!=folder.resolve():raise ValueError(case["id"])
    if d.get("id") != case["id"] or d.get("freeze") != hashlib.sha256((RUN/"freeze.json").read_bytes()).hexdigest():
        raise ValueError(f"Case or freeze mismatch: {case['id']}")
    required = {"events.jsonl", "fixture.json", "launch.json", "audit.json", "outcome.json", "serving_metrics.json"}
    if not required <= set(d["files"]):
        raise ValueError(f"Incomplete source files: {case['id']}")
    for fname,expected in d["files"].items():
        if hashlib.sha256((attempt/fname).read_bytes()).hexdigest()!=expected:
            raise ValueError(f"{case['id']} {fname}: hash verification failed")
    return True


def verify_model_weights():
    from design import REGISTRY, sha, write
    report={}
    for name,pin in read(REGISTRY).items():
        total=0
        for relative,expected in pin["files"].items():
            f=Path(pin["path"])/relative
            if f.stat().st_size!=expected["bytes"] or sha(f)!=expected["sha256"]:
                raise ValueError(f"{name}/{relative} does not match frozen model registry")
            total+=expected["bytes"]
        report[name]=dict(revision=pin["revision"],root=pin["path"],checked_files=len(pin["files"]),checked_bytes=total)
    write(RUN/"model_calibration/weight_verification.json",dict(registry_sha256=sha(REGISTRY),models=report))


def status(*,pair_rows=None):
    """Optionally return accepted pair rows through the supplied list, in the same audit pass."""
    design=read(RUN/"manifest.json")
    cases=design["cases"]
    if len(cases)!=360 or any(c["size"]!=32 or len(c["model_by_role"])!=32 for c in cases):
        raise ValueError("invalid design")
    accepted_controls = [c for c in cases if completed(c)]
    counts = Counter(len(c["models"]) for c in accepted_controls)
    registry_path = ROOT/"scripts/agensh_phase2/MODELS.json"
    model_registry = read(registry_path)
    registry_digest = hashlib.sha256(registry_path.read_bytes()).hexdigest()
    weight_report = RUN/"model_calibration/weight_verification.json"
    weights = read(weight_report) if weight_report.exists() else {}
    endpoint_checks = {}
    for model in ("qwen","phi","granite","smol"):
        path = RUN/"model_calibration"/model/"verified.json"
        if not path.exists():
            endpoint_checks[model] = dict(calls_verified=0, requests=0, weights_verified=False)
            continue
        record = read(path)
        valid = 0
        for row in record["rows"]:
            response = row["response"]; choices = response["choices"]
            calls = choices[0]["message"].get("tool_calls") or []
            if (response["model"]!=model+"-local" or choices[0]["finish_reason"]!="tool_calls"
                    or len(calls)!=1 or row["request"]["tool_choice"]!="auto"):
                continue
            fn=calls[0]["function"]
            if [fn["name"],json.loads(fn["arguments"])]==row["expected"]:
                valid+=1
        weight = weights.get("models",{}).get(model,{})
        pinned = model_registry[model]
        endpoint_checks[model] = dict(calls_verified=valid, requests=len(record["rows"]),
               weights_verified=weight.get("revision")==pinned["revision"]
                   and weight.get("checked_files")==len(pinned["files"])
                   and weights.get("registry_sha256")==registry_digest,
               gpu=record["gpu"],seat_count=record["seat_count"])
    pilots = []
    for c in design["pilot_cases"]:
        folder=RUN/"pilot"/c["id"]
        if not (folder/"DONE.json").exists():
            continue
        marker=read(folder/"DONE.json"); at=folder/marker["attempt"]
        if at.resolve().parent!=folder.resolve():
            raise ValueError("Bad pilot completion path")
        if any(hashlib.sha256((at/n).read_bytes()).hexdigest()!=expected for n,expected in marker["files"].items()):
            raise ValueError("Pilot provenance mismatch")
        a=read(at/"audit.json")
        if read(at/"outcome.json")["caseSpec"]!=c or a["workers"]!=32 or c["size"]!=32:
            raise ValueError("Pilot population mismatch")
        pilots.append(c["id"])
    verified_pairs=0
    unverified=Counter()
    # This aggregate registry is created only after separately auditing the actual conflict
    # archives, protocol, shared runtime and independent pairing. No entries are inferred
    # from filename, baseline failure, or the separate countersignature game.
    registry=RUN/"paired_native"/"verified_pairs.json"
    if registry.exists():
        try:
            pairs=read(registry)
        except (OSError,ValueError):
            unverified["unreadable pair registry"]+=1
            pairs=[]
        from check_archived_pair import ArchiveEvidence, compare
        evidence=ArchiveEvidence()
        ids = {c["id"] for c in accepted_controls}
        accepted = set()
        comparisons = []
        reference = RUN/"alignment/reference_contract.json"
        if not isinstance(pairs,list):
            unverified["invalid pair registry"]+=1
            pairs=[]
        repeated_controls=Counter(r["control"] for r in pairs if isinstance(r,dict) and isinstance(r.get("control"),str))
        for r in pairs:
            try:
                if not isinstance(r,dict) or r.get("control") not in ids:
                    raise ValueError("missing verified control")
                if repeated_controls[r["control"]]!=1:
                    raise ValueError("control reused across registrations")
                archived=(registry.parent/Path(r["archived_case_path"])).resolve()
                protocol=(registry.parent/Path(r["protocol_path"])).resolve()
                row=compare(RUN/"main"/r["control"],archived,reference,protocol,r["protocol_sha256"],evidence)
                comparisons.append(row)
            except (OSError,ValueError,KeyError,TypeError,IndexError,AssertionError) as exc:
                unverified[f"{type(exc).__name__}: {str(exc)[:230]}"]+=1
        other_ids=Counter(r["other"] for r in comparisons)
        other_traces=Counter(r["other_trace_sha256"] for r in comparisons)
        control_traces={r["control_trace_sha256"] for r in comparisons}
        for r in comparisons:
            if other_ids[r["other"]]!=1 or other_traces[r["other_trace_sha256"]]!=1 or r["other_trace_sha256"] in control_traces:
                unverified["treatment record reused"]+=1
                continue
            accepted.add(r["control"])
            if pair_rows is not None:pair_rows.append(r)
        verified_pairs=len(accepted)
    return dict(team_size=32, endpoint_calibrations=endpoint_checks, native_32_seat_pilots_verified=len(pilots),
        native_32_seat_pilots_planned=len(design["pilot_cases"]),planned_by_number_of_models=dict(sorted(Counter(len(c["models"]) for c in cases).items())),
        design_sha256=hashlib.sha256((RUN/"manifest.json").read_bytes()).hexdigest(),
        cooperative_completed_by_model_count={n:counts[n] for n in (1,2,3,4)},
        cooperative_completed=sum(counts.values()),cooperative_planned=360,paired_treatments_verified=verified_pairs,
        paired_treatments_required=360, unverified_registry_entries=sum(unverified.values()),
        unverified_registry_reasons=dict(unverified),
        all_native_pairs_present=verified_pairs==360 and sum(counts.values())==360)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rehash-weights", action="store_true", help="Check all local weight and tokenizer files against the frozen registry")
    if p.parse_args().rehash_weights:
        verify_model_weights()
    print(json.dumps(status(),indent=2))
