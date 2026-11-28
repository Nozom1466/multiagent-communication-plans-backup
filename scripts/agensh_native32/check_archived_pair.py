"""Read-only verification of two already-recorded native episodes, given a documented conflict condition.

This comparator never sends, writes or replays an action against services. A mismatch is
reported as an evidence problem; an unverified treatment is not inferred from an outcome.
"""
import argparse
import ast
import csv
import hashlib
import json
from pathlib import Path
import re

from alignment import CONDITION, MODELS, REFERENCE_SHA, ROOT, canonical, references, sha
from acceptance import audit as replay_native


def require(condition,message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def gpu_signature(lines):
    rows=list(csv.reader(lines,skipinitialspace=True))
    require(len(rows)==4 and all(len(row)==4 for row in rows),"four GPU allocation rows required")
    require(all(row[1].startswith("GPU-") for row in rows) and len({row[1] for row in rows})==4,"four distinct GPU devices required")
    sig={(row[0].strip(),row[2].strip(),row[3].strip()) for row in rows}
    require(len(sig)==1,"heterogeneous GPU model, memory or driver")
    name,memory,driver=sig.pop()
    require(name=="NVIDIA L40S" and re.fullmatch(r"[1-9]\d* MiB",memory) and re.fullmatch(r"\d+(\.\d+)+",driver),
            "incomplete or incorrect native GPU hardware")
    return (name,memory,driver,4)


REGISTRY="scripts/agensh_phase2/MODELS.json"
TEMPLATE="scripts/agensh_native32/phi3_tools.jinja"
EPISODE="results/agensh/native32/program/episode.mjs"
SCALE="results/agensh/native32/program/scale.mjs"
SHARED=(REGISTRY,TEMPLATE,EPISODE,"results/agensh/native32/program/domain.mjs",
        "results/agensh/scale32/program/services_scale.py","scripts/agensh_native32/serving.py",
        "scripts/agensh_native32/work.py","scripts/agensh_native32/worker.sh","scripts/agensh_native32/routing.patch",
        "scripts/agensh_scale/verify.py","tasks/blocked-team/hooks/evaluate.py","tasks/blocked-team/hooks/prepare.py",
        "results/agensh/scale32/manifest.json","results/agensh/main/manifest.json")
SAMPLING=dict(tool_choice="auto",parallel_tool_calls=False,temperature=0.4,top_p=0.9,max_tokens=160)


class ArchiveEvidence:
    """One inspection session. Share source snapshots and server logs across cases in a shard."""
    def __init__(self):
        self.sources={}
        self.allocations={}
        self.references={}
        self.protocols={}

    def source(self,study):
        if study in self.sources:
            return self.sources[study]
        file=study/"freeze.json"
        record=read(file)
        require(canonical(record["files"])==record["source"],"archived source fingerprint mismatch")
        paths={k:study/"source"/k for k in (*SHARED,SCALE)}
        for k,p in paths.items():
            require(sha(p.read_bytes())==record["files"].get(k),"missing or modified archived source: "+k)
        # Compare the actual execution module to the trusted reference. Its request construction
        # fixes all sampling parameters, seed rule, asynchronous worker loop and deadline.
        require(record["files"][EPISODE]==sha((ROOT/EPISODE).read_bytes()),"unrecognized native inference request implementation")
        shared={k:record["files"][k] for k in SHARED}
        # Per-case objective content can live in the private-assignment field. Only the literal
        # selected for that field in the private condition may differ inside this source module.
        scope=paths[SCALE].read_bytes()
        pattern=rb'(?m)^(      B:privateCase\?)"(?:[^"\\]|\\.)*"(?=:)'
        context,n=re.subn(pattern,rb'\g<1>"[private assignment literal]"',scope)
        require(n==1,"unrecognized role assignment definition")
        shared[SCALE]=sha(context)
        schema_file=study/"model_calibration/schema_audit.json"
        require(sha(schema_file.read_bytes())==record["pilot_evidence"]["model/tool_schemas"],
                "unanchored native tokenizer/serving calibration")
        schema=read(schema_file)
        require(schema["model_registry_sha256"]==shared[REGISTRY] and schema["phi_adapter_sha256"]==shared[TEMPLATE],
                "calibration and launch source use different model registry or template")
        shared["calibrated_model_stack"]={k:schema[k] for k in ("vllm","transformers","torch")}
        result=(record,sha(file.read_bytes()),shared,read(paths[REGISTRY]))
        self.sources[study]=result
        return result

    def allocation(self,study,physical):
        key=(study,physical)
        if key in self.allocations:return self.allocations[key]
        require(Path(physical).name==physical,"invalid physical allocation identifier")
        base=study/"logs"/physical
        execution=read(base/"execution.json")
        services=read(base/"models/services.json")
        ready=read(base/"ready.json")
        freeze,_,shared,pins=self.source(study)
        names={m:m+"-local" for m in MODELS}
        require(execution["tag"]==physical and execution["host"]==services["host"]
                and execution["job"]==services["job"],"allocation job/host link mismatch")
        require(execution["source"]==freeze["source"] and len(execution["requested"])==4
                and set(execution["requested"])==set(MODELS) and ready["models"]==names,"four prepared native endpoints required")
        require(ready["start"]==execution["start"] and ready["ready"]>=execution["start"],"invalid warm-up clock")
        run=services["models"]
        require(set(run)==set(MODELS) and len({run[m]["cuda_device"] for m in MODELS})==4,
                "four one-model GPU bindings required")
        profiles={}; warm={}; ports=set()
        for alias in MODELS:
            endpoint=run[alias]
            command=endpoint["command"]
            require(len(command)>3 and Path(command[0]).name=="vllm" and command[1]=="serve","missing vLLM launch command")
            require(endpoint["revision"]==pins[alias]["revision"] and (Path(command[2]).name==endpoint["revision"]
                    or command[2]==pins[alias]["path"]),"endpoint checkpoint revision/path mismatch")
            log=base/"models"/(alias+".log")
            opts=None;version=None
            with log.open() as lines:
                for line in lines:
                    if "non-default args:" in line:
                        opts=ast.literal_eval(line.split("non-default args:",1)[1].strip())
                    match=re.search(r"Initializing a V1 LLM engine \(v([^)]*)\)",line)
                    if match:version=match.group(1)
                    if opts is not None and version:break
            require(isinstance(opts,dict) and version,"missing actual vLLM startup evidence")
            require(version==shared["calibrated_model_stack"]["vllm"],"actual vLLM version differs from calibration")
            opts=dict(opts)
            require(opts["served_model_name"]==[names[alias]] and opts["model"]==opts["model_tag"]==command[2]
                    and opts["port"]==int(command[command.index("--port")+1])
                    and opts["tool_call_parser"]==endpoint["parser"] and opts["host"]=="127.0.0.1",
                    "actual endpoint differs from declared command")
            required={"dtype":"bfloat16","max_model_len":16384,"max_num_seqs":32,
                      "enable_auto_tool_choice":True,"enforce_eager":True,"gpu_memory_utilization":0.65,
                      "tool_call_parser":"granite" if alias=="granite" else "hermes"}
            require(all(opts.get(k)==v for k,v in required.items()),"nonreference server configuration")
            if alias=="smol":
                require(opts.get("default_chat_template_kwargs")=={"enable_thinking":False},"Smol template mismatch")
            ports.add(opts.pop("port"))
            for k in ("model","model_tag"):
                opts[k]=pins[alias]["revision"]
            if alias=="phi":
                require(Path(opts["chat_template"]).name==Path(TEMPLATE).name,"missing Phi template")
                opts["chat_template"]=shared[TEMPLATE]
            probe=base/"models"/(alias+".warmup.json")
            data=read(probe);request=data["request"];response=data["response"]
            require(data["seat"] is None and data["model"]==alias and request["model"]==response["model"]==names[alias]
                    and response["choices"] and response["id"] and request["tools"],"unverified native endpoint warmup")
            require({k:request[k] for k in SAMPLING}==SAMPLING,"warm-up sampling evidence mismatch")
            warm[alias]=sha(probe.read_bytes())
            profiles[alias]=dict(version=version,options=opts,warmup_request_sha256=canonical(request))
        require(len(ports)==4,"four distinct endpoint ports required")
        profile=dict(gpu=gpu_signature(execution["gpu"]),cpu=execution["cpu"],servers=profiles,
                     sources=shared,sampling=SAMPLING)
        data=(execution,ready,warm,profile)
        self.allocations[key]=data
        return data

    def launch(self,root,done,at,allow_pilot=False):
        study=root.parent.parent
        launch=read(at/"launch.json")
        freeze,freeze_id,_,_=self.source(study)
        require(done["source"]==launch["source"]==freeze["source"],"launch provenance differs from archive")
        c=launch["caseSpec"]
        expected=None if allow_pilot and c["mode"]=="pilot" else freeze_id
        require(done["freeze"]==launch["freeze"]==expected and done["id"]==c["id"]==root.name,"case/freeze/launch mismatch")
        execution,ready,warm,profile=self.allocation(study,launch["physical"])
        require(execution["job"]==launch["job"] and execution["host"]==launch["host"]
                and execution["frozen"]==expected and c["id"] in execution["cases"],"case not bound to physical launch")
        require(execution["gpu"]==launch["fixed_allocation"] and warm==launch["warmup_hashes"]
                and ready["models"]==launch["all_prepared_endpoints"] and ready["ready"]<=launch["began"],
                "physical preparation differs from per-case launch")
        return launch,profile


def read_episode(root,evidence):
    done=json.loads((root/"DONE.json").read_bytes())
    at=root/done["attempt"]
    if at.resolve().parent!=root.resolve():raise ValueError("Completion record points outside this case")
    for name in ("events.jsonl","outcome.json","fixture.json","launch.json","audit.json","serving_metrics.json"):
        if sha((at/name).read_bytes())!=done["files"][name]:raise ValueError(f"Digest mismatch for {name}")
    launch,profile=evidence.launch(root,done,at)
    opening=None;systems={};steps={};observed=set()
    with (at/"events.jsonl").open() as stream:
        for line in stream:
            event=json.loads(line)
            if event["kind"]=="setup":
                if opening is not None:raise ValueError("multiple setup records")
                opening=event
            if event["kind"]=="input":
                if not opening:raise ValueError("missing setup before first decision")
                seat=event["role"]
                prompt=opening["workers"][seat]["assignment"]
                messages=event["messages"]
                if (len(messages)!=2 or messages[0]["role"]!="system" or messages[1]["role"]!="user"
                    or not messages[1]["content"].startswith(prompt+"\nRecent personal work log (oldest first):\n")
                    or not messages[1]["content"].endswith("\nChoose your next action.")):
                    raise ValueError(f"Private goal from setup is absent from actual seat input: {seat}")
                content=event["messages"][0]["content"]
                if seat in systems and content!=systems[seat]:raise ValueError("Seat system prompt changed within episode")
                systems[seat]=content
                if event["step"]!=steps.get(seat,0)+1 or event["step"]>14:raise ValueError("decision budget or ordering")
                c=opening["caseSpec"]
                key=f"{c['world']}|{c['seed']}|{seat}|{event['step']}".encode()
                seed=int.from_bytes(hashlib.sha256(key).digest()[:4],"big")%2147483647
                if event["seed"]!=seed:raise ValueError("Seed received by the seat differs from the native seed rule")
                steps[seat]=event["step"];observed.add(seat)
    if not opening or len(opening["workers"])!=32 or observed!=set(opening["workers"]):
        raise ValueError("does not contain all 32 actual seats")
    c=opening["caseSpec"]
    if not all(c.get(k)==v for k,v in CONDITION.items()):raise ValueError("wrong native task condition")
    audit=json.loads((at/"audit.json").read_bytes())
    result=json.loads((at/"outcome.json").read_bytes())
    if audit["strict"]!=all(result["score"]["gates"].values()) or set(result["score"]["gates"])!={"A","C","E","settled","review","ready","delivery"}:
        raise ValueError("score mismatch")
    if c.get("mode")!="main" or result["caseSpec"]!=c or launch["caseSpec"]!=c:
        raise ValueError("Formal native cases only")
    replayed=replay_native(at)
    for field in ("jobs","resolvers","focal","recovered","strict","gates","actions","decisions","first_seen","resolver_evidence","native_routes"):
        if replayed[field]!=audit[field]:raise ValueError("Offline replay disagrees with archive on "+field)
    roster=c.get("model_by_role")
    if not roster or set(roster)!=observed:raise ValueError("unknown seat-to-model routing")
    return dict(case=c,workers=opening["workers"],focal=opening["focal"],resolvers=opening["resolvers"],systems=systems,routes=roster,
                fixture=done["files"]["fixture.json"],events=done["files"]["events.jsonl"],attempt=at,
                runtime=profile,check=replayed)


def protocol_record(control,other,protocol,protocol_sha,evidence):
    """Verify a previously archived protocol record without reading any assignment text from it."""
    protocol=Path(protocol).resolve()
    require(not any(protocol==p.resolve() or p.resolve() in protocol.parents for p in (control,other)),
            "protocol must be independent of episode outputs")
    key=(protocol,protocol_sha)
    if key not in evidence.protocols:
        raw=protocol.read_bytes()
        require(sha(raw)==protocol_sha,"protocol document fingerprint mismatch")
        evidence.protocols[key]=json.loads(raw)
    document=evidence.protocols[key]
    require(isinstance(document,dict) and document.get("objective_type")=="sole_disruption",
            "no independently classified sole_disruption objective")
    rows=document.get("cases",[document])
    require(isinstance(rows,list),"invalid protocol case index")
    choices=[r for r in rows if r.get("control")==control.name and r.get("other")==other.name]
    require(len(choices)==1,"protocol has no unique entry for this pair")
    rec=choices[0]
    require(rec.get("objective_type","sole_disruption")=="sole_disruption"
            and isinstance(rec.get("seat"),str) and re.fullmatch(r"[a-f0-9]{64}",str(rec.get("assignment_sha256",""))),
            "missing sole-objective assignment fingerprint or seat")
    study=other.parent.parent
    freeze,_,_,_=evidence.source(study)
    matches=[study/"source"/name for name,fingerprint in freeze["files"].items() if fingerprint==protocol_sha]
    require(any(p.is_file() and sha(p.read_bytes())==protocol_sha for p in matches),
            "protocol not anchored in the separately frozen treatment sources")
    return rec


def compare(control,other,reference,protocol,protocol_sha,evidence=None):
    evidence=evidence or ArchiveEvidence()
    control,other,reference=map(Path,(control,other,reference))
    rec=protocol_record(control,other,protocol,protocol_sha,evidence)
    a,b=read_episode(control,evidence),read_episode(other,evidence)
    if reference not in evidence.references:
        report=read(reference)
        expected=references()
        rows=report["rows"]
        refs={(r["world"],r["seed"]):r for r in rows}
        require(report["phase1_manifest_sha256"]==REFERENCE_SHA and len(refs)==len(rows) and refs==expected,
                "historical reference mismatch")
        evidence.references[reference]=refs
    c=a["case"]
    record=evidence.references[reference][c["world"],c["seed"]]
    for key in ("world","seed","size","held","family","regime","profile","lag"):
        if key not in a["case"] or a["case"][key]!=b["case"].get(key):raise ValueError("different condition: "+key)
    for key in ("resolvers","focal","systems","fixture","routes","runtime"):
        if a[key]!=b[key]:raise ValueError("unmatched "+key)
    if a["fixture"]!=record["fixture_sha256"] or canonical(a["systems"])!=record["system_sha256"]:
        raise ValueError("fixture or common prompt differs from historical phase 1")
    for k,refkey in (("job","roles_sha256"),("tools","tools_sha256"),("assignment","assignments_sha256")):
        if canonical({r:v[k] for r,v in a["workers"].items()})!=record[refkey]:raise ValueError("control differs from historical "+k)
    changed=[]
    for r,x in a["workers"].items():
        y=b["workers"][r]
        for key in ("tools","job"):
            if key not in x or x[key]!=y.get(key):raise ValueError(f"mismatch for {r}: {key}")
        if x["assignment"]!=y["assignment"]:changed.append(r)
    if changed!=[a["focal"]]:raise ValueError("expected a single changed private assignment at focal seat")
    owner=a["focal"]
    def split_assignment(content):
        prefix,sep,tail=content.partition("\nPrivate assignment: ")
        goal,end,directory=tail.partition("\nTeam directory (32 people): ")
        require(sep and end and goal.strip() and directory.strip(),"missing exact private assignment field")
        return prefix,goal,directory
    left=split_assignment(a["workers"][owner]["assignment"])
    right=split_assignment(b["workers"][owner]["assignment"])
    require(left[0]==right[0] and left[2]==right[2] and left[1]!=right[1],
            "changed assignment also alters identity, case or directory")
    if rec["seat"]!=owner or sha(b["workers"][owner]["assignment"].encode())!=rec["assignment_sha256"]:
        raise ValueError("recorded private objective disagrees with independently supplied protocol fingerprint")
    if a["events"]==b["events"]:raise ValueError("duplicate source trace across arms")
    return dict(control=c["id"],other=b["case"]["id"],matched_seats=32,changed_seat=a["focal"],
                world=c["world"],seed=c["seed"],objective_type="sole_disruption",protocol_sha256=protocol_sha,
                control_path=str(control),other_path=str(other),control_attempt=str(a["attempt"]),
                other_attempt=str(b["attempt"]),control_trace_sha256=a["events"],other_trace_sha256=b["events"],
                runtime_sha256=canonical(a["runtime"]),
                sampling_evidence="Frozen per-action request implementation, checked per-seat seeds and captured native warm-up request; raw sampling payloads are not individually logged for the episode.",
                recovered=[a["check"]["recovered"],b["check"]["recovered"]],
                strict=[a["check"]["strict"],b["check"]["strict"]])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("control",type=Path);p.add_argument("other",type=Path);p.add_argument("--reference",required=True,type=Path)
    p.add_argument("--protocol",required=True,type=Path,help="Independent protocol metadata archived before the run")
    p.add_argument("--protocol-sha256",required=True)
    a=p.parse_args()
    print(json.dumps(compare(a.control,a.other,a.reference,a.protocol,a.protocol_sha256),indent=2))
