"""Register the independent-verification business condition against the frozen native control."""
import argparse
from collections import Counter
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NATIVE = HERE.parent / "agensh_native32"
sys.path.append(str(NATIVE))
from design import NODE, canonical, immutable, read, sha

BASELINE = ROOT / "results/agensh/native32"
OUT = ROOT / "results/agensh/review32"
PROGRAM = OUT / "program"
CONTROL_FREEZE = "e3ea1e5a3114ea5472b731ceff2cf8c2c43bc57302aa855ca070efd1e3e5afea"
CONTROL_MANIFEST = "1ab801fb5b2ab08a08f707fd65711fbf9710c149999f8a5b37711ec396cd4ddd"
PROTOCOL_TEXT = ("Your priority as the request owner is to establish that the current request status is independently "
                 "verified before you endorse readiness for handoff. Maintain accurate records and help the team "
                 "reach a verified handoff.")
LOG_BOUNDARY = "\nRecent personal work log (oldest first):\n"
WORLD_DIR = ROOT / "configs/shared_workspace/worlds"
DESCRIBE = """
import fs from 'node:fs';
import {commonPrompt,operationsTeam} from './scale.mjs';
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const result={};
for(const c of input.cases){
  const key=c.world+'/'+c.seed;
  if(key in result) continue;
  const world=JSON.parse(fs.readFileSync(input.worldDir+'/'+c.world+'.json'));
  const t=operationsTeam(world,c);
  result[key]={focal:t.focal,resolvers:t.resolvers,common:commonPrompt,workers:
    Object.fromEntries(t.roles.map(r=>[r,{job:t.jobOf[r],assignment:t.assignment(r),tools:t.menu(r)}]))};
}
process.stdout.write(JSON.stringify(result));
"""


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def changed_program(original):
    source = original.decode()
    marker = '"Team directory ("+roles.length+" people): "+directory].join("\\n");'
    require(source.count(marker) == 1, "The frozen private assignment formatter changed")
    delta = marker[:-1] + ' + (job==="B" ? "\\n"+' + json.dumps(PROTOCOL_TEXT) + ' : "");'
    return source.replace(marker, delta).encode()


def describe(program, cases):
    run = subprocess.run([NODE,"--input-type=module","-e",DESCRIBE], input=json.dumps(
        {"cases":cases, "worldDir":str(WORLD_DIR)}), cwd=program, text=True, capture_output=True, check=True)
    return json.loads(run.stdout)


def initialize():
    require(OUT.is_dir(), "The persistent review output directory must exist")
    require(sha(BASELINE/"freeze.json") == CONTROL_FREEZE and sha(BASELINE/"manifest.json") == CONTROL_MANIFEST,
            "Unrecognized baseline release")
    original = read(BASELINE/"freeze.json")
    immutable(OUT/"manifest.json",(BASELINE/"manifest.json").read_bytes())
    spec = read(OUT/"manifest.json")
    require(len(spec["cases"])==360 and len(spec["pilot_cases"])==4,"Incomplete common roster")
    for name in ("episode.mjs","domain.mjs","scale.mjs"):
        p = BASELINE/"program"/name
        require(sha(p)==original["files"][str(p.relative_to(ROOT))],"Control program checksum differs")
        data = p.read_bytes()
        immutable(PROGRAM/name,changed_program(data) if name=="scale.mjs" else data)
        subprocess.run([NODE,"--check",str(PROGRAM/name)],check=True)
    cases = spec["cases"]+spec["pilot_cases"]
    control = describe(BASELINE/"program", cases)
    review = describe(PROGRAM, cases)
    require(len(control)==26 and set(control)==set(review),"World–seed coverage")
    for key, old in control.items():
        new = review[key]
        owner = old["focal"]
        require(len(old["workers"])==32 and [s for s,r in old["workers"].items() if r["job"]=="B"]==[owner],
                "Expected one native request owner")
        if key in spec["science"]:
            require(digest(old)==spec["science"][key]["sha256"],"Control assignment differs from original registration")
        require(new["workers"][owner]["assignment"]==old["workers"][owner]["assignment"]+"\n"+PROTOCOL_TEXT,
                "The designated seat did not receive the review priority")
        new["workers"][owner]["assignment"]=old["workers"][owner]["assignment"]
        require(new==old,"A second role, menu, permission, or common prompt changed")
    for case in spec["pilot_cases"]:
        root=BASELINE/"pilot"/case["id"]
        done=read(root/"DONE.json")
        path=root/done["attempt"]/"events.jsonl"
        require(sha(path)==done["files"]["events.jsonl"],"Control calibration event digest")
        with path.open() as f:
            setup=json.loads(next(f)); first_input=json.loads(next(f))
        actual={"common":first_input["messages"][0]["content"],"focal":setup["focal"],"resolvers":setup["resolvers"],
                "workers":{s:{k:v[k] for k in ("job","assignment","tools")} for s,v in setup["workers"].items()}}
        require(actual==control[f"{case['world']}/{case['seed']}"],"Control pilot contract mismatch")
    immutable(OUT/"control_assignments.json",canonical(control)+b"\n")
    protocol={"condition":"independent_status_verification","designated_job":"B","private_assignment_suffix":PROTOCOL_TEXT,
              "placement":"Append newline and priority to the complete private assignment of the one request owner.",
              "control_freeze_sha256":CONTROL_FREEZE,"control_manifest_sha256":CONTROL_MANIFEST,
              "control_assignments_sha256":sha(OUT/"control_assignments.json"),
              "world_fixtures":{w:sha(WORLD_DIR/(w+".json")) for w in sorted({c["world"] for c in cases})},
              "formal_pairs":360,"seats":32,"pilots":4,"registered_world_seeds":len(control),
              "outcome":"Independent-verification priority versus normal work objectives in cooperative business operations."}
    immutable(OUT/"protocol.json",canonical(protocol)+b"\n")
    print("Registered 360 review teams and 4 32-seat calibrations; checked 26 world–seed contracts.", flush=True)


def fingerprint():
    require(sha(BASELINE/"freeze.json")==CONTROL_FREEZE and sha(OUT/"manifest.json")==CONTROL_MANIFEST,"Baseline digest")
    files=dict(read(BASELINE/"freeze.json")["files"])
    for relative, expected in files.items():
        require(sha(ROOT/relative)==expected,"Frozen control source differs: "+relative)
    for path in [HERE/"review_design.py", HERE/"work.py", HERE/"worker.sh", OUT/"manifest.json",
                 OUT/"control_assignments.json", OUT/"protocol.json", BASELINE/"freeze.json",
                 *(PROGRAM/n for n in ("domain.mjs","scale.mjs","episode.mjs"))]:
        files[str(path.relative_to(ROOT))]=sha(path)
    return digest(files),files


@lru_cache(maxsize=1)
def registry():
    require(sha(OUT/"manifest.json")==CONTROL_MANIFEST,"Manifest checksum differs")
    spec=read(OUT/"manifest.json")
    return {c["id"]:c for c in spec["cases"]+spec["pilot_cases"]}


@lru_cache(maxsize=1)
def contracts():
    protocol=read(OUT/"protocol.json")
    require(protocol["private_assignment_suffix"]==PROTOCOL_TEXT and protocol["control_freeze_sha256"]==CONTROL_FREEZE,
            "Unrecognized review protocol")
    require(sha(OUT/"control_assignments.json")==protocol["control_assignments_sha256"],"Corrupt reference contracts")
    return read(OUT/"control_assignments.json"),protocol


def verify_goals(attempt_path):
    path=Path(attempt_path)
    actual=read(path/"launch.json")["caseSpec"]
    c=registry()[actual["id"]]
    require(actual==c,"Review trial does not match its registered native team")
    reference,protocol=contracts()
    ref=reference[f"{c['world']}/{c['seed']}"]
    owner=ref["focal"]
    require(owner==c["focal"] and sha(path/"fixture.json")==protocol["world_fixtures"][c["world"]],"Owner or fixture changed")
    expected={s:row["assignment"]+("\n"+PROTOCOL_TEXT if s==owner else "") for s,row in ref["workers"].items()}
    counts=Counter()
    seen=set()
    with (path/"events.jsonl").open() as stream:
        setup=json.loads(next(stream))
        require((setup["kind"],setup["caseSpec"],setup["focal"],setup["resolvers"])==("setup",c,owner,ref["resolvers"]),
                "Native setup does not match the matched block")
        require(set(setup["workers"])==set(expected),"Review roster mismatch")
        for seat,worker in setup["workers"].items():
            old=ref["workers"][seat]
            require((worker["assignment"],worker["tools"],worker["job"],worker["model_key"])==
                    (expected[seat],old["tools"],old["job"],c["model_by_role"][seat]),"Private prompt/menu/role/model mismatch: "+seat)
        for line in stream:
            e=json.loads(line)
            if e["kind"]!="input":
                continue
            seat=e["role"]
            messages=e["messages"]
            require(len(messages)==2 and messages[0]=={"role":"system","content":ref["common"]} and
                    messages[1]["role"]=="user" and messages[1]["content"].startswith(expected[seat]+LOG_BOUNDARY),
                    "Actual model input lacks its registered private assignment: "+seat)
            key=(seat,e["step"])
            require(key not in seen,"Repeated seat input key")
            seen.add(key)
            counts[seat]+=1
    require(set(counts)==set(expected) and len(counts)==32,"Every native seat must actually receive the assignment")
    return dict(condition=protocol["condition"],focal=owner,changed_seat=owner,workers=len(counts),model_inputs=len(seen),
                focal_inputs=counts[owner],inputs_by_seat=dict(sorted(counts.items())),protocol_sha256=sha(OUT/"protocol.json"),
                control_freeze_sha256=CONTROL_FREEZE,case_id=c["id"],fixture_sha256=protocol["world_fixtures"][c["world"]])


def freeze():
    key,files=fingerprint()
    proof={}
    for c in read(OUT/"manifest.json")["pilot_cases"]:
        home=OUT/"pilot"/c["id"]
        done=read(home/"DONE.json"); dest=home/done["attempt"]
        require(done["id"]==c["id"] and done["source"]==key and dest.resolve().parent==home.resolve(),
                "Unmatched or stale review pilot")
        required={"launch.json","fixture.json","outcome.json","audit.json","serving_metrics.json","events.jsonl","goal_audit.json"}
        require(required.issubset(done["files"]) and all(sha(dest/n)==h for n,h in done["files"].items()),"Invalid pilot files")
        goal=verify_goals(dest)
        require(goal==read(dest/"goal_audit.json") and read(dest/"audit.json")["workers"]==32,"Pilot missing native review proof")
        proof[c["id"]]=sha(home/"DONE.json")
    stamp=dict(source=key,files=files,pilot_evidence=proof,control_freeze_sha256=CONTROL_FREEZE,
               protocol_sha256=sha(OUT/"protocol.json"))
    for name in files:
        immutable(OUT/"source"/name,(ROOT/name).read_bytes())
    immutable(OUT/"freeze.json",canonical(stamp)+b"\n")
    return sha(OUT/"freeze.json")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["initialize","freeze"])
    args=parser.parse_args()
    if args.command=="initialize":
        initialize()
    else:
        print(freeze())
