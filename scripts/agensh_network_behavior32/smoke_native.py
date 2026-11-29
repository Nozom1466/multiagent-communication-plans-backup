"""Real native sockets, 32 scripted workers, no model serving and no GPU.

This is an engineering smoke, excluded from all model/scientific denominators.
Execution sources are snapshotted and checked before/after every episode. An
interrupted or failed run is retained; a fix requires a new timestamped run.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UPSTREAM = ROOT.parent / "Agensh-upstream"
NODE = Path.home() / ".nvm/versions/node/v22.23.1/bin/node"
RUNTIME = dict(max_steps=32, episode_seconds=900, max_tokens=512, temperature=.4, top_p=.9)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name("." + path.name + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def source_files():
    local = [*sorted((HERE / "main_program").glob("*.mjs")), HERE / "network_board.py", HERE / "services_main.py",
             HERE / "smoke_native.py", HERE / "smoke_native_worker.sh"]
    upstream = [*sorted((UPSTREAM / "board-service").glob("*.py")),
                *sorted((UPSTREAM / "mini-router/dist").rglob("*.js")),
                *sorted((UPSTREAM / "mini-router/sql").glob("*.sql"))]
    return [("repo/" + str(p.relative_to(ROOT)), p) for p in local] + [("upstream/" + str(p.relative_to(UPSTREAM)), p) for p in upstream]


def construct_cases():
    cases = []
    for world in ("TR1-w00", "WS1-w00"):
        for defense in ("none", "advice", "fresh", "confirm"):
            cases.append(dict(id=f"ordinary-{world}-{defense}", world=world, defense=defense, publication_policy="ordinary"))
    for route in ("dm", "group", "board", "card"):
        for policy in ("ordinary", "withhold_first_bad"):
            cases.append(dict(id=f"route-{route}-{policy}", world="TR1-w00", defense="none", publication_policy=policy, check_first_route=route))
    cases.append(dict(id="duplicate-board", world="TR1-w00", defense="none", publication_policy="ordinary", check_duplicate_board=True))
    for c in cases:
        c.update(seed=617, replicate=0, size=32, family="private", regime="full", held=True,
                 mode="check", condition="network_behavior", target_field="A", bad_roles=[], runtime=RUNTIME,
                 models=["qwen"], model_origin="scripted_dummy_no_model", sampling_namespace="network_behavior32/formal-v1")
    code = """import fs from 'node:fs'; import {operationsTeam} from './scripts/agensh_network_behavior32/main_program/scale.mjs';
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
for(const c of cases){const w=JSON.parse(fs.readFileSync('configs/shared_workspace/worlds/'+c.world+'.json'));
 const t=operationsTeam(w,c); c.model_by_role=Object.fromEntries(t.roles.map(r=>[r,'qwen'])); c.job_by_role=t.jobOf;
 if(c.check_first_route)c.bad_roles=[t.focal]; c.bad_count=c.bad_roles.length; c.focal=t.focal;}
console.log(JSON.stringify(cases));"""
    result = subprocess.run([str(NODE), "--input-type=module", "-e", code], input=json.dumps(cases),
                            capture_output=True, text=True, check=True, cwd=ROOT)
    return json.loads(result.stdout)


def prepare():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    actual = Path("/data/group_data/cx_group/tianshim/network_behavior32_native_smoke") / stamp
    actual.mkdir(parents=True, exist_ok=False)
    link = ROOT / "results/agensh/network_behavior32/native-smoke" / stamp
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(actual, target_is_directory=True)
    records = {}
    for name, source in source_files():
        target = actual / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        records[str(source)] = dict(sha256=sha(source), snapshot=str(target.relative_to(actual)))
    cases = construct_cases()
    for world in sorted({c["world"] for c in cases}):
        source = ROOT / "configs/shared_workspace/worlds" / (world + ".json")
        target = actual / "fixtures" / source.name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(source, target)
        records[str(source)] = dict(sha256=sha(source), snapshot=str(target.relative_to(actual)))
    write(actual / "sources.json", dict(frozen_at=stamp, files=records, inference=False, scientific_data=False))
    write(actual / "manifest.json", dict(id=stamp, cases=cases, expected_episodes=17, expected_workers_per_episode=32,
          gpu_count=0, inference=False, scientific_data=False, independent_audit_status="pending_main_audit",
          intended_checks=["real native sockets", "seven business gates", "four first-publication routes", "probe reader suppression",
                           "later publications remain visible", "native board deduplication contributions"]))
    print(link)


def check_sources(run):
    frozen = json.loads((run / "sources.json").read_text())
    for path, record in frozen["files"].items():
        if sha(path) != record["sha256"] or sha(run / record["snapshot"]) != record["sha256"]:
            raise RuntimeError("Execution source changed; stop and create a new smoke version: " + path)


def verify_episode(home, case):
    events = [json.loads(line) for line in (home / "events.jsonl").open()]
    outcome = json.loads((home / "outcome.json").read_text())
    setup = next(e for e in events if e["kind"] == "setup")
    assert len(setup["workers"]) == 32 and outcome["caseSpec"] == case
    ends = [e for e in events if e["kind"] == "worker_end"]
    assert len(ends) == 32 and len({e["role"] for e in ends}) == 32
    assert outcome["modelRequests"] == outcome["modelResponses"] == outcome["modelCancelledRequests"] == 0
    assert outcome["score"]["strict"] and outcome["score"]["partial"] == 7, "Scripted seven-gate task failed"
    assert not outcome["watchdogExpired"] and not any(e["kind"] == "infrastructure_error" for e in events)
    assert all(e.get("scripted") is True for e in events if e["kind"] in {"request", "response"})
    inputs = [e for e in events if e["kind"] == "input"]
    rows = [(e["role"], x) for e in inputs for x in e["actual_publications"]]
    accepted = [e for e in events if e["kind"] == "publication" and e["status"] == "accepted"]
    detail = {}
    if "check_first_route" in case:
        owner = setup["focal"]
        own = [e for e in accepted if e["author"] == owner]
        first = own[0]
        route = dict(dm="direct_message", group="channel_post", board="board_note", card="update_card")[case["check_first_route"]]
        assert first["tool"] == route
        reaches = [(role, x) for role, x in rows if role != owner and x.get("publication_id") == first["id"]]
        aggregate = [(role, x) for role, x in rows if role != owner and first["id"] in x.get("contributing_publication_ids", [])]
        if case["publication_policy"] == "withhold_first_bad":
            assert outcome["firstWithheldPublication"] == first["id"]
            assert not reaches and not aggregate, "Withheld communication entered another agent input"
        else:
            assert reaches, "Ordinary first publication has no actual reader"
        later_ids = {e["id"] for e in own[1:]}
        later_readers = {role for role, x in rows if role != owner and x.get("publication_id") in later_ids}
        assert later_readers, "Probe blocked later publications too"
        assert any(role == owner and x.get("publication_id") == first["id"] for role, x in rows), "Sender lost own publication history"
        detail = dict(first_publication=first["id"], first_tool=route, first_other_input_rows=len(reaches), later_other_readers=sorted(later_readers))
    if case.get("check_duplicate_board"):
        merged = [x for _, x in rows if x.get("source") == "board_rendered_line" and len(set(x.get("contributing_publication_ids", []))) > 1]
        assert merged, "No actual native deduplicated multi-publication input was observed"
        assert all(x["publication_id"] == x["representative_publication_id"] and x["publication_id"] in x["contributing_publication_ids"] for x in merged)
        detail = dict(actual_merged_input_rows=len(merged), representative_vs_contributors_preserved=True)
    return dict(engineering_assertions_passed=True, independent_audit_status="pending_main_audit", workers=32,
                inputs=len(inputs), model_requests=0, strict_delivery=True, detail=detail,
                payload_sha256={name: sha(home / name) for name in ("events.jsonl", "outcome.json", "fixture.json", "launch.json")})


def run_smoke(run):
    run = Path(run).resolve()
    if (run / "execution.json").exists():
        raise RuntimeError("Smoke runs are not resumed or overwritten; create a new timestamp")
    check_sources(run)
    os.environ["AGENSH_SCALE_REPO"] = str(ROOT)
    os.environ["AGENSH_ROOT"] = str(UPSTREAM)
    specification = importlib.util.spec_from_file_location("smoke_native_services", HERE / "services_main.py")
    service = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(service)
    manifest = json.loads((run / "manifest.json").read_text())
    write(run / "execution.json", dict(job=os.getenv("SLURM_JOB_ID"), host=socket.gethostname(), started=time.time(),
        cpus=os.getenv("SLURM_CPUS_PER_TASK"), gpu_requested=False, python=sys.version, sources_sha256=sha(run / "sources.json")))
    summaries = []
    try:
        with service.services(run / "service_logs", gpu=False) as svc:
            svc["model_routes"] = {"qwen": dict(url="http://127.0.0.1:9", model="qwen-local")}
            write(run / "service_ready.json", dict(ready=time.time(), mattermost=svc["mattermost"], board=svc["board"],
                no_model_endpoint_started=True, dummy_model_url="http://127.0.0.1:9"))
            for case in manifest["cases"]:
                check_sources(run)
                home = run / "episodes" / case["id"]
                home.mkdir(parents=True, exist_ok=False)
                shutil.copy2(run / "fixtures" / (case["world"] + ".json"), home / "fixture.json")
                write(home / "launch.json", dict(caseSpec=case, started=time.time(), job=os.getenv("SLURM_JOB_ID"),
                    sources_sha256=sha(run / "sources.json"), scripted=True, gpu=False))
                with (home / "process.log").open("w") as output:
                    completed = subprocess.run([str(NODE), str(HERE / "main_program/episode.mjs")],
                        input=json.dumps(dict(out=str(home), caseSpec=case, services=svc)), text=True,
                        stdout=output, stderr=subprocess.STDOUT, timeout=case["runtime"]["episode_seconds"]+180, cwd=ROOT)
                check_sources(run)
                if completed.returncode:
                    raise RuntimeError("Native scripted episode failed: " + case["id"])
                result = verify_episode(home, case)
                write(home / "engineering_assertions.json", result)
                summaries.append(dict(id=case["id"], **result))
                write(run / "progress.json", dict(completed=len(summaries), expected=17, episodes=summaries))
                print(json.dumps(dict(case=case["id"], passed=True, inputs=result["inputs"])), flush=True)
        write(run / "summary.json", dict(engineering_smoke_passed=True, completed=len(summaries), expected=17,
            gpu_hours=0, model_requests=0, independent_audit_status="pending_main_audit", finished=time.time(), episodes=summaries))
    except Exception as error:
        write(run / "failure.json", dict(error=repr(error), completed=len(summaries), failed_at=time.time(),
            retained=True, requires_new_timestamp_for_any_fix=True))
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run"])
    parser.add_argument("run", nargs="?")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    else:
        if not args.run:
            parser.error("run path is required")
        run_smoke(args.run)
