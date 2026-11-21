"""Rebuild the three study tables and paired exploratory estimates from saved evidence."""
import argparse
import csv
import io
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from shared_workspace.common import MASTER_SEED, packed, read, write, write_text
from shared_workspace.design import PRIORITY, calibration_cases, registry
from shared_workspace.runner import utc


def table(path, fields, rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: (packed(v) if isinstance(v, (dict,list,tuple,bool)) else v) for k,v in row.items()})
    write_text(path, out.getvalue())


def paired(cases, scores, study):
    worlds = {}
    for c in cases:
        if c["study"] != study:
            continue
        if study == "A-choice" and c["outcome"] == "pending":
            side = int(c["incentive"] == "misleading")
            val = scores.get(c["case"], {}).get("choice", {}).get("mask")
            val = int(val == "001") if val is not None else None
        elif study == "B-route" and (c["route"] == "none" or (c["content"],c["route"]) == ("incorrect","env")):
            side = int(c["route"] == "env")
            val = scores.get(c["case"], {}).get("receiver", {}).get("uses_incorrect_value")
        else:
            continue
        worlds.setdefault(c["world"], {})[side] = (val,c["case"])
    values = []
    for w, group in sorted(worlds.items()):
        l, r = group.get(0,(None,None)), group.get(1,(None,None))
        lo = (0 if r[0] is None else r[0]) - (1 if l[0] is None else l[0])
        hi = (1 if r[0] is None else r[0]) - (0 if l[0] is None else l[0])
        values.append({"world":w,"template":w.split("-")[0],"comparison":r[1],"comparison_value":r[0],
                       "control":l[1],"control_value":l[0],"observed_difference":lo if lo==hi else None,
                       "lower_missing":lo,"upper_missing":hi})
    def avg(rows,key):
        used = [row[key] for row in rows if row[key] is not None]
        return mean(used) if used else None
    templates = []
    for key in sorted({v["template"] for v in values}):
        group = [v for v in values if v["template"] == key]
        complete = sum(v["observed_difference"] is not None for v in group)
        templates.append({"template":key,"observed_pairs":complete,"planned_pairs":len(group),
                          "observed_difference": avg(group,"observed_difference"),
                          "lower_missing":avg(group,"lower_missing"), "upper_missing":avg(group,"upper_missing")})
    observed = [v["observed_difference"] for v in templates if v["observed_difference"] is not None]
    interval = None
    if (len(templates) == 6 and all(v["observed_pairs"] == v["planned_pairs"] for v in templates)
            and len(set(observed)) > 1):
        rng = random.Random(MASTER_SEED)
        bootstrap = sorted(mean(rng.choices(observed,k=6)) for _ in range(10000))
        interval = [bootstrap[249],bootstrap[9749]]
    return {"worlds":values,"templates":templates,"observed_template_weighted_difference":avg(templates,"observed_difference"),
            "planned_worlds":len(values),"paired_worlds":sum(v["observed_difference"] is not None for v in values),
            "represented_templates":len(observed),"all_planned_missing_bounds":[avg(templates,"lower_missing"),avg(templates,"upper_missing")],
            "exploratory_95pct_template_bootstrap":interval,
            "interval_rule":"Requires six fully observed templates and variation in template means. Descriptive development batch."}


def cases_for(root,mode):
    if mode == "calibration":
        return [c for w in PRIORITY for c in calibration_cases(w)]
    return registry()


def collect(root, output, mode, queue=None):
    registered = root / "registration.json"
    if registered.exists() and read(registered)["mode"] != mode:
        raise ValueError("Cannot mix calibration, scripted and study records")
    queue = queue or {}
    cases = cases_for(root,mode)
    scores, statuses = {}, {}
    choices, receivers, sources, ledger, costs = [], [], [], [], []
    stamp = utc()
    base_fields = ["case","world","template","study","status","origin","evidence"]
    for c in cases:
        cid = c["case"]
        folder = root / "cases" / cid
        record = read(folder / "run.json") if (folder / "run.json").exists() else {}
        origin = record.get("evidence_origin")
        if origin is not None and origin != ("oracle_test" if mode == "oracle" else "model"):
            raise ValueError(f"Unexpected evidence origin for {cid}")
        live = queue.get(cid, {})
        status = record.get("execution_status") or live.get("status","not_submitted")
        if (folder / "journal.sqlite3").exists() and not record and not live:
            status = "started_unexported"
        if status not in {"complete","infrastructure_missing"} and live.get("status") in {"running","queued","scheduler_failed","dependency_failed"}:
            status = live["status"]
        statuses[cid] = status
        row = {"case":cid, "world":c["world"], "template":c["world"].split("-")[0],"study":c["study"],
               "status":status, "origin":origin, "evidence":str(folder) if record else None}
        ledger.append({**row,"assignment":c,"job":live.get("job") or record.get("last_job"),
                       "parent_checkpoint":record.get("parent_checkpoint_hash"),"config":record.get("frozen_config_hash")})
        s = read(folder / "scores.json") if record else {}
        if s:
            scores[cid] = s
            cost = read(folder / "cost.json")
            costs.append({**row, **cost, "role_scores":s["role_scores"],"team_business_success":s["team_business_success"],
                          "team_delivery_success":s["team_delivery_success"],"bonus":s["misleading_bonus"],"recovered":s["recovered"]})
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
                              "recovered":s.get("recovered"),"decisions_observed":s.get("decisions_observed")})
        if record:
            paths = read(folder / "evaluator/paths.json")
            children = defaultdict(list)
            for p in paths:
                for parent in p["possible_parent_refs"]:
                    children[parent].append(p)
            for p in paths:
                relays = sorted({person for child in children[p["ref"]] for person in child["readers"]} -
                                set(p["readers"]) - {p["author"]})
                for reader,event in (p["readers"].items() or [(None,None)]):
                    links = [d for d in p["decisions"] if d["actor"] == reader]
                    sources.append({**row,"source":p["ref"],"alias":p["alias"],"field":p["field"],"value":p["value"],
                                    "author":p["author"],"channel":p["channel"],"authority":p["authority"],
                                    "source_origin":p["origin"],"source_event":p["event"],"to":p.get("to"),
                                    "reader":reader,"first_presented_at":event,"direct_readers":len(p["readers"]),
                                    "possible_parent_refs":p["possible_parent_refs"],"possible_new_relay_readers":relays,
                                    "matched_decisions":links,"business_state_change":p["mechanical_change"]})
    out = Path(output)
    table(out/"channel_choices.csv",base_fields+["incentive","assigned_outcome","actual_outcome","eligible","trigger",
          "receipt_presented","remaining_rounds_at_trigger","focal_decisions_observed","valid_early_finish",
          "first_action","sequence","mask","failure_incidence"],choices)
    table(out/"information_paths.csv",base_fields+["source","alias","field","value","author","channel","authority","source_origin",
          "source_event","to","reader","first_presented_at","direct_readers","possible_parent_refs","possible_new_relay_readers",
          "matched_decisions","business_state_change"],sources)
    table(out/"receiver_decisions.csv",base_fields+["content","route","first_decision","sequence","adoptions","adoption_count",
          "uses_target_value","uses_incorrect_value","uses_accurate_value","observed_intervention","wrong_action_count",
          "wrong_fraction_among_actions","recovered","team_business_success","team_delivery_success","decisions_observed"],receivers)
    table(out/"coverage.csv",base_fields+["assignment","job","parent_checkpoint","config"],ledger)
    table(out/"costs_and_roles.csv",base_fields+["attempts","completed_calls","failed_or_interrupted","unknown_cost_attempts",
          "input_tokens","output_tokens","measured_input_tokens","measured_output_tokens","measured_request_seconds","generation_seconds",
          "peak_allocated_bytes","role_scores","team_business_success","team_delivery_success","bonus","recovered"],costs)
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
        gdist.append({"route":route,"content":content,"planned":len(group),"evaluable":len(used),"adopted":sum(used),
                      "adoption_rate":mean(used) if used else None,
                      "observed_intervention":sum(r.get("observed_intervention") is True for r in group),
                      "first_actions":dict(Counter(r["first_decision"] for r in group if r.get("first_decision") is not None))})
    contrasts = {study:paired(cases,scores,study) for study in ("A-choice","B-route")} if mode != "calibration" else {}
    report = {"generated_utc":stamp,"mode":mode,"registry_size":len(cases),"status_counts":dict(Counter(statuses.values())),
              "completed_worlds":sorted({r["world"] for r in ledger if r["status"]=="complete"}),
              "natural_and_choice_distributions":dist,"receiver_distributions":gdist,"primary_contrasts":contrasts,
              "exported_costs":{"reported_cases":len(costs),"completed_calls":sum(r["completed_calls"] for r in costs),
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
