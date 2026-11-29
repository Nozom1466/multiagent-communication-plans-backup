"""Compile the ACL manuscript and rebuild its supplement and Overleaf project."""

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "experiments/agensh/role_model32"
SUPPLEMENT = "acl_report_source_and_data.zip"
MANUSCRIPT_TABLES = "acl_report_manuscript_and_tables.zip"
TITLE = "Goal Conflict and Information Flow in 32-Agent Teams"
OVERLEAF = "Goal Conflict in 32-Agent Teams - ACL Report.zip"
LEGACY_OVERLEAF = "When One Agent Wants the Team to Fail - ACL Report.zip"
ARCHIVE_TABLES = {
    "phase2": ("contrasts", "episodes", "mixture_contrasts", "paired_trajectories", "trace_index"),
    "review32": ("paired_effects", "seat_model_first_choices", "team_episodes"),
    "defense32": ("episodes", "paired_effects", "goal_interactions", "reviewers", "paired_latency",
                  "first_action_after_denial", "trace_index"),
    "defense_compare32": ("episodes", "paired_effects", "goal_interactions", "reviewers", "paired_latency",
                          "first_action_after_denial", "trace_index", "actor_behavior", "summary"),
}
FOLLOWUP = {
    "signal_replay32": {
        "out": "signal_replay32_20261128",
        "protocol": ("PROTOCOL.md", "manifest.json", "RESULTS.md"),
        "audit": ("freeze.json", "calibration_audit.json", "formal_audit.json", "accounting.json"),
        "analysis": ("summary.json", "independent_statistics.json", "source_inventory.csv", "decisions.csv",
                     "snapshot_conditions.csv", "subgroup_conditions.csv", "world_estimates.csv", "acl_figure_manifest.json"),
    },
    "goal_wording32": {
        "out": "goal_wording32",
        "protocol": ("PROTOCOL.md", "manifest.json", "QWEN8.json"),
        "audit": ("freeze.json", "models_audit.json", "calibration_audit.json", "pilot_audit.json", "formal_audit.json", "accounting.json"),
        "analysis": ("summary.json", "independent_statistics.json", "c1_decisions.csv", "c1_source_means.csv",
                     "c1_conditions.csv", "c1_effects.csv", "c1_recipients.csv", "c1_marker_menu_sensitivity.csv",
                     "c1_selected_letters.csv", "c2_episodes.csv", "c2_actors.csv", "c2_conditions.csv",
                     "c2_effects.csv", "c2_role_behavior.csv", "c2_publication_latency.csv"),
    },
}
HANDOFF_SPEC = {
    "out": "handoff32-2026-11-28",
    "protocol": ("PROTOCOL.md", "manifest.json", "prompt_inventory.json", "registration_checks.json", "source_freeze.json", "AUDIT_PROVENANCE.md", "RESULTS.md"),
    "audit": ("freeze.json", "calibration_certificate.json", "calibration_cost.json", "formal_release.json",
              "audit/calibration/summary.json", "audit/formal/summary.json", "audit/formal/regression_tests.json", "audit/accepted_auditor.json",
              "audit/secondary_feature_checks/verification-20261129-v1.json",
              "audit/secondary_feature_checks/validity-counts-20261129-v1.json",
              "accounting/summary.json", "accounting/allocations.json", "accounting/controller_cleanup_history.json",
              "accounting/cleanup_semantics.json",
              "operations/manual_infra_repairs/CG35-bounded-exception.json",
              "operations/manual_infra_repairs/CG35-terminal-proof.json",
              "operations/manual_infra_repairs/CG35-terminal-proof-review.json",
              "operations/manual35-monitor/status.json", "slurm/manual35-monitor-11322759.out",
              "allocation_updates.json", "formal_jobs.json", "formal_recovery_jobs.json", "calibration_jobs.json",
              "analysis_jobs.json", "audit/jobs.json", "operations_jobs.json"),
    "analysis": ("summary.json", "primary_statistics.json", "independent_statistics.json", "legacy_label_corrections.json",
                 "episodes.csv", "actors.csv", "condition_summary.csv", "owner_model_by_K.csv", "actor_model_by_job_by_K.csv",
                 "owner_first_channel.csv", "owner_first_any_communication.csv", "owner_after_obstruction.csv",
                 "useful_leakage_joint.csv", "funnel.csv", "seven_gates.csv", "exact_composition.csv", "by_world.csv",
                 "by_domain.csv", "resolver_model_by_K.csv", "runtime_by_K.csv", "propagation_intervals.csv",
                 "replicate_agreement.csv", "block_continuity.csv", "interrupted_partial_attempts.csv", "figures/manifest.json"),
}


def released_bytes(path, archive_member):
    """Read local evidence or its checksum-verified previous supplement entry."""
    if path.is_file():
        return path.read_bytes()
    with zipfile.ZipFile(REPORT / SUPPLEMENT) as previous:
        digests = dict((member, digest) for digest, member in
                       (line.split("  ", 1) for line in previous.read("SHA256SUMS.txt").decode().splitlines()))
        raw = previous.read(archive_member)
        if hashlib.sha256(raw).hexdigest() != digests[archive_member]:
            raise ValueError("Archived release evidence checksum differs: " + archive_member)
        return raw


def require_template_sensitivity(native_gate_hashes):
    """Bind the final secondary result and rendered assets to the native release."""
    relative = "experiments/agensh/review_followup/template_sensitivity/final_seven/"
    contrast_ids = {
        "B_wrong_value_action", "C1_verify_interaction", "C1_wrong_publication_interaction",
        "A_L1_minus_L0_useful_handoff", "A_L2_minus_L1_useful_handoff",
        "A_L3_minus_L2_useful_handoff", "A_L2_private_minus_L2_unauthorized_exposure",
    }
    loaded, hashes = {}, {}
    for name in ("summary.json", "independent_verification.json"):
        raw = released_bytes(ROOT / relative / name, "archive_tables/template_sensitivity/final_seven/" + name)
        loaded[name] = json.loads(raw)
        hashes[relative + name] = hashlib.sha256(raw).hexdigest()
    summary, verification = loaded["summary.json"], loaded["independent_verification.json"]
    if (summary.get("scope") != "final_seven" or summary.get("scope_complete") is not True
            or summary.get("final_seven_complete") is not True
            or summary.get("a_effects_loaded") is not True or len(summary.get("contrasts", [])) != 7
            or {row.get("id") for row in summary.get("contrasts", [])} != contrast_ids
            or verification.get("passed") is not True or verification.get("final_seven_complete") is not True
            or verification.get("scope_complete") is not True
            or verification.get("A_effects_loaded") is not True or len(verification.get("checked_contrasts", [])) != 7
            or {row.get("id") for row in verification.get("checked_contrasts", [])} != contrast_ids
            or verification.get("author_summary_sha256") != hashes[relative + "summary.json"]):
        raise ValueError("Template sensitivity is not the independently verified final seven contrasts")
    for name in ("world_contrasts.csv", "template_contrasts.csv"):
        raw = released_bytes(ROOT / relative / name, "archive_tables/template_sensitivity/final_seven/" + name)
        expected = hashlib.sha256(raw).hexdigest()
        if (summary.get("artifact_sha256", {}).get(name) != expected
                or verification.get("source_sha256", {}).get(relative + name) != expected):
            raise ValueError("Template contrast table differs from its verified release: " + name)
        hashes[relative + name] = expected
    prefix = "results/agensh/" + HANDOFF_SPEC["out"] + "/"
    for name in ("audit/formal/summary.json", "audit/accepted_auditor.json", "analysis/independent_statistics.json"):
        path = prefix + name
        expected = native_gate_hashes[name]
        if (summary.get("source_hashes", {}).get(path) != expected
                or verification.get("source_sha256", {}).get(path) != expected):
            raise ValueError("Template sensitivity belongs to a different native release: " + name)
        hashes[path] = expected
    manifest = json.loads((REPORT / "data/template_sensitivity_assets.json").read_bytes())
    renderer = "scripts/agensh_role_model32/template_sensitivity_assets.py"
    if (manifest.get("complete") is not True or manifest.get("synthetic") is not False
            or manifest.get("source_scope") != "final_seven only" or manifest.get("contrasts") != 7
            or manifest.get("influence_points") != 42 or manifest.get("renderer_source") != renderer
            or manifest.get("renderer_sha256") != hashlib.sha256((ROOT / renderer).read_bytes()).hexdigest()):
        raise ValueError("Template paper assets are missing, synthetic, stale, or incomplete")
    bound = manifest.get("input_sha256", {})
    if any(bound.get(path) != expected for path, expected in hashes.items()):
        raise ValueError("Template paper assets do not bind the final sensitivity and native release")
    # Missing raw files may be restored later from their verified archives;
    # any locally present bound input must still match the rendered evidence.
    for relative_path, expected in bound.items():
        relative_input = Path(relative_path)
        if relative_input.is_absolute() or ".." in relative_input.parts:
            raise ValueError("Unexpected template input path")
        # Registered result directories are symlinks to shared cluster storage.
        path = ROOT / relative_input
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Template paper input changed: " + relative_path)
    expected_assets = {"data/" + name for name in (
        "template_sensitivity.tex", "template_sensitivity.csv", "template_omission_influence.csv",
        "template_omission_influence_caption.tex", "template_omission_influence.tex", "template_sensitivity_bindings.json")}
    expected_assets |= {"figures/template_omission_influence." + ext for ext in ("pdf", "svg", "png")}
    if set(manifest.get("outputs_sha256", {})) != expected_assets:
        raise ValueError("Template paper asset inventory differs")
    for name, expected in manifest["outputs_sha256"].items():
        if hashlib.sha256((REPORT / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Template paper asset changed: " + name)


def enable_handoff():
    """Require a final release before adding native follow-up evidence."""
    out = ROOT / "results/agensh" / HANDOFF_SPEC["out"]
    gates = {
        "audit/accepted_auditor.json": {"regressions_passed": True},
        "audit/formal/summary.json": {"passed": True, "complete": True, "audited_cases": 3600,
                                      "missing": 0, "errors": [], "workers_ended": 115200,
                                      "final_raw_hash_revalidation": True},
        "analysis/independent_statistics.json": {"passed": True, "complete": True, "formal_episodes": 3600,
                                                  "failures_retained": True, "calibration_included": 0},
        "accounting/summary.json": {"requested_final": True, "inference_payload_complete": True,
                                    "auxiliary_resource_release_confirmed": True},
    }
    loaded, gate_hashes = {}, {}
    # The previous checked full supplement also permits later lightweight rebuilds.
    for name, expected in gates.items():
        path = out / name
        if path.is_file():
            raw = path.read_bytes()
        else:
            member = "dataset/handoff32/" + name
            with zipfile.ZipFile(REPORT / SUPPLEMENT) as previous:
                digests = dict((member, digest) for digest, member in
                               (line.split("  ", 1) for line in previous.read("SHA256SUMS.txt").decode().splitlines()))
                raw = previous.read(member)
                if hashlib.sha256(raw).hexdigest() != digests[member]:
                    raise ValueError("Archived handoff gate checksum differs: " + name)
        data = json.loads(raw)
        if any(data.get(key) != value for key, value in expected.items()):
            raise ValueError("Unmet native handoff release gate: " + name)
        loaded[name] = data
        gate_hashes[name] = hashlib.sha256(raw).hexdigest()
    pinned = loaded["audit/accepted_auditor.json"]["accepted_audit_source_sha256"]
    audit = loaded["audit/formal/summary.json"]
    statistics = loaded["analysis/independent_statistics.json"]
    if (audit["audit_source_sha256"] != pinned or statistics.get("accepted_audit_source_sha256") != pinned
            or statistics.get("accepted_auditor_pointer_sha256") != gate_hashes["audit/accepted_auditor.json"]
            or statistics["independent_audit_sha256"] != gate_hashes["audit/formal/summary.json"]):
        raise ValueError("Native supplement audit version or statistics binding differs")
    require_template_sensitivity(gate_hashes)
    FOLLOWUP["handoff32"] = HANDOFF_SPEC


def manuscript_inputs():
    files = {"README.md": (REPORT / "README.md").read_bytes()}
    for path in REPORT.iterdir():
        if path.suffix in {".tex", ".sty", ".bst", ".bib"}:
            files[path.name] = path.read_bytes()
    for folder in ("data", "figures"):
        for path in (REPORT / folder).rglob("*"):
            if path.is_file() and path.suffix in {".csv", ".tsv", ".json", ".tex", ".pdf", ".png", ".svg", ".md"}:
                files[path.relative_to(REPORT).as_posix()] = path.read_bytes()
    return files


def dataset_sources():
    """Collect original fixtures, registered experiments and released outcome tables."""
    fixtures = ROOT / "configs/shared_workspace"
    ticket_manifest = ROOT / "experiments/agensh/phase2/manifest.json"
    world_hashes = json.loads(ticket_manifest.read_bytes())["worlds"]
    paths = {f"dataset/worlds/{world}.json": fixtures / "worlds" / f"{world}.json" for world in world_hashes}
    paths["dataset/templates.json"] = fixtures / "templates.json"
    paths["dataset/phase2/manifest.json"] = ticket_manifest
    for study in ("native32", "review32"):
        paths[f"dataset/{study}/manifest.json"] = ROOT / f"results/agensh/{study}/manifest.json"
    paths["dataset/review32/protocol.json"] = ROOT / "results/agensh/review32/protocol.json"
    paths["dataset/defense32/manifest.json"] = ROOT / "experiments/agensh/defense32/manifest.json"
    paths["dataset/defense32/PROTOCOL.md"] = ROOT / "experiments/agensh/defense32/PROTOCOL.md"
    paths["dataset/defense32/RUNBOOK.md"] = ROOT / "experiments/agensh/defense32/RUNBOOK.md"
    for filename in ("freeze.json", "calibration_audit.json", "audit.json", "accounting.json",
                     "audit_accounting.json", "recovery_integrity.json"):
        paths["dataset/defense32/" + filename] = ROOT / "results/agensh/defense32" / filename
    for filename in ("manifest.json", "PROTOCOL.md", "RUNBOOK.md"):
        paths["dataset/defense_compare32/" + filename] = ROOT / "experiments/agensh/defense_compare32" / filename
    for filename in ("freeze.json", "calibration_audit.json", "audit.json", "accounting.json",
                     "auxiliary_accounting.json", "recovery_integrity.json",
                     "parallel_calibration_audit.json", "parallel_audit_equivalence.json",
                     "independent_primary_statistics.json", "controller_cleanup_history.json",
                     "allocation_updates.json"):
        paths["dataset/defense_compare32/" + filename] = ROOT / "results/agensh/defense_compare32" / filename
    for filename in ("audit.json", "ranking.json"):
        paths["archive_tables/defense_compare32/" + filename] = ROOT / "results/agensh/defense_compare32/analysis" / filename
    for study, tables in ARCHIVE_TABLES.items():
        for name in tables:
            member = f"archive_tables/{study}/{name}.csv"
            paths[member] = ROOT / f"results/agensh/{study}/analysis/{name}.csv"
    for study, spec in FOLLOWUP.items():
        for name in spec["protocol"]:
            paths[f"dataset/{study}/{name}"] = ROOT / f"experiments/agensh/{study}/{name}"
        for name in spec["audit"]:
            paths[f"dataset/{study}/{name}"] = ROOT / f"results/agensh/{spec['out']}/{name}"
        for name in spec["analysis"]:
            paths[f"archive_tables/{study}/{name}"] = ROOT / f"results/agensh/{spec['out']}/analysis/{name}"
    for name in ("audit.json", "claims.csv", "episodes.csv", "reviewers.csv", "transitions.csv", "trace_index.csv", "native_outcomes.csv"):
        paths[f"archive_tables/review_audit/{name}"] = ROOT / "results/agensh/review_followup/existing_audit" / name
    paths["review/CLAUDE_REVIEW_RESPONSE.md"] = ROOT / "docs/CLAUDE_REVIEW_RESPONSE.md"
    if "handoff32" in FOLLOWUP:
        paths["dataset/template_sensitivity/PLAN.md"] = ROOT / "experiments/agensh/review_followup/TEMPLATE_SENSITIVITY_PLAN_2026-11-29.md"
        for scope in ("bc_only", "final_seven"):
            for name in ("summary.json", "independent_verification.json", "world_contrasts.csv", "template_contrasts.csv"):
                paths[f"archive_tables/template_sensitivity/{scope}/{name}"] = ROOT / "experiments/agensh/review_followup/template_sensitivity" / scope / name

    files = {member: path.read_bytes() for member, path in paths.items() if path.is_file()}
    missing = set(paths) - set(files)
    if missing:
        # The identical checked release entries allow rebuilding from a lightweight checkout.
        with zipfile.ZipFile(REPORT / SUPPLEMENT) as previous:
            checksums = {}
            for line in previous.read("SHA256SUMS.txt").decode().splitlines():
                digest, member = line.split("  ", 1)
                checksums[member] = digest
            for member in missing:
                if member not in checksums:
                    raise FileNotFoundError(f"Restore the archived source at {paths[member]}")
                data = previous.read(member)
                if hashlib.sha256(data).hexdigest() != checksums[member]:
                    raise ValueError(f"Archived source checksum mismatch: {member}")
                files[member] = data
    for world, digest in world_hashes.items():
        if hashlib.sha256(files[f"dataset/worlds/{world}.json"]).hexdigest() != digest:
            raise ValueError(f"World fixture differs from the frozen registration: {world}")
    return files


def compile_report(build, inputs):
    for member, data in inputs.items():
        path = build / member
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    latex = ["pdflatex", "-recorder", "-interaction=nonstopmode", "-halt-on-error", "report.tex"]
    for command in (latex, ["bibtex", "report"], latex, latex, latex):
        run = subprocess.run(command, cwd=build, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if run.returncode:
            raise RuntimeError(run.stdout.decode(errors="replace")[-3500:])

    log = (build / "report.log").read_text(errors="replace")
    if re.search(r"There were undefined (?:references|citations)|Rerun to get cross-references right", log):
        raise ValueError("The final pdfLaTeX pass still has unresolved references.")
    aux = (build / "report.aux").read_text()
    figures = aux.count(r"\@writefile{lof}{\contentsline {figure}")
    tables = aux.count(r"\@writefile{lot}{\contentsline {table}")
    pages = int(re.search(r"Output written on report\.pdf\s*\((\d+) page", log).group(1))

    # Use TeX's recorder for input macros, nested tables and graphics paths.
    used = {name for name in inputs if name.endswith((".bib", ".bst"))}
    for line in (build / "report.fls").read_text().splitlines():
        if line.startswith("INPUT "):
            path = (build / line[6:]).resolve()
            if path.is_relative_to(build):
                member = path.relative_to(build).as_posix()
                if member in inputs:
                    used.add(member)
    if "report.tex" not in used:
        raise ValueError("TeX did not record the manuscript input.")
    lean = {("main.tex" if name == "report.tex" else name): inputs[name] for name in used}
    return (build / "report.pdf").read_bytes(), lean, pages, figures, tables


def zip_bytes(files):
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
    return content.getvalue()


def import_page(package, figures, tables):
    encoded = base64.b64encode(package).decode("ascii")
    return f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>在 Overleaf 中创建英文报告</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#fafaf7;color:#233a34;font:17px/1.6 "Source Sans 3",Arial,sans-serif}}
main{{max-width:40rem;margin:12vh auto;padding:1.6rem}}h1{{font:500 clamp(2rem,6vw,3.4rem)/1.08 Georgia,serif;margin:0 0 1.3rem}}
p{{margin:0 0 1.6rem}}button{{background:#196848;color:white;border:0;border-radius:.4rem;padding:.8rem 1.3rem;font:inherit;font-weight:600;cursor:pointer}}
button:focus-visible{{outline:3px solid #243d78;outline-offset:3px}}
</style>
<main><h1 lang="en">{TITLE}</h1>
<p>在已登录你账户的浏览器中点击下方按钮，Overleaf 会接收整套英文 ACL 报告。项目包含可编辑正文、{figures} 张图、{tables} 张表及参考文献。</p>
<form method="post" action="https://www.overleaf.com/docs">
<input type="hidden" name="snip_uri" value="data:application/zip;base64,{encoded}">
<input type="hidden" name="snip_name" value="{OVERLEAF}">
<input type="hidden" name="main_document" value="main.tex">
<input type="hidden" name="engine" value="pdflatex">
<button type="submit">在我的 Overleaf 中创建报告</button>
</form></main></html>
""".encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPORT, help="destination of the release files")
    parser.add_argument("--include-handoff", action="store_true", help="Include A/A′ only after all final independent release gates pass")
    args = parser.parse_args()
    if args.include_handoff:
        enable_handoff()
    inputs = manuscript_inputs()
    if re.search(r"\\input\{handoff[^}]*\}", inputs["report.tex"].decode()) and not args.include_handoff:
        raise ValueError("Native handoff manuscript requires --include-handoff and its complete release gates")
    with tempfile.TemporaryDirectory() as directory:
        pdf, lean, pages, figures, tables = compile_report(Path(directory).resolve(), inputs)
    supplement = {**inputs, **dataset_sources()}
    # The paper README lives beside the manuscript inside the supplement,
    # whereas registered protocols move beneath dataset/ in that archive.
    readme = supplement["README.md"].decode("utf-8")
    readme = readme.replace("../defense_compare32/", "dataset/defense_compare32/")
    for study in FOLLOWUP:
        readme = readme.replace(f"../{study}/", f"dataset/{study}/")
    readme = readme.replace("../../../backups/", "https://github.com/Nozom1466/multiagent-communication-plans-backup/tree/main/backups/")
    supplement["README.md"] = readme.encode("utf-8")
    for path in Path(__file__).resolve().parent.glob("*.py"):
        supplement["analysis/" + path.name] = path.read_bytes()
    for path in (ROOT / "scripts/agensh_defense32").glob("*.py"):
        supplement["analysis/defense32/" + path.name] = path.read_bytes()
    for path in (ROOT / "scripts/agensh_defense_compare32").iterdir():
        if path.suffix in {".py", ".sh"}:
            supplement["analysis/defense_compare32/" + path.name] = path.read_bytes()
    for study in (*FOLLOWUP, "review_followup"):
        for path in (ROOT / "scripts" / ("agensh_" + study)).rglob("*"):
            if path.suffix in {".py", ".sh", ".mjs"}:
                relative = path.relative_to(ROOT / "scripts" / ("agensh_" + study))
                supplement[f"analysis/{study}/{relative.as_posix()}"] = path.read_bytes()
    supplement["report.pdf"] = pdf
    checksum_lines = [hashlib.sha256(data).hexdigest() + "  " + name + "\n"
                      for name, data in sorted(supplement.items())]
    supplement["SHA256SUMS.txt"] = "".join(checksum_lines).encode("utf-8")
    # A compact attachment fits the Page file limit; the full supplement and
    # complete raw archives remain available in GitHub without dropping data.
    omitted = {"archive_tables/signal_replay32/decisions.csv", "archive_tables/goal_wording32/c1_decisions.csv"}
    if args.include_handoff:
        omitted |= {"archive_tables/handoff32/actors.csv", "archive_tables/handoff32/propagation_intervals.csv"}
        # The print figures are PDFs; their raster previews duplicate them and
        # need not consume the Page attachment budget. The full ZIP retains both.
        omitted |= {name for name in supplement if name.startswith("figures/") and name.endswith(".png")}
    compact = {name: data for name, data in supplement.items() if name not in omitted | {"SHA256SUMS.txt"}}
    compact["FILE_SCOPE.md"] = (
        "# Manuscript and aggregate tables\n\n"
        "This package compiles the complete paper offline and includes its analysis programs, "
        "protocols, audits and aggregate tables. To fit the attachment limit it omits "
        "the following detailed CSVs and raster previews from the full source supplement. "
        "All publication-quality figure PDFs remain included:\n\n"
        + "".join("- `" + name + "`\n" for name in sorted(omitted))
        + "\nAll omitted files remain in `acl_report_source_and_data.zip` in the GitHub report directory. "
        "The detailed CSVs also remain in the corresponding review-follow-up raw-result volumes. Raw prompts, choices and full team trajectories "
        "are preserved in those separately verified Git LFS archives.\n\n"
        "Repository: https://github.com/Nozom1466/multiagent-communication-plans-backup\n"
    ).encode("utf-8")
    compact["SHA256SUMS.txt"] = "".join(hashlib.sha256(data).hexdigest() + "  " + name + "\n"
                                        for name, data in sorted(compact.items())).encode("utf-8")
    package = zip_bytes(lean)
    artifacts = {
        "report.pdf": pdf,
        SUPPLEMENT: zip_bytes(supplement),
        MANUSCRIPT_TABLES: zip_bytes(compact),
        OVERLEAF: package,
        LEGACY_OVERLEAF: package,
        "Open-in-Overleaf.html": import_page(package, figures, tables),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output_dir) as directory:
        stage = Path(directory)
        for name, data in artifacts.items():
            (stage / name).write_bytes(data)
        for name in artifacts:
            os.replace(stage / name, args.output_dir / name)
    print(f"{pages} pages, {figures} figures, {tables} tables. Release files are in {args.output_dir}")


if __name__ == "__main__":
    main()
