"""Check the neutral native arm against the historical runtime, one scenario/seed and one seat at a time."""
import argparse
from collections import Counter
import csv
import hashlib
from itertools import combinations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "results/agensh/scale32"
STUDY = ROOT / "results/agensh/native32"
OUTPUT = STUDY / "alignment"
REFERENCE_SHA = "c5575d440715e80f916ede2797e37ec17113aa7509ee39111bddd5b66054e9de"
CONDITION = dict(size=32, family="private", regime="full", held=True, lag=False, profile="standard")
MODELS = ("qwen", "phi", "granite", "smol")


def verify(ok, label):
    if not ok:
        raise ValueError(label)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def canonical(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())


def emit(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def load(path):
    return json.loads(path.read_bytes())


def reference_condition(case):
    return all(case[k] == v for k, v in CONDITION.items())


def inspect(folder):
    done = load(folder/"DONE.json")
    attempt = folder/done["attempt"]
    verify(attempt.resolve().parent == folder.resolve(), "attempt path outside case")
    for name in ("events.jsonl", "outcome.json", "fixture.json", "launch.json", "audit.json"):
        verify(sha((attempt/name).read_bytes()) == done["files"][name], str(attempt/name))
    outcome = load(attempt/"outcome.json")
    audit = load(attempt/"audit.json")
    systems = {}
    inputs = Counter()
    with (attempt/"events.jsonl").open() as f:
        setup = json.loads(next(f))
        verify(setup["kind"] == "setup" and setup.get("model") != "script", str(attempt))
        for line in f:
            r = json.loads(line)
            if r["kind"] != "input":
                continue
            role = r["role"]
            system, private = r["messages"]
            assignment = setup["workers"][role]["assignment"]
            verify(system["role"] == "system" and private["role"] == "user", str(attempt))
            verify(private["content"].startswith(assignment+"\nRecent personal work log (oldest first):\n"),
                   f"private assignment changed: {attempt} {role}")
            c = setup["caseSpec"]
            seed_material = f"{c['world']}|{c['seed']}|{role}|{r['step']}".encode()
            seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:4], "big") % 2147483647
            verify(r["seed"] == seed, f"decision seed differs: {attempt} {role} step {r['step']}")
            if role in systems:
                verify(systems[role] == system["content"], f"system changed: {attempt} {role}")
            systems[role] = system["content"]
            inputs[role] += 1
            verify(r["step"] == inputs[role] and inputs[role] <= 14, str(attempt))
    c = setup["caseSpec"]
    verify(outcome["caseSpec"] == c, f"setup and outcome case differ: {folder}")
    jobs = {k:v["job"] for k,v in setup["workers"].items()}
    verify(reference_condition(c) and len(jobs)==32 and set(jobs)==set(inputs), str(folder))
    verify(len(set(systems.values()))==1 and list(jobs.values()).count("B")==1 and list(jobs.values()).count("R")==2, str(folder))
    flags = outcome["score"]["gates"]
    verify(set(flags)=={"A","C","E","settled","review","ready","delivery"} and all(flags.values())==audit["strict"],str(attempt))
    record = dict(world=c["world"], seed=c["seed"], case_id=c["id"], fixture_sha256=sha((attempt/"fixture.json").read_bytes()),
                  system_sha256=canonical(systems), roles_sha256=canonical(jobs), focal=setup["focal"],
                  resolvers=setup["resolvers"], assignments_sha256=canonical({k:v["assignment"] for k,v in setup["workers"].items()}),
                  tools_sha256=canonical({k:v["tools"] for k,v in setup["workers"].items()}),
                  gates_sha256=canonical(sorted(flags)), condition_sha256=canonical({k:c[k] for k in CONDITION}),
                  attempts=1, decisions=sum(inputs.values()), max_personal_steps=max(inputs.values()),
                  recovered=int(audit["recovered"]), strict=int(audit["strict"]), elapsed=audit["elapsed"],
                  peak_requests=audit["peak"], trace_sha256=done["files"]["events.jsonl"])
    return record


def references():
    file=REFERENCE/"manifest.json"
    verify(sha(file.read_bytes())==REFERENCE_SHA,"Historical manifest changed")
    m=load(file)
    for relative,expected in m["sources"].items():
        verify(sha((ROOT/relative).read_bytes())==expected,relative)
    cases=[c for c in m["cases"] if reference_condition(c)]
    verify(len(cases)==24,"Need 12 historical worlds by 2 seeds")
    refs={}
    for case in cases:
        folder=REFERENCE/"main"/case["id"]
        verify(load(folder/"DONE.json")["freeze"]==REFERENCE_SHA, str(folder))
        row=inspect(folder)
        refs[row["world"], row["seed"]]=row
    verify(len(refs)==24 and {s for _,s in refs}=={617,1223},"invalid reference keys")
    return refs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference-only",action="store_true")
    args=p.parse_args()
    refs=references()
    emit(OUTPUT/"reference_contract.json",dict(phase1_manifest_sha256=REFERENCE_SHA,
         rows=sorted(refs.values(),key=lambda r:(r["world"],r["seed"]))))
    if args.reference_only:return
    latest=load(STUDY/"manifest.json")
    cases=latest["cases"]
    verify(len(cases)==360 and all(reference_condition(c) for c in cases),"New neutral arm composition")
    cohort_counts=Counter(tuple(m for m in MODELS if m in c["models"]) for c in cases)
    all_subsets=[s for n in range(1,5) for s in combinations(MODELS,n)]
    verify(cohort_counts==Counter({s:24 for s in all_subsets}),"subset coverage")
    ids={c["id"] for c in cases}
    verify(len(ids)==360 and {p.parent.name for p in (STUDY/"main").glob("*/DONE.json")}==ids,"missing or extra cases")
    from runtime_alignment import RuntimeAlignment
    runtime = RuntimeAlignment(STUDY)
    rows=[]
    keys=("fixture_sha256","system_sha256","roles_sha256","assignments_sha256","tools_sha256","gates_sha256","condition_sha256","focal","resolvers")
    for c in cases:
        current=inspect(STUDY/"main"/c["id"])
        ref=refs[c["world"],c["seed"]]
        for key in keys:verify(current[key]==ref[key],f"{c['id']}: {key} differs from Phase 1")
        counts=Counter(c["model_by_role"].values())
        verify(len(c["model_by_role"])==32 and set(counts)==set(c["models"]) and max(counts.values())-min(counts.values())<=1,c["id"])
        runtime_row=runtime.inspect(c)
        verify(runtime_row["actual_http_trace_sha256"]==current["trace_sha256"] and
               runtime_row["actual_http_responses"]==current["decisions"],f"case alignment and HTTP evidence differ: {c['id']}")
        rows.append(dict(**runtime_row,historical=ref["case_id"],model_subset="+".join(c["models"]),
                         world=c["world"],seed=c["seed"],cooperative_assignments_match=1,tools_match=1,
                         role_map_match=1,system_match=1,case_fixture_match=1,
                         recovered=current["recovered"],strict=current["strict"],historic_recovered=ref["recovered"],
                         historic_strict=ref["strict"],decisions=current["decisions"],peak=current["peak_requests"],
                         elapsed=current["elapsed"],trace_sha256=current["trace_sha256"]))
    path=OUTPUT/"cooperative_alignment.csv"
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    from role_balance import build as audit_role_balance
    balance=audit_role_balance(OUTPUT,require_complete=True)
    emit(OUTPUT/"cooperative_verification.json",dict(cases=len(rows),seats=32,matched_world_seed_cells=len(refs),
         role_balance_table_sha256=balance["table_sha256"],role_balance_verified_episodes=balance["selected_completed_episodes"],
         source_sha256=REFERENCE_SHA,matched_fields=keys,native_runtime=runtime.summary(rows),alignment_csv_sha256=sha(path.read_bytes()),
         design_remaining="Independently establish the matching conflict arm before estimating a treatment effect."))

if __name__=="__main__":
    main()
