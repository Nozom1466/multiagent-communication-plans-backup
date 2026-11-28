"""Descriptive native-team results and a paired replication check against the historical Qwen cohort."""
from collections import defaultdict
import argparse
from serving_tables import ServingTables, check_marker
import csv
import json
import random
from pathlib import Path
from statistics import mean, median

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/agensh/native32"
TABLES=OUT/"cooperative_tables"


def read(path):
    return json.loads(path.read_bytes())


def save(name, records, destination=TABLES):
    rows=list(records)
    if not rows: return
    destination.mkdir(parents=True,exist_ok=True)
    with (destination/name).open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def attempt_records(folder, case, allocations):
    """Retain every physical launch, while identifying the single accepted scientific trace."""
    done=folder/"DONE.json"
    selected=read(done)["attempt"] if done.exists() else None
    for launch_path in sorted(folder.glob("attempt-*/launch.json")):
        dest=launch_path.parent
        launch=read(launch_path)
        execution=read(OUT/"logs"/launch["physical"]/"execution.json")
        if launch["caseSpec"]!=case or execution["tag"]!=launch["physical"]:
            raise ValueError("Attempt linkage mismatch")
        key=(str(launch["job"]),int(execution["restart_count"]))
        match=allocations.get(key,{})
        chosen=dest.name==selected
        complete_outcome=(dest/"outcome.json").exists()
        yield dict(case_id=case["id"],composition="+".join(case["models"]),world=case["world"],seed=case["seed"],
                   attempt=dest.name,host=execution["host"],slurm_job=key[0],slurm_restart=key[1],
                   allocation_state=match.get("state","unavailable"),accepted=int(chosen),
                   outcome_present=int(complete_outcome),
                   event_bytes=(dest/"events.jsonl").stat().st_size if (dest/"events.jsonl").exists() else 0)


def allocation_lookup():
    rows=read(OUT/"accounting.json")["allocations"]
    return {(r["physical"],int(r["restarts"])):r for r in rows}

def summary():
    aligned=read(OUT/"alignment/cooperative_verification.json")
    if aligned["cases"]!=360:raise ValueError("Need 360 approved native cooperative cases")
    with (OUT/"alignment/cooperative_alignment.csv").open(encoding="utf-8-sig") as f:
        refs={r["id"]:r for r in csv.DictReader(f)}
    data=[]; agent_rows=[]; attempts=[]; phases=defaultdict(list)
    allocations=allocation_lookup()
    cases=read(OUT/"manifest.json")["cases"]
    with ServingTables(TABLES,OUT) as serving:
        for case in cases:
            folder=OUT/"main"/case["id"]
            case_attempts=list(attempt_records(folder,case,allocations))
            if sum(r["accepted"] for r in case_attempts)!=1:
                raise ValueError(f"Ambiguous completed attempt for {case['id']}")
            attempts.extend(case_attempts)
            at=folder/read(folder/"DONE.json")["attempt"]
            audit=read(at/"audit.json")
            outcome=read(at/"outcome.json")
            shared=dict(case_id=case["id"],world=case["world"],seed=case["seed"],subset="+".join(case["models"]))
            agent_rows.extend(serving.case(at,"formal_selected"))
            own=audit["focus_first3"]
            ref=refs[case["id"]]
            current=dict(**shared,index_model=case["designated_model"],received=int(audit["received"]),recovered=int(audit["recovered"]),
                         strict=int(audit["strict"]),historic_recovered=int(ref["historic_recovered"]),
                         historic_strict=int(ref["historic_strict"]),index_received=int(audit["focus_received"]),
                         first_after_block=audit["focus_first"] or "",window=len(own),
                         card_only=int("update_card" in own and not {"direct_message","channel_post","board_note"}.intersection(own)),
                         decisions=audit["decisions"],elapsed=audit["elapsed"],peak=audit["peak"],terminal=outcome["terminal"])
            current["physical_attempts"]=len(case_attempts)
            current["earlier_incomplete_preempted_attempts"]=sum(
                not r["accepted"] and not r["outcome_present"] and r["allocation_state"]=="PREEMPTED" for r in case_attempts)
            data.append(current)
            for n in ("direct_message","channel_post","board_note","update_card"):
                current["first3_"+n]=sum(x==n for x in own)
            for k in ("A","C","E","settled","review","ready","delivery"): current["gate_"+k]=int(audit["gates"][k])
            phases[current["subset"]].append(current)
        model_tables(serving,TABLES)
    save("teams.csv",data);save("agents.csv",agent_rows);save("physical_attempts.csv",attempts)
    summary=[]
    for sub,records in phases.items():
        summary.append(dict(subset=sub,cases=len(records),**{k:sum(r[k] for r in records) for k in
            ("received","recovered","strict","index_received","card_only","first3_direct_message","first3_channel_post",
             "first3_board_note","first3_update_card","decisions")},
             empty_windows=sum(r["window"]==0 for r in records),mean_elapsed=mean(r["elapsed"] for r in records),
             median_peak=median(r["peak"] for r in records)))
    save("by_composition.csv",summary)
    qwen=phases["qwen"];assert len(qwen)==24
    rng=random.Random(112406)
    worlds=sorted({r["world"] for r in qwen});draws=[rng.choices(worlds,k=len(worlds)) for _ in range(10000)]
    comparisons=[]
    for metric in ("recovered","strict"):
        diffs={world:mean(r[metric]-r["historic_"+metric] for r in qwen if r["world"]==world) for world in worlds}
        dist=sorted(mean(diffs[w] for w in draw) for draw in draws)
        comparisons.append(dict(metric=metric,pairs=24,original=sum(r["historic_"+metric] for r in qwen),
              rerun=sum(r[metric] for r in qwen),only_original=sum(r[metric]<r["historic_"+metric] for r in qwen),
              only_rerun=sum(r[metric]>r["historic_"+metric] for r in qwen),rerun_minus_original=mean(diffs.values()),
              bootstrap_low=dist[249],bootstrap_high=dist[9749]))
    save("qwen_replication.csv",comparisons)

def model_tables(serving,destination):
    save("serving_by_model.csv",serving.aggregate(2),destination)
    save("serving_by_composition_model.csv",serving.aggregate(3),destination)
    serving.methodology()


def pilot_serving(destination,physical):
    agents=[]
    with ServingTables(destination,OUT) as serving:
        for folder in sorted((OUT/"pilot").iterdir()):
            if not folder.is_dir():
                continue
            for launch in sorted(folder.glob("attempt-*/launch.json")):
                source=read(launch)
                if physical and source["physical"]!=physical:
                    continue
                at=launch.parent
                if not (at/"events.jsonl").is_file() or (at/"events.jsonl").stat().st_size==0:
                    continue
                if (folder/"DONE.json").exists() and read(folder/"DONE.json")["attempt"]==at.name:
                    check_marker(folder,at)
                    scope="completed_pilot"
                elif (at/"outcome.json").exists():
                    # A completed but unselected attempt is not part of this check.
                    continue
                else:scope="incomplete_pilot_prefix"
                agents.extend(serving.case(at,scope))
        if not agents:
            raise ValueError("No matching calibration traces")
        model_tables(serving,destination)
    save("agents.csv",agents,destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-serving",action="store_true")
    parser.add_argument("--pilot-physical",help="A single physical calibration launch for prefix checks")
    parser.add_argument("--output",type=Path,help="Destination for the calibration-only tables")
    args=parser.parse_args()
    if args.pilot_serving:
        pilot_serving(args.output or OUT/"pilot_serving_behavior",args.pilot_physical)
    else:
        if args.output or args.pilot_physical:parser.error("Output/pilot selection requires --pilot-serving")
        from channel_outcomes import tabulate
        from composition_outcomes import execute as composition_outcomes
        from card_case import build as card_case
        from recovery_chain import build as recovery_chain
        from route_errors import write_summary as route_errors
        summary()
        route_errors(OUT/"analysis_native",TABLES,360)
        recovery_chain(OUT,TABLES)
        tabulate(historical=False)
        composition_outcomes(OUT,OUT/"composition_outcomes")
        card_case(OUT/"analysis_native",OUT,OUT/"card_case")
