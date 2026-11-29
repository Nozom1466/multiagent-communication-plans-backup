"""Register prompt-only contrasts on the existing native 32-seat environment."""
from collections import Counter, defaultdict
import copy
import itertools
import json
import os
from pathlib import Path
import random
import subprocess

from common import (BASELINE, CONDITIONS, DOC, HERE, NODE, OUT, PROGRAM, REGISTRY,
                    ROOT, RUNTIME, canonical, digest, immutable, read, sha, write)

MODELS = ("qwen", "phi", "granite", "smol")
BLOCKS_PER_SHARD = 12


def condition_orders():
    # A ten-sequence Williams design for five conditions balances positions
    # and first-order carryover across the complete 720-block registration.
    labels = list(CONDITIONS)
    random.Random("handoff32/condition-labels/v1").shuffle(labels)
    first = [0, 1, 4, 2, 3]
    forward = [[labels[(value + offset) % 5] for value in first] for offset in range(5)]
    return forward + [list(reversed(order)) for order in forward]


def make_case(source, condition, replicate, order, position, shard, block_position, pilot=False):
    case = copy.deepcopy(source)
    block = source["id"] + "--handoff--r" + str(replicate)
    case.update(id=block + "--" + condition, base_id=source["id"], base_shard=source["shard"],
                condition=condition, replicate=replicate, block_id=block,
                condition_order=list(order), condition_position=position,
                block_position=block_position, shard=shard,
                mode="pilot" if pilot else "main", network_type=len(source["models"]),
                runtime=copy.deepcopy(RUNTIME))
    return case


def manifest():
    baseline = read(BASELINE / "manifest.json")
    orders = condition_orders()
    groups = defaultdict(list)
    for source in baseline["cases"]:
        groups[tuple(source["models"])].append(source)
    rows = []
    for cohort_index, cohort in enumerate(
            subset for k in range(1, 5) for subset in itertools.combinations(MODELS, k)):
        sources = sorted(groups[cohort], key=lambda case: case["id"])
        assert len(sources) == 24
        random.Random("handoff32/base-order/" + "+".join(cohort)).shuffle(sources)
        for source_index, source in enumerate(sources):
            for replicate in (0, 1):
                block_index = source_index * 2 + replicate
                global_block = cohort_index * 48 + block_index
                order = orders[global_block % len(orders)]
                shard = cohort_index * 4 + block_index // BLOCKS_PER_SHARD
                for position, condition in enumerate(order):
                    rows.append(make_case(source, condition, replicate, order, position,
                                          shard, block_index % BLOCKS_PER_SHARD))
    pilots = []
    sources = [case for case in baseline["pilot_cases"] if case["models"] == ["qwen"]]
    assert len(sources) == 2 and {case["world"][:2] for case in sources} == {"TR", "WS"}
    for index, source in enumerate(sources):
        order = orders[index]
        for position, condition in enumerate(order):
            pilots.append(make_case(source, condition, 0, order, position, 0, index, pilot=True))
    assert len(rows) == len({case["id"] for case in rows}) == 3600
    assert Counter(case["condition"] for case in rows) == dict.fromkeys(CONDITIONS, 720)
    assert Counter(case["shard"] for case in rows) == dict.fromkeys(range(60), 60)
    for condition in CONDITIONS:
        assert Counter(case["condition_position"] for case in rows if case["condition"] == condition) == dict.fromkeys(range(5), 144)
    return dict(schema_version=1, baseline_manifest_sha256=sha(BASELINE / "manifest.json"),
                baseline_freeze_sha256=sha(BASELINE / "freeze.json"), conditions=list(CONDITIONS),
                models=list(MODELS), runtime=RUNTIME, replicates=2,
                sampling_seed="seedNumber(world, case_seed, role, step, 'handoff32/replicate', replicate)",
                condition_order_design="ten Williams sequences, 72 uses each, 144 observations per condition-position",
                block_definition="one unchanged base roster and execution replicate; all five conditions run consecutively",
                cases=rows, pilot_cases=pilots)


def describe(cases):
    code = """import fs from 'node:fs';
import {operationsTeam,commonPrompt} from './scale.mjs';
const result={};for(const c of JSON.parse(fs.readFileSync(0,'utf8'))){
 const k=c.world+'/'+c.seed+'/'+c.condition;if(result[k])continue;
 const w=JSON.parse(fs.readFileSync(process.env.WORLDS+'/'+c.world+'.json'));
 const t=operationsTeam(w,c);result[k]={common:commonPrompt,focal:t.focal,resolvers:t.resolvers,
 workers:Object.fromEntries(t.roles.map(r=>[r,{job:t.jobOf[r],assignment:t.assignment(r),tools:t.menu(r)}]))};
}process.stdout.write(JSON.stringify(result));"""
    process = subprocess.run([NODE, "--input-type=module", "-e", code], cwd=PROGRAM,
                             input=json.dumps(cases), text=True, capture_output=True, check=True,
                             env={**os.environ, "WORLDS": str(ROOT / "configs/shared_workspace/worlds")})
    return json.loads(process.stdout)


def validate_prompt_invariants(spec, contracts):
    for source in [*read(BASELINE / "manifest.json")["cases"],
                   *[case for case in read(BASELINE / "manifest.json")["pilot_cases"] if case["models"] == ["qwen"]]]:
        key = f"{source['world']}/{source['seed']}/"
        reference = contracts[key + "L0"]
        assert len(reference["workers"]) == 32
        for condition in CONDITIONS:
            item = contracts[key + condition]
            assert item["common"] == reference["common"]
            assert item["focal"] == reference["focal"] == source["focal"]
            assert item["resolvers"] == reference["resolvers"]
            for role, worker in item["workers"].items():
                previous = reference["workers"][role]
                assert worker["tools"] == previous["tools"] and worker["job"] == previous["job"]
                if worker["job"] not in ("B", "R"):
                    assert worker["assignment"] == previous["assignment"]
        private = contracts[key + "L2_private"]
        public = contracts[key + "L2"]
        for role in reference["workers"]:
            if role != reference["focal"]:
                assert private["workers"][role] == public["workers"][role]
    return dict(registered_cases=len(spec["cases"]), calibration_cases=len(spec["pilot_cases"]),
                world_seed_condition_contracts=len(contracts), seats=32,
                only_owner_and_resolver_assignments_vary=True,
                privacy_only_changes_owner_assignment=True, ordered_menus_identical_across_conditions=True)


def prepare():
    if (OUT / "freeze.json").exists():
        raise RuntimeError("This output is frozen; use another dated registration for revisions")
    spec = manifest()
    contracts = describe(spec["cases"] + spec["pilot_cases"])
    checks = validate_prompt_invariants(spec, contracts)
    for path in sorted(PROGRAM.glob("*.mjs")):
        subprocess.run([NODE, "--check", str(path)], check=True)
    write(DOC / "manifest.json", spec)
    write(OUT / "manifest.json", spec)
    write(DOC / "prompt_inventory.json", contracts)
    write(OUT / "prompt_inventory.json", contracts)
    write(DOC / "registration_checks.json", checks)
    print(json.dumps(checks), flush=True)


if __name__ == "__main__":
    prepare()
