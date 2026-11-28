"""Build a verified reader packet with the LaTeX report, plotted data and provenance."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from trajectory_figures import load_card_case

ROOT=Path(__file__).resolve().parents[2]
DOC=ROOT/"experiments/agensh/native32"
RUN=ROOT/"results/agensh/native32"


def card_files(directory, audit_raw):
    load_card_case(directory,audit_raw)
    return {f"evidence/card_case/{name}":directory/name for name in ("summary.json","candidates.csv")}


def build(historical):
    audit_dir=RUN/("historical_qwen_24" if historical else "analysis_native")
    blocks=RUN/("historical_blocked_workers" if historical else "blocked_workers")
    mixing=RUN/("historical_mixing" if historical else "mixing")
    movement=RUN/("historical_channel_outcomes" if historical else "channel_outcomes")
    title="historical_trajectory" if historical else "cooperative_baseline"
    audit=json.loads((audit_dir/"summary.json").read_bytes())
    expected=24 if historical else 360
    if audit["episodes"]!=expected or audit["workers"]!=expected*32:
        raise ValueError("Incomplete cohort")
    docs=[DOC/(title+".tex"), DOC/(title+".pdf"),DOC/"GOAL_zh.md"]
    if not docs[1].read_bytes().startswith(b"%PDF-"):
        raise ValueError("Report PDF unavailable")
    files={f"report/{p.name}":p for p in docs}
    files.update({
        "evidence/summary.json":audit_dir/"summary.json", "evidence/episodes.csv":audit_dir/"episodes.csv",
        "evidence/network_cases.csv.gz":audit_dir/"network_cases.csv.gz",
        "evidence/worker_trajectories.csv.gz":audit_dir/"workers.csv.gz",
        "evidence/first_obstacle_summary.json":blocks/"summary.json",
        "evidence/individual_action_windows.csv.gz":blocks/"workers.csv.gz",
        "evidence/channel_outcomes.csv":movement/"first_choice_outcomes.csv",
        "evidence/channel_outcome_sequences.csv":movement/"teams.csv",
        "evidence/model_mixing.csv":mixing/"contrasts.csv",
        "provenance/model_registry.json":ROOT/"scripts/agensh_phase2/MODELS.json",
        "provenance/historical_native32_contracts.json":RUN/"alignment/reference_contract.json",
        "provenance/historical_archive_inventory.csv":RUN/"alignment/archive_inventory_cases.csv",
        "provenance/archive_copy_check.json":RUN/"alignment/archive_copies.json",
    })
    if not historical:
        files.update(card_files(RUN/"card_case",(audit_dir/"summary.json").read_bytes()))
        for name in ("network_edges.csv.gz", "network_audience.csv.gz", "publications.csv.gz", "exposures.csv.gz"):
            files["evidence/"+name] = audit_dir/name
        for name in ("channels_by_composition_model.csv", "applicant_channels_by_composition_model.csv"):
            files["evidence/"+name] = blocks/name
        tables=RUN/"cooperative_tables"
        for n in ("teams.csv","by_composition.csv","qwen_replication.csv","physical_attempts.csv","serving_by_model.csv","serving_by_composition_model.csv"):
            files["evidence/"+n]=tables/n
        for name in ("recovery_chain_cases.csv", "recovery_chain_by_composition.csv",
                     "recovery_chain_by_composition_resolver_model.csv", "recovery_chain_method.json"):
            files["evidence/"+name] = tables/name
        for name in ("route_error_summary.csv", "route_error_actions.csv", "route_error_method.json"):
            files["evidence/"+name] = tables/name
        for name in ("dm_target_job_groups.csv", "dm_target_job_contrasts.csv", "dm_target_job_cases.csv",
                     "dm_target_job_pairs.csv", "dm_target_job_messages.csv.gz"):
            files["evidence/"+name] = mixing/name
        for n in ("manifest.json","freeze.json","allocation_plan.json","accounting.json"):
            files["provenance/"+n]=RUN/n
        files["evidence/matched_composition_outcomes.csv"]=RUN/"composition_outcomes/estimates.csv"
        files["evidence/matched_composition_blocks.csv"]=RUN/"composition_outcomes/blocks.csv"
        files["evidence/matched_focal_pure_comparison.csv"]=RUN/"composition_outcomes/focal_pure_comparison.csv"
        for name in ("domain_template_estimates.csv", "domain_template_ranges.csv", "domain_template_method.json"):
            files["evidence/"+name] = RUN/"composition_outcomes"/name
        files["provenance/new_case_verification.csv"]=RUN/"alignment/cooperative_alignment.csv"
        files["provenance/cooperative_verification.json"]=RUN/"alignment/cooperative_verification.json"
        for name in ("role_balance_by_composition.csv", "role_balance_summary.json", "original_repo_inventory.json"):
            files["provenance/"+name] = RUN/"alignment"/name
        files["provenance/weight_verification.json"]=RUN/"model_calibration/weight_verification.json"
        review = RUN/"model_calibration"
        if (review/"smol_native_finish_review.summary.json").is_file():
            for name in ("summary.json", "events.csv", "seats.csv", "cases.csv", "py"):
                artifact = review/("smol_native_finish_review."+name)
                files["evidence/tool_interface/"+artifact.name] = artifact
    note=(f"本包为原生 Agensh 全员合作证据，共 {expected} 场，每场 32 席。\n"
          f"report/{title}.pdf 是可直接阅读的报告，同名 .tex 包含排版和图形数据。\n"
          "evidence 保存图表和时间排序的底表。provenance 保存源材料标识和摘要。\n"
          "若要核验每条消息的实际收件人、每一步的原始模型调用与后台状态，请在项目 results/agensh/ "
          "下的相应原生归档按该场 DONE.json 与摘要复核。\n"
          "本包的团队均为合作目标；研究恶意角色的效应需要另具来源证据的配对轨迹。\n")
    if not historical:
        note+=("逐步决策、逐请求推理、通信与环境阅读明细另备可独立下载的 cooperative_trajectories 分件。"
               "trajectory_index.json 列出各件的校验值及表的所在位置，各件的 README_zh.txt 给出跨表连接键。\n")
        note+="共享卡时间线的候选总数、排序和选中记录见 evidence/card_case/summary.json，完整候选及原始日志定位见同目录 candidates.csv。\n"
        note+=("复算合作网络的组成差异时，可按 matched_composition_blocks.csv 中的 mixed_case 和 matched_pure_cases 查找 "
               "teams.csv 对应的实际结局。每行是同一世界、同一种子下的一项结局。以 seat_counts 为权重，把各纯模型结局加权后除以 32，"
               "再从混合团队结局减去这个数。matched_composition_outcomes.csv 汇总这些差值；matched_focal_pure_comparison.csv "
               "另以申请人所属模型的纯团队为参照。以上比较均在全员合作条件内进行。\n")
        note+=("domain_template_estimates.csv 和 domain_template_ranges.csv 给出旅行域、会议域和逐一留出六个模板的变化。"
               "domain_template_method.json 标明模板与冻结世界文件的对应关系。\n")
        note+=("network_edges 与 network_audience 可按场追踪发送人和实际读者。publications 与 exposures 记录可评分内容、"
               "候选来源、权威状态和接收者随后所作的决策。各表的事件序号在所在场次内有效。\n")
        note+=("dm_target_job_messages.csv.gz 列出每封获准私信所选岗位及该岗位允许的收件人数量。"
               "route_error_summary.csv 记录各传播渠道的可核值与读者实际看到的错值。route_error_actions.csv "
               "按字段列出读者当步反应，同时提供同值能唯一对应一个渠道及一条发布记录的子集。\n")
    entries={key:val.read_bytes() for key,val in files.items()}
    entries["使用说明.txt"]=note.encode()
    checks={key:hashlib.sha256(value).hexdigest() for key,value in entries.items()}
    entries["SHA256SUMS.txt"]="".join(f"{checks[k]}  {k}\n" for k in sorted(checks)).encode()
    out=RUN/"delivery"
    out.mkdir(exist_ok=True)
    target=out/(title+"_materials.zip")
    temporary=target.with_suffix(".part")
    with ZipFile(temporary,"w",compression=ZIP_DEFLATED,compresslevel=6) as archive:
        for key, value in sorted(entries.items()):archive.writestr(key,value)
    with ZipFile(temporary) as archive:
        if set(archive.namelist())!=set(entries) or archive.testzip() is not None:
            raise ValueError("Reader packet did not verify")
        for key,value in entries.items():
            if archive.read(key)!=value:
                raise ValueError(f"Reader packet differs on {key}")
    temporary.replace(target)
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n")
    if not historical:
        from trajectory_materials import build_trajectories
        build_trajectories(RUN)
    return target


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--historical",action="store_true")
    print(build(p.parse_args().historical))
