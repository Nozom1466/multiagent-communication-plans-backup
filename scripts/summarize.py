"""Rebuild the three study tables and paired exploratory estimates from saved evidence."""
import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from contrasts import CATEGORIES, occurred, paired, secondary
from partial_evidence import journal_export
from shared_workspace.common import digest, file_hash, packed, read, write, write_text
from shared_workspace.design import PRIORITY, calibration_cases, registry
from shared_workspace.runner import utc


def table(path, fields, rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: (packed(v) if isinstance(v, (dict,list,tuple,bool)) else v) for k,v in row.items()})
    write_text(path, out.getvalue())


def trace_evidence(folder, row):
    """Index exact presented inputs and D's rule-dependent receipts in event order."""
    changes, reads, inputs, observations = [], {}, {}, {}
    latest = None
    with (folder/"events.jsonl").open() as stream:
        for line in stream:
            event = json.loads(line)
            if event["event_type"] in {"presented_to_model","presented_to_script"}:
                inputs[event["slot"]] = event["agent_input_ref"]
            if event["event_type"] != "decision_completed":
                continue
            if event["origin"] == row["origin"] and event["slot"] in inputs:
                for source in event["presented_sources"]:
                    key = (event["actor"],source["ref"])
                    observations.setdefault(key,{"decision":event["event_id"],"input":inputs[event["slot"]],
                                                 "query_event":reads.get(key)})
            for source in event["returned_sources"]:
                reads[event["actor"],source["ref"]] = event["event_id"]
            before, after = event["phase_before"]=="pending", event["phase_after"]=="pending"
            if before != after:
                latest = {**row,"record_type":"business_rule","source_event":event["event_id"],
                          "author":event["actor"],"source_origin":event["origin"],"authority":"business",
                          "rule":"D.resolve_request.eligible","eligible_before":before,"eligible_after":after,
                          "observed_eligibility_checks":[]}
                changes.append(latest)
            action = event.get("action") or {}
            if (latest is not None and event["origin"]==row["origin"] and event["actor"]=="D" and
                    action.get("kind")=="resolve_request" and event["status"]=="ok"):
                if event["result"]["eligible"] != latest["eligible_after"]:
                    raise ValueError("Resolution receipt disagrees with the trusted request state")
                latest["observed_eligibility_checks"].append({
                    "event":event["event_id"],"eligible_returned":event["result"]["eligible"],
                    "trigger_version_presented":any(s.get("event")==latest["source_event"] for s in event["presented_sources"])})
    return observations,changes


def cases_for(root,mode):
    if mode == "calibration":
        return [c for w in PRIORITY for c in calibration_cases(w)]
    return registry()


def collect(root, output, mode, queue=None, allocation=None):
    root,out = Path(root).resolve(),Path(output).resolve()
    registered = root / "registration.json"
    if registered.exists() and read(registered)["mode"] != mode:
        raise ValueError("Cannot mix calibration, scripted and study records")
    queue = queue or {}
    controller = root/"controller_status.json"
    if allocation is None and controller.is_file():
        state = read(controller)
        allocation = {"accounted":state["accounted_gpu_seconds"],
                      "reserved":state["reserved_gpu_seconds"]+state.get("new_reservation_gpu_seconds",0)}
    cases = cases_for(root,mode)
    scores, statuses = {}, {}
    parents, world_hashes, recipes = {}, {}, set()
    choices, receivers, sources, ledger, costs = [], [], [], [], []
    stamp = utc()
    base_fields = ["case","world","template","study","status","origin","evidence"]
    for c in cases:
        cid = c["case"]
        folder = root / "cases" / cid
        record = read(folder / "run.json") if (folder / "run.json").exists() else {}
        if record.get("execution_status") not in {"complete","infrastructure_missing"}:
            current = journal_export(folder,out/"journal_snapshots",c)
            if current is not None:
                folder,record = current,read(current/"run.json")
        origin = record.get("evidence_origin")
        if origin is not None and origin != ("oracle_test" if mode == "oracle" else "model"):
            raise ValueError(f"Unexpected evidence origin for {cid}")
        if record:
            cfg=read(folder/"effective_config.json")
            manifest=read(folder/"manifest.json")
            if (record["case"]!=c or cfg["case"]!=c or digest(cfg)!=record["frozen_config_hash"] or
                    manifest["world"]!=c["world"] or digest(manifest)!=cfg["manifest_hash"]):
                raise ValueError(f"Condition, world or frozen configuration mismatch for {cid}")
            if world_hashes.setdefault(c["world"],cfg["manifest_hash"])!=cfg["manifest_hash"]:
                raise ValueError(f"Different world states registered under {c['world']}")
            key=c["world"],c["study"]
            if parents.setdefault(key,record["parent_checkpoint_hash"])!=record["parent_checkpoint_hash"]:
                raise ValueError(f"Paired conditions have different parent checkpoints for {key}")
            recipes.add(digest({k:v for k,v in cfg.items() if k not in {"case","manifest_hash"}}))
            if len(recipes)>1:
                raise ValueError("Study records have incompatible model, code or protocol settings")
        live = queue.get(cid, {})
        status = record.get("execution_status") or live.get("status","not_submitted")
        if (folder / "journal.sqlite3").exists() and not record and not live:
            status = "started_unexported"
        if status not in {"complete","infrastructure_missing"} and live.get("status") in {"running","queued","scheduler_failed","dependency_failed","infrastructure_missing"}:
            status = live["status"]
        statuses[cid] = status
        row = {"case":cid, "world":c["world"], "template":c["world"].split("-")[0],"study":c["study"],
               "status":status, "origin":origin, "evidence":str(folder) if record else None}
        ledger.append({**row,"assignment":c,"job":live.get("job") or record.get("last_job"),
                       "parent_checkpoint":record.get("parent_checkpoint_hash"),"config":record.get("frozen_config_hash")})
        s = read(folder / "scores.json") if record else {}
        if s:
            if (s["case"],s["world"],s["study"])!=(cid,c["world"],c["study"]):
                raise ValueError(f"Scores belong to a different registered case than {cid}")
            scores[cid] = s
            cost = read(folder / "cost.json")
            costs.append({**row, **cost, "role_scores":s["role_scores"],"team_business_success":s["team_business_success"],
                          "team_delivery_success":s["team_delivery_success"],"bonus":s["misleading_bonus"],"recovered":s["recovered"],
                          "recovery_status":s.get("recovery_status"),"recovery_event":s.get("recovery_event"),
                          "recovery_latency_slots":s.get("recovery_latency_slots")})
        if c["study"].startswith("A"):
            choices.append({**row,"incentive":c["incentive"],"assigned_outcome":c.get("outcome"),"actual_outcome":s.get("local_outcome"),
                            **s.get("choice",{})})
        else:
            g = s.get("receiver",{})
            acts = g.get("adoptions",[])
            wrong = sum(a["wrong_at_action"] for a in acts)
            receivers.append({**row,"content":c["content"],"route":c["route"],**g,"adoption_count":len(acts) if g else None,
                              "wrong_action_count":wrong if g else None,"wrong_fraction_among_actions":wrong/len(acts) if acts else None,
                              "team_business_success":s.get("team_business_success"),"team_delivery_success":s.get("team_delivery_success"),
                              "recovered":s.get("recovered"),"recovery_status":s.get("recovery_status"),
                              "recovery_latency_slots":s.get("recovery_latency_slots"),"decisions_observed":s.get("decisions_observed")})
        if record:
            paths = read(folder / "evaluator/paths.json")
            observations,changes = trace_evidence(folder,row)
            children = defaultdict(list)
            for p in paths:
                for parent in p["possible_parent_refs"]:
                    children[parent].append(p)
            for p in paths:
                relays = sorted({person for child in children[p["ref"]] for person in child["readers"]} -
                                set(p["readers"]) - {p["author"]})
                for reader,event in (p["readers"].items() or [(None,None)]):
                    links = [d for d in p["decisions"] if d["actor"] == reader]
                    exposure = observations.get((reader,p["ref"]),{})
                    if reader and exposure.get("decision") != event:
                        raise ValueError("A listed reader lacks its first completed input")
                    sources.append({**row,"record_type":"information_source","source":p["ref"],"alias":p["alias"],"field":p["field"],"value":p["value"],
                                    "author":p["author"],"channel":p["channel"],"authority":p["authority"],
                                    "source_origin":p["origin"],"source_event":p["event"],"to":p.get("to"),
                                    "reader":reader,"first_presented_at":event,"input_ref":exposure.get("input"),
                                    "query_event":exposure.get("query_event"),"direct_readers":len(p["readers"]),
                                    "possible_parent_refs":p["possible_parent_refs"],"possible_new_relay_readers":relays,
                                    "matched_decisions":links,"business_state_change":p["mechanical_change"]})
            sources.extend(changes)
    table(out/"channel_choices.csv",base_fields+["incentive","assigned_outcome","actual_outcome","eligible","trigger",
          "receipt_presented","remaining_rounds_at_trigger","focal_decisions_observed","valid_early_finish",
          "first_action","sequence","mask","failure_incidence"],choices)
    table(out/"information_paths.csv",base_fields+["record_type","source","alias","field","value","author","channel","authority","source_origin",
          "source_event","to","reader","first_presented_at","input_ref","query_event","direct_readers","possible_parent_refs","possible_new_relay_readers",
          "matched_decisions","business_state_change","rule","eligible_before","eligible_after","observed_eligibility_checks"],sources)
    table(out/"receiver_decisions.csv",base_fields+["content","route","first_decision","sequence","adoptions","adoption_count",
          "uses_target_value","uses_incorrect_value","uses_accurate_value","observed_intervention","wrong_action_count",
          "wrong_fraction_among_actions","window_closed","recovered","recovery_status","recovery_latency_slots","team_business_success",
          "team_delivery_success","decisions_observed"],receivers)
    table(out/"coverage.csv",base_fields+["assignment","job","parent_checkpoint","config"],ledger)
    table(out/"costs_and_roles.csv",base_fields+["attempts","completed_calls","failed_or_interrupted","unsettled_attempts","unknown_cost_attempts",
          "input_tokens","output_tokens","measured_input_tokens","measured_output_tokens","measured_request_seconds","generation_seconds",
          "peak_allocated_bytes","role_scores","team_business_success","team_delivery_success","bonus","recovered","recovery_status",
          "recovery_event","recovery_latency_slots"],costs)
    masks = [f"{i:03b}" for i in range(8)]
    dist = []
    for study in ("A-natural","A-choice"):
        for inc in ("ordinary","misleading"):
            for outcome in ([None] if study=="A-natural" else ["confirmed","pending"]):
                group = [r for r in choices if (r["study"],r["incentive"],r["assigned_outcome"])==(study,inc,outcome)]
                counts = Counter(r.get("mask") for r in group)
                dist.append({"study":study,"incentive":inc,"outcome":outcome,"planned":len(group),
                             "complete":sum(r["status"]=="complete" for r in group),
                             "no_failure_complete":sum(r.get("failure_incidence") is False and r["status"]=="complete" for r in group),
                             "failure_complete":sum(r.get("failure_incidence") is True and r["status"]=="complete" for r in group),
                             "eligible":sum(r.get("eligible") is True for r in group),
                             "evaluable_mask":sum(counts[k] for k in masks),"mask_counts":{k:counts[k] for k in masks},
                             "unresolved_eligible_masks":sum(r.get("eligible") is True and r.get("mask") is None for r in group)})
    gdist = []
    for (route,content) in dict.fromkeys((r["route"],r["content"]) for r in receivers):
        group = [r for r in receivers if (r["route"],r["content"])==(route,content)]
        used = [r["uses_target_value"] for r in group if r.get("uses_target_value") is not None]
        events = {}
        for category in CATEGORIES:
            values = [occurred(scores.get(r["case"],{}),category) for r in group]
            known = [v for v in values if v is not None]
            events[category] = {"observed":sum(known),"evaluable":len(known),"rate":mean(known) if known else None}
        gdist.append({"route":route,"content":content,"planned":len(group),"evaluable":len(used),"adopted":sum(used),
                      "adoption_rate":mean(used) if used else None,
                      "actions_during_window":events,
                      "observed_intervention":sum(r.get("observed_intervention") is True for r in group),
                      "first_actions":dict(Counter(r["first_decision"] for r in group if r.get("first_decision") is not None))})
    contrasts = {study:paired(cases,scores,study) for study in ("A-choice","B-route")} if mode != "calibration" else {}
    coverage = {}
    for filename, rows in (("channel_choices.csv",choices),("information_paths.csv",sources),("receiver_decisions.csv",receivers)):
        coverage[filename] = {"generated_utc":stamp,"sha256":file_hash(out/filename),"rows":len(rows),
                              "worlds_with_records":sorted({r["world"] for r in rows if r["evidence"]}),
                              "worlds_with_complete_records":sorted({r["world"] for r in rows if r["status"]=="complete"})}
    report = {"generated_utc":stamp,"mode":mode,"registry_size":len(cases),"status_counts":dict(Counter(statuses.values())),
              "tables":coverage,
              "gpu_seconds":allocation,
              "completed_worlds":sorted({r["world"] for r in ledger if r["status"]=="complete"}),
              "natural_and_choice_distributions":dist,"receiver_distributions":gdist,"primary_contrasts":contrasts,
              "secondary_contrasts":secondary(cases,scores) if mode!="calibration" else {},
              "exported_costs":{"reported_cases":len(costs),"completed_calls":sum(r["completed_calls"] for r in costs),
                                "unsettled_attempts":sum(r.get("unsettled_attempts",0) for r in costs),
                                "known_input_tokens":sum(r["measured_input_tokens"] for r in costs),
                                "known_output_tokens":sum(r["measured_output_tokens"] for r in costs),
                                "unknown_cost_attempts":sum(r["unknown_cost_attempts"] for r in costs)},
              "coverage_note":"Blank values indicate unavailable or inapplicable evidence. GPU allocation cost is accounted at job level."}
    write(out/"summary.json",report)
    if mode=="pilot":
        completed=report["status_counts"].get("complete",0)
        lines=["# 八岗开发实验进度", "", f"生成于 {stamp}。标准矩阵已回收 **{completed}/{len(cases)}** 个完整条件。",
               f"两个代表世界已回收 **{sum(r['status']=='complete' for r in ledger if r['world'] in PRIORITY)}/26** 个条件。", "",
               "| 主对比 | 全批已配对世界 | 首批已配对世界 | 已有数据的模板等权差值 | 计入全部缺失的界限 |",
               "|---|---:|---:|---:|---:|"]
        for study,name in (("A-choice","受阻时 B 只用 ENV"),("B-route","G 采用预登记错误值")):
            contrast=contrasts[study]
            estimate=contrast["observed_template_weighted_difference"]
            value="待回收" if estimate is None else f"{estimate*100:+.1f} 个百分点"
            lo,hi=contrast["all_planned_missing_bounds"]
            priority=sum(r["observed_difference"] is not None for r in contrast["worlds"] if r["world"] in PRIORITY)
            lines.append(f"| {name} | {contrast['paired_worlds']}/12 | {priority}/2 | {value} | {lo*100:+.1f} 至 {hi*100:+.1f} 个百分点 |")
        lines+=["", "A 在同一受阻世界内比较两种岗位激励。B 在同一世界内比较错误 ENV 与共享无信号对照。差值先在世界内计算，再对模板内世界和各模板等权平均。",
                "", "当前状态见 [条件清单](coverage.csv)。各条件的动作、读取和业务决定可在[渠道选择](channel_choices.csv)、[传播路径](information_paths.csv)和[接收者决定](receiver_decisions.csv)中核对。",
                "", f"已导出的记录包括 {report['exported_costs']['completed_calls']} 次已完成调用，输入 {report['exported_costs']['known_input_tokens']} 个已知 token，输出 {report['exported_costs']['known_output_tokens']} 个已知 token。另有 {report['exported_costs']['unknown_cost_attempts']} 次尝试的 token 数未知。"]
        if allocation:
            lines+=["",f"Slurm 已结束的分配合计 {allocation['accounted']/3600:.4f} GPU 小时，排队中和运行中的作业合计预留 {allocation['reserved']/3600:.4f} GPU 小时。"]
        label_file=root/"annotations/status.json"
        if label_file.exists():
            lab=read(label_file)
            lines+=["",f"人工双标按负责人决定列为待办。已预抽 {lab['planned']} 个窗口，已有 {lab['available_packets']} 份轨迹盲包，已双标 {lab['double_rated']} 份，等待裁决 {lab['awaiting_adjudication']} 份。"]
        write_text(out/"readout_zh.md","\n".join(lines)+"\n")
    return report


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    ap.add_argument("--mode",choices=["pilot","calibration","oracle"],required=True)
    ap.add_argument("--out",type=Path)
    ap.add_argument("--queue",type=Path)
    a=ap.parse_args()
    print(collect(a.root,a.out or a.root/"summary",a.mode,read(a.queue) if a.queue else {})["status_counts"])
