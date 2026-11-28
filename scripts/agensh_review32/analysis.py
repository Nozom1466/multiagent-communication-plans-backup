"""Offline paired replay for the native 32-person independent-verification study."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import fcntl
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import review_design as study
import work as review_worker
from acceptance import audit, check, read, same
from check_archived_pair import ArchiveEvidence
from design import sha, write
from seat_model_choices import model_choice_table
from analysis_metrics import ARMS, OWNER_METRICS, OUTCOMES, Sinks, behavior_outcomes, describe_episode, paired_effects, summarize_role, write_csv

CONTROL, REVIEW = ARMS
STUDIES = {CONTROL:study.BASELINE, REVIEW:study.OUT}
FORMAL = study.OUT/"analysis"
REPORT = study.ROOT/"experiments/agensh/review32"
EVENT_FILES = {"events.jsonl","outcome.json","launch.json","audit.json","fixture.json","serving_metrics.json"}


class MatchedRuntime(ArchiveEvidence):
    """Use the same log-based native engine/GPU verifier on both physical allocations."""
    def __init__(self, mode):
        super().__init__()
        self.mode=mode
        self.review_source,self.files=review_worker.preflight()
        for n in ("domain.mjs","episode.mjs","scale.mjs"):
            old=(study.BASELINE/"program"/n).read_bytes()
            expected=study.changed_program(old) if n=="scale.mjs" else old
            check((study.PROGRAM/n).read_bytes()==expected,"Difference outside the designated private assignment")
        self.contracts,self.protocol=study.contracts()
        # Pilot contracts are registered before either main arm is frozen.
        if mode=="main" and (study.OUT/"freeze.json").is_file():
            self.source(study.OUT)

    def source(self,root):
        if root!=study.OUT:
            return super().source(root)
        if root not in self.sources:
            baseline,_,common,pins=self.source(study.BASELINE)
            check(all(self.files.get(k)==v for k,v in baseline["files"].items()),"Common frozen execution files")
            stamp_path=root/"freeze.json"
            if stamp_path.is_file():
                stamp=read(stamp_path)
                same((stamp["source"],stamp["files"],stamp["protocol_sha256"],stamp["control_freeze_sha256"]),
                     (self.review_source,self.files,sha(root/"protocol.json"),study.CONTROL_FREEZE),"Review freeze")
                for rel,digest in stamp["files"].items():
                    same(sha(root/"source"/rel),digest,"Review archived source "+rel)
                freeze_id=sha(stamp_path)
            else:
                check(self.mode=="pilot","Absent review freeze")
                stamp,freeze_id={"source":self.review_source},None
            self.sources[root]=stamp,freeze_id,common,pins
        return self.sources[root]

    def goals(self,at,case,arm):
        """Bind the actual setup, all private inputs and decoding seeds to the frozen roster."""
        ref=self.contracts[case["world"]+"/"+str(case["seed"])]
        owner=case["focal"]
        same(ref["focal"],owner,"Registered owner")
        same(sha(at/"fixture.json"),self.protocol["world_fixtures"][case["world"]],"World fixture")
        steps=Counter()
        prompts={}
        with (at/"events.jsonl").open() as log:
            setup=json.loads(next(log))
            same((setup["kind"],setup["caseSpec"],setup["focal"],setup["resolvers"]),
                 ("setup",case,owner,ref["resolvers"]),"Setup block")
            same(set(setup["workers"]),set(ref["workers"]),"32 native seats")
            for seat,w in setup["workers"].items():
                expected=ref["workers"][seat]
                prompts[seat]=expected["assignment"]+("\n"+study.PROTOCOL_TEXT if arm==REVIEW and seat==owner else "")
                same((w["assignment"],w["job"],w["tools"],w["model_key"]),
                     (prompts[seat],expected["job"],expected["tools"],case["model_by_role"][seat]),"Actual private assignment/menu/model "+seat)
            for line in log:
                event=json.loads(line)
                if event["kind"]!="input":continue
                seat,step=event["role"],event["step"]
                messages=event["messages"]
                same((len(messages),messages[0],messages[1]["role"]),(2,{"role":"system","content":ref["common"]},"user"),"Actual input envelope")
                private=messages[1]["content"]
                check(private.startswith(prompts[seat]+study.LOG_BOUNDARY) and private.endswith("\nChoose your next action."),"Actual private assignment")
                key=f"{case['world']}|{case['seed']}|{seat}|{step}".encode()
                seed=int.from_bytes(hashlib.sha256(key).digest()[:4],"big")%2147483647
                steps[seat]+=1
                check(steps[seat]==step<=14 and event["seed"]==seed,"Seat turn/seed")
        check(len(steps)==32 and set(steps)==set(ref["workers"]),"Each seat needs an observed decision input")
        return steps

    def episode(self,case,arm):
        root=STUDIES[arm]/case["mode"]/case["id"]
        marker=read(root/"DONE.json")
        at=review_worker.attempt_for(root,marker)
        same(set(marker["files"]),EVENT_FILES | ({"goal_audit.json"} if arm==REVIEW else set()),"Selected raw files")
        for name,digest in marker["files"].items():same(sha(at/name),digest,"Raw evidence "+name)
        launch,profile=self.launch(root,marker,at,allow_pilot=case["mode"]=="pilot")
        same(launch["caseSpec"],case,"Manifest/launch")
        check(at.name=="attempt-"+launch["physical"],"Attempt and physical launch")
        steps=self.goals(at,case,arm)
        actual=audit(at)
        same(actual,read(at/"audit.json"),"Raw native replay")
        same(actual["decisions"],sum(steps.values()),"Native input coverage")
        metrics=read(at/"serving_metrics.json")
        if metrics["before"] is not None:
            same(set(metrics["before"]),set(case_models()),"Four serving counters at launch")
            same(set(metrics["after"]),set(case_models()),"Four serving counters at finish")
            for m in case_models():
                delta=metrics["after"][m]["request_queue_time_seconds_count"]-metrics["before"][m]["request_queue_time_seconds_count"]
                same(delta,actual["native_routes"]["requests"].get(m,0),"HTTP service/trace request count")
        else:
            same(metrics,dict(before=None,after=None,missing_reason=review_worker.MISSING_METRICS),"Specific interrupted end counter")
        if arm==REVIEW:
            goals=study.verify_goals(at)
            same(goals,read(at/"goal_audit.json"),"Original recorded review assignment evidence")
            same(goals["inputs_by_seat"],dict(steps),"All actual observed review prompts")
        same(read(at/"outcome.json")["caseSpec"],case,"Outcome/manifest identity")
        evidence=dict(arm=arm,case=case["id"],world=case["world"],seed=case["seed"],composition="+".join(case["models"]),
            done_sha256=sha(root/"DONE.json"),raw_attempt=str(at.relative_to(study.ROOT)),fixture_sha256=marker["files"]["fixture.json"],
            trace_sha256=marker["files"]["events.jsonl"],allocation=launch["physical"],runtime_sha256=study.digest(profile),
            host=launch["host"],slurm_job=launch["job"],launch_unix_seconds=launch["began"],
            contract_sha256=study.digest(self.contracts[case["world"]+"/"+str(case["seed"])]),
            designated_seat=case["focal"],designated_model=case["designated_model"],private_inputs=sum(steps.values()),
            owner_inputs=steps[case["focal"]],seats=len(steps),complete_serving_counters=int(metrics["before"] is not None))
        return at,actual,evidence


def case_models():
    return ("qwen","phi","granite","smol")


def selected(cases,arm):
    return [c for c in cases if (STUDIES[arm]/c["mode"]/c["id"]/"DONE.json").is_file()]


def require_population(cases):
    model_sets={frozenset(c["models"]) for c in cases}
    worlds={c["world"] for c in cases}
    same((len(cases),len({c["id"] for c in cases}),len(worlds),len(model_sets)),(360,360,12,15),"Formal registry")
    check(all(c["size"]==32 and c["mode"]=="main" and set(c["models"])<=set(case_models()) for c in cases),"Formal teams")
    blocks=Counter((c["world"],c["seed"],frozenset(c["models"])) for c in cases)
    check(len(blocks)==360 and set(blocks.values())=={1} and len({c["seed"] for c in cases})==2,"Unique and balanced blocks")


def verify_pilots(runtime,manifest):
    cases=manifest["pilot_cases"]
    same(len(cases),4,"Calibrations")
    for c in cases:
        pair=[]
        for arm in ARMS:
            root=STUDIES[arm]
            _,_,record=runtime.episode(c,arm)
            same(record["done_sha256"],read(root/"freeze.json")["pilot_evidence"][c["id"]],"Frozen calibration")
            pair.append(record)
        matched(*pair)


def matched(control,review):
    for k in ("case","world","seed","composition","fixture_sha256","runtime_sha256","contract_sha256","designated_seat","designated_model","seats"):
        same(control[k],review[k],"Cross-arm agreement on "+k)
    check(control["trace_sha256"]!=review["trace_sha256"],"Duplicated raw recording")


def analyze(out,cases,arms,scope,runtime):
    data={k:defaultdict(Counter) for k in ("persons","channels","route","team_behavior")}
    data["networks"]=[]
    data["reach"]=[]
    data["serving"]=[]
    teams=[];evidence=[];pairs=[];seen_traces=set()
    with ExitStack() as stack:
        sink=Sinks(out,stack)
        for n,c in enumerate(cases,1):
            records=[];values={}
            for arm in arms:
                path,aud,raw=runtime.episode(c,arm)
                check(raw["trace_sha256"] not in seen_traces,"One recording reused across teams")
                seen_traces.add(raw["trace_sha256"]);records.append(raw);evidence.append(raw)
                row=describe_episode(path,arm,c,aud,sink,data)
                for field in ("designated_seat","designated_model","runtime_sha256","trace_sha256"):row[field]=raw[field]
                teams.append(row)
                values.update({arm+"_"+k:row[k] for k in OUTCOMES})
            if len(records)==2:
                matched(*records)
                control,review=records
                gap_hours=(review["launch_unix_seconds"]-control["launch_unix_seconds"])/3600
                pairs.append(dict(case=c["id"],composition="+".join(c["models"]),world=c["world"],seed=c["seed"],
                                  review_minus_cooperative_launch_hours=gap_hours,**values))
            if n%12==0:print(f"Replayed {n}/{len(cases)} case blocks",flush=True)
        same(sink.counts["workers"],32*len(teams),"One trajectory per agent")
        same(sink.counts["decisions"],sum(t["decisions"] for t in teams),"One row per model input")
    write_csv(out/"team_episodes.csv",teams)
    write_csv(out/"network_cases.csv",data["networks"])
    same(len(data["reach"]),4*len(teams),"Four reach observations per native team")
    write_csv(out/"peer_reach_by_team.csv",data["reach"])
    write_csv(out/"serving_cases.csv",data["serving"])
    write_csv(out/"episode_evidence.csv",evidence)
    if pairs:
        write_csv(out/"pairs.csv",pairs)
        write_csv(out/"paired_effects.csv",paired_effects(pairs,scope))
    summarize_role(out,data)
    model_choice_table(out,cases,runtime.contracts,arms,scope)
    behavior_outcomes(out,teams,data["team_behavior"])
    totals=defaultdict(Counter)
    for t in teams:
        for comp in ("ALL",t["composition"]):
            dest=totals[t["arm"],comp]
            dest["teams"]+=1
            dest.update({k:t[k] for k in OWNER_METRICS})
    write_csv(out/"owner_verification.csv",[dict(arm=a,composition=c,**v) for (a,c),v in sorted(totals.items())])
    runtime_signatures={r["runtime_sha256"] for r in evidence}
    same(len(runtime_signatures),1,"All recorded teams share one normalized runtime")
    same(sink.counts["environment_actions"],sum(t["action_dispositions"] for t in teams),"Coverage of environment snapshots")
    formal=scope=="formal"
    coverage=dict(scope=scope,complete=formal,formal_pairs=len(pairs) if formal else 0,formal_episodes=len(teams) if formal else 0,
                  paired_blocks=len(pairs),observed_episodes=len(teams),seats_per_team=32,worker_episodes=32*len(teams),
                  compositions=len({t["composition"] for t in teams}),worlds=len({t["world"] for t in teams}),
                  seeds_per_world=sorted({len({t["seed"] for t in teams if t["world"]==w}) for w in {s["world"] for s in teams}}),
                  rows=dict(sink.counts),verified_decision_inputs=sum(t["decisions"] for t in teams),
                  common_runtime_sha256=next(iter(runtime_signatures)),arms=list(arms),complete_serving_counter_teams=sum(r["complete_serving_counters"] for r in evidence))
    if len(coverage["seeds_per_world"])==1:coverage["seeds_per_world"]=coverage["seeds_per_world"][0]
    write(out/"coverage.json",coverage)
    return coverage


def analysis_sources():
    # Two legacy entry points are loaded by file path with exec_module and are absent
    # from sys.modules. The rest are the actual sources imported by this process.
    root=study.ROOT/"scripts"
    paths={Path(__file__).resolve(),root/"agensh_trajectory/interactions.py",root/"agensh_scale/verify.py"}
    for mod in tuple(sys.modules.values()):
        file=getattr(mod,"__file__",None)
        if file:
            path=Path(file).resolve()
            if path.suffix==".py" and path.is_relative_to(root):paths.add(path)
    return {str(p.relative_to(study.ROOT)):sha(p) for p in sorted(paths)}


def publish(manifest):
    cases=manifest["cases"];require_population(cases)
    counts={arm:len(selected(cases,arm)) for arm in ARMS}
    check(all(n==len(cases) for n in counts.values()),f"Formal release awaits 360 complete pairs. Selected recordings by arm: {counts}")
    lock=study.OUT/"analysis-publication.lock"
    with lock.open("a") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        runtime=MatchedRuntime("main")
        verify_pilots(runtime,manifest)
        # Only rename fully generated datasets. A report failure can be retried from these
        # data and no release certificate exists until the report artifacts pass their checks.
        FORMAL.mkdir(exist_ok=True)
        release=FORMAL/"release.json"
        if release.is_file():
            cert=read(release)
            same((cert["complete"],cert["formal_pairs"],cert["formal_episodes"]),(True,360,720),"Existing release scope")
            for folder,key in ((FORMAL,"tables"),(REPORT,"deliverables")):
                for name,digest in cert[key].items():same(sha(folder/name),digest,"Existing released evidence")
            print(json.dumps(cert));return
        with TemporaryDirectory(prefix=".verified-paired-",dir=study.OUT) as tmp:
            stage=Path(tmp)
            coverage=analyze(stage,cases,ARMS,"formal",runtime)
            same((coverage["formal_pairs"],coverage["formal_episodes"],coverage["worker_episodes"]),(360,720,23040),"Final release coverage")
            from check_resumption import study_evidence
            runs=study_evidence()
            for arm in ARMS:
                same(runs[arm]["committed_teams"],360,"Resume audit covers the registered arm")
            write(stage/"preemption.json",runs)
            tables={p.name:sha(p) for p in sorted(stage.iterdir())}
            for p in stage.iterdir():p.replace(FORMAL/p.name)
        from review_report import publish_report
        from review_figures import FIGURE_STEMS
        artifacts=publish_report(FORMAL,REPORT,table_digests=tables)
        required={"review32_report_zh.tex","review32_report_zh.pdf","review32_evidence.zip"}
        required.update(stem+suffix for stem in FIGURE_STEMS for suffix in (".pdf",".tex",".csv"))
        check(required<=set(artifacts),"Formal report bundle missing")
        for name,digest in artifacts.items():same(sha(REPORT/name),digest,"Report digest")
        methods=analysis_sources()
        check(all("scripts/agensh_review32/"+m+".py" in methods for m in ("analysis","analysis_metrics","review_report","review_typeset")),
              "Statistics and typesetting sources must be attached")
        write(release,dict(complete=True,analysis_sources=methods,formal_pairs=360,formal_episodes=720,manifest_sha256=study.CONTROL_MANIFEST,
                          coverage_sha256=tables["coverage.json"],tables=tables,deliverables=artifacts,
                          baseline_freeze_sha256=study.CONTROL_FREEZE,review_freeze_sha256=sha(study.OUT/"freeze.json"),
                          protocol_sha256=sha(study.OUT/"protocol.json")))
        print(release,flush=True)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish",action="store_true");group.add_argument("--pilot",action="store_true")
    group.add_argument("--controls-smoke",type=int,metavar="N")
    cli.add_argument("--output",type=Path,help="Empty output directory for non-formal evidence")
    args=cli.parse_args()
    manifest=read(study.OUT/"manifest.json")
    if args.publish:
        check(args.output is None,"Formal publication uses the canonical destination")
        publish(manifest);return
    check(args.output is not None,"Supply a separate --output for pilot or smoke replay")
    out=args.output.resolve()
    check(not out.is_relative_to(FORMAL.resolve()) and not out.is_relative_to(REPORT.resolve()),"Reserved formal artifact location")
    if args.pilot:
        mode="pilot";arms=ARMS;cases=manifest["pilot_cases"];scope="pilot"
        check(all(len(selected(cases,a))==4 for a in arms),"Calibration replay awaits four completed teams per arm")
    else:
        check(args.controls_smoke>0,"Select at least one genuine control")
        mode="main";arms=(CONTROL,);scope="cooperative_smoke"
        available=selected(manifest["cases"],CONTROL)
        # Cover different real model compositions before taking more seeds of the same one.
        pools=defaultdict(list)
        for c in available:pools[tuple(c["models"])].append(c)
        cases=[items[i] for i in range(max(map(len,pools.values()),default=0)) for items in pools.values() if i<len(items)][:args.controls_smoke]
        same(len(cases),args.controls_smoke,"Available genuine controls")
    out.mkdir(exist_ok=True,parents=True)
    check(not any(out.iterdir()),"Preview directory must be empty")
    coverage=analyze(out,cases,arms,scope,MatchedRuntime(mode))
    print(json.dumps(coverage,ensure_ascii=False))


if __name__=="__main__":main()
