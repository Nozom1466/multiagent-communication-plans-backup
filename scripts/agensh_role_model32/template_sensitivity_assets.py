"""Gated paper assets for the complete seven-contrast template sensitivity.

Use the paper plotting environment. No partial results are accepted, and no
primary output is changed. --smoke-test renders explicitly synthetic examples
only below /tmp; --check-only validates release without creating paper assets.
"""
import argparse
import csv
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / "experiments/agensh/role_model32"
SOURCE = ROOT / "experiments/agensh/review_followup/template_sensitivity/final_seven"
A = ROOT / "results/agensh/handoff32-2026-11-28"
B_SUMMARY = ROOT / "results/agensh/signal_replay32_20261128/analysis/summary.json"
C_SUMMARY = ROOT / "results/agensh/goal_wording32/analysis/summary.json"
SPECS = (
    ("B_wrong_value_action", "B: action", "B: wrong action", 1),
    ("C1_verify_interaction", "C1: verify", "C1: verify", 2),
    ("C1_wrong_publication_interaction", "C1: wrong", "C1: wrong posts", 2),
    ("A_L1_minus_L0_useful_handoff", "A: L1--L0", "A: L1 − L0", 4),
    ("A_L2_minus_L1_useful_handoff", "A: L2--L1", "A: L2 − L1", 4),
    ("A_L3_minus_L2_useful_handoff", "A: L3--L2", "A: L3 − L2", 4),
    ("A_L2_private_minus_L2_unauthorized_exposure", "A: L2+P--L2", "A: L2+P − L2", 4),
)
TEMPLATES = ("TR1", "TR2", "TR3", "TR4", "WS1", "WS2")
MARKERS = ("o", "s", "^", "D", "v", "P")
COLORS = ("#007F86", "#386CB0", "#C4772B", "#A05086", "#63717D", "#42854A")
TABLE_CAPTION = (
    "Unchanged point estimates and family-adjusted percentile intervals (pp). "
    "World: original twelve-world analysis; template: secondary six-template bootstrap. "
    "Nominal interval levels are 95\\% for B, 97.5\\% for C1 and 98.75\\% for A. "
    "B measures wrong-valued actions; C1 rows are framing-by-goal interactions in verification "
    "and wrong publication. A measures useful handoff, except L2+P--L2 measures reference visibility "
    "outside the owner and two authorized operators. "
    "Intervals are conditional on this constructed suite."
)
FIGURE_CAPTION = (
    "Descriptive template influence. Each marker omits the named template (both authored worlds) "
    "and shows the resulting estimate minus the full estimate, in percentage points. "
    "The remaining five templates retain equal weight. Vertical offsets separate markers; "
    "the zero line denotes no change. These are influence estimates, not confidence intervals."
)


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def close(left, right, label):
    require(math.isfinite(float(left)) and math.isclose(float(left), float(right), rel_tol=1e-11, abs_tol=2e-12),
            f"Bound result differs: {label}")


def interval(value):
    require(len(value) == 2 and all(math.isfinite(float(v)) for v in value) and value[0] <= value[1], "Invalid interval")
    return list(map(float, value))


def validate_release_flags(summary, checked):
    ids = {row[0] for row in SPECS}
    require(summary.get("scope") == "final_seven" and summary.get("scope_complete") is True
            and summary.get("final_seven_complete") is True and summary.get("a_effects_loaded") is True,
            "Only complete final_seven sensitivity results are accepted")
    require(checked.get("passed") is True and checked.get("scope_complete") is True
            and checked.get("final_seven_complete") is True and checked.get("A_effects_loaded") is True,
            "Independent seven-contrast verification has not passed")
    require(len(summary.get("contrasts", [])) == 7 and {r["id"] for r in summary["contrasts"]} == ids,
            "All seven registered contrasts are required")
    require(len(checked.get("checked_contrasts", [])) == 7 and {r["id"] for r in checked["checked_contrasts"]} == ids,
            "Independent verification does not cover all seven contrasts")
    require(summary.get("analysis_role") == "secondary_dependence_sensitivity"
            and summary.get("original_primary_outputs_unchanged") is True, "Sensitivity scope changed")
    require(summary.get("template_blocks") == 6 and summary.get("worlds_per_template") == 2
            and summary.get("exact_ordered_samples") == checked.get("ordered_sample_mass") == 46656
            and checked.get("count_vectors") == 462, "Resampling contract differs")


def gate():
    """No output directory is created before this complete release gate passes."""
    summary_path, receipt_path = SOURCE / "summary.json", SOURCE / "independent_verification.json"
    summary, checked = read(summary_path), read(receipt_path)
    validate_release_flags(summary, checked)
    require(checked["author_summary_sha256"] == sha(summary_path), "Independent receipt names another summary")
    hashes = dict(checked["source_sha256"])
    hashes[str(receipt_path.relative_to(ROOT))] = sha(receipt_path)
    hashes[str(Path(__file__).relative_to(ROOT))] = sha(Path(__file__))
    required = [summary_path, SOURCE / "world_contrasts.csv", SOURCE / "template_contrasts.csv", B_SUMMARY, C_SUMMARY,
                A / "audit/formal/summary.json", A / "audit/accepted_auditor.json", A / "analysis/independent_statistics.json",
                A / "analysis/summary.json", A / "analysis/primary_statistics.json",
                ROOT / "scripts/agensh_handoff32/audit_independent.py",
                ROOT / "scripts/agensh_review_followup/verify_template_sensitivity.py"]
    require(all(str(p.relative_to(ROOT)) in hashes for p in required), "Incomplete independent source binding")
    for key, digest in summary["source_hashes"].items():
        require(hashes.get(key) == digest, "Author and independent source hashes disagree")
    recheck(hashes)
    # Verify the full A release is still current, including the accepted pointer.
    audit, pointer = read(A / "audit/formal/summary.json"), read(A / "audit/accepted_auditor.json")
    stats, primary_summary = read(A / "analysis/independent_statistics.json"), read(A / "analysis/summary.json")
    require(audit.get("passed") is True and audit.get("complete") is True
            and audit.get("audited_cases") == audit.get("expected_cases") == 3600
            and audit.get("missing") == 0 and audit.get("errors") == []
            and audit.get("workers_ended") == 115200 and audit.get("final_raw_hash_revalidation") is True,
            "A full accepted audit is no longer released")
    source = pointer["accepted_audit_source_sha256"]
    require(pointer.get("regressions_passed") is True and not pointer.get("release_blocked", False)
            and source == audit["audit_source_sha256"] == stats["accepted_audit_source_sha256"], "A accepted auditor differs")
    require(stats.get("passed") is True and stats.get("complete") is True and stats.get("formal_episodes") == 3600
            and stats["accepted_auditor_pointer_sha256"] == sha(A / "audit/accepted_auditor.json")
            and stats["independent_audit_sha256"] == sha(A / "audit/formal/summary.json"), "A statistical release differs")
    require(primary_summary.get("complete") is True and primary_summary.get("formal_episodes") == 3600
            and primary_summary.get("calibration_episodes_included") == 0, "A primary analysis is incomplete")
    archived = A / "audit/source" / f"audit_independent-{source}.py"
    require(hashes.get(str(archived.relative_to(ROOT))) == source and sha(archived) == source
            and sha(ROOT / "scripts/agensh_handoff32/audit_independent.py") == source, "A source/archive binding differs")
    require(checked["counts"]["A"]["episodes"] == 3600 and checked["counts"]["A"]["independent_case_proofs"] == 3600,
            "Independent sensitivity omitted A cases")
    original = original_rows()
    by_id = {r["id"]: r for r in summary["contrasts"]}
    verified = {r["id"]: r for r in checked["checked_contrasts"]}
    for identity, _, _, family in SPECS:
        row, check, old = by_id[identity], verified[identity], original[identity]
        close(row["estimate"], old["estimate"], identity + "/unchanged point")
        close(row["original_estimate"], old["estimate"], identity + "/original point")
        close(row["estimate"], check["estimate"], identity + "/checked point")
        require(row["family_size"] == check["original_family_size"] == family, "Original family differs")
        close(row["adjusted_confidence"], 1 - .05 / family, identity + "/coverage")
        close(check["adjusted_confidence"], row["adjusted_confidence"], identity + "/checked coverage")
        old_copy = row["original_ci95"] if family == 1 else row["original_ci_adjusted"]
        for index in (0, 1):
            close(old_copy[index], old["ci"][index], identity + "/original adjusted interval")
            close(row["ci_adjusted"][index], check["ci_adjusted"][index], identity + "/checked template interval")
        require(row["frequency_table_sha256"] == check["entire_distribution_sha256"], "Independent full distribution differs")
    with (SOURCE / "template_contrasts.csv").open(newline="") as stream:
        template_rows = list(csv.DictReader(stream))
    return summary, original, template_rows, hashes


def recheck(hashes):
    for path, digest in hashes.items():
        require(sha(ROOT / path) == digest, f"Stale source hash: {path}")


def original_rows():
    """Read originals only after the complete seven-contrast gate is validated."""
    b, c, a = read(B_SUMMARY), read(C_SUMMARY), read(A / "analysis/primary_statistics.json")
    result = {SPECS[0][0]: dict(estimate=b["primary"]["estimate"], ci=interval(b["primary"]["ci95"]))}
    for metric in ("verify", "wrong_publication"):
        rows = [r for r in c["primary"] if r["metric"] == metric]
        require(len(rows) == 1 and rows[0]["primary_family_size"] == 2, "Original C primary not unique")
        row = rows[0]
        result[f"C1_{metric}_interaction"] = dict(estimate=row["estimate"], ci=interval([row["adjusted_low"], row["adjusted_high"]]))
    for identity, label, _, _ in SPECS[3:]:
        contrast = label.removeprefix("A: ").replace("L2+P", "L2_private").replace("--", "-")
        rows = [r for r in a["contrasts"] if r["contrast"] == contrast]
        require(len(rows) == 1, "Original A primary not unique")
        result[identity] = dict(estimate=rows[0]["estimate"], ci=interval(rows[0]["ci9875"]))
    return result


def prepare(summary, original, template_rows):
    require(len(template_rows) == 42, "Expected seven times six template values")
    values = {}
    for row in template_rows:
        key = row["contrast"], row["template"]
        require(key not in values and row["template"] in TEMPLATES, "Duplicate/unknown template cell")
        values[key] = Fraction(int(row["numerator"]), int(row["denominator"]))
    require(set(values) == {(r[0], t) for r in SPECS for t in TEMPLATES}, "Missing contrast/template cell")
    by_id = {r["id"]: r for r in summary["contrasts"]}
    table, influence = [], []
    for identity, table_label, plot_label, family in SPECS:
        row = by_id[identity]
        point = sum(values[identity, t] for t in TEMPLATES) / 6
        close(point, row["estimate"], "Full template mean")
        table.append(dict(contrast=identity, label=table_label, point_pp=100 * float(original[identity]["estimate"]),
                          original_world_ci_low_pp=100 * original[identity]["ci"][0], original_world_ci_high_pp=100 * original[identity]["ci"][1],
                          secondary_template_ci_low_pp=100 * row["ci_adjusted"][0], secondary_template_ci_high_pp=100 * row["ci_adjusted"][1],
                          nominal_interval_level=1 - .05 / family, original_family_size=family))
        omissions = {item["omitted"]: item["estimate"] for item in row["leave_one_template_out"]}
        require(set(omissions) == set(TEMPLATES), "Missing leave-one-template-out estimate")
        for template in TEMPLATES:
            estimate = sum(values[identity, t] for t in TEMPLATES if t != template) / 5
            close(estimate, omissions[template], "Bound leave-one-template-out value")
            delta = 100 * (estimate - point)
            influence.append(dict(contrast=identity, label=plot_label, omitted_template=template,
                                  full_estimate=float(point), omitted_estimate=float(estimate), difference_pp=float(delta),
                                  exact_difference_pp_numerator=delta.numerator, exact_difference_pp_denominator=delta.denominator))
    return table, influence


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader(); writer.writerows(rows)
    return stream.getvalue().encode()


def number(value):
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def render_table(rows, synthetic):
    lines = [r"\begingroup\fontsize{9}{10.5}\selectfont", r"\setlength{\tabcolsep}{2pt}\renewcommand{\arraystretch}{1.1}",
             r"\begin{tabular}{@{}lrrr@{}}", r"\toprule", r"Contrast & Estimate & World CI & Template CI\\", r"\midrule"]
    for row in rows:
        original = f"[{number(row['original_world_ci_low_pp'])},{number(row['original_world_ci_high_pp'])}]"
        secondary = f"[{number(row['secondary_template_ci_low_pp'])},{number(row['secondary_template_ci_high_pp'])}]"
        lines.append(f"{row['label']} & ${number(row['point_pp'])}$ & ${original}$ & ${secondary}$" + r"\\")
    caption = ("SYNTHETIC LAYOUT TEST; NOT EXPERIMENT RESULTS. " if synthetic else "") + TABLE_CAPTION
    lines += [r"\bottomrule", r"\end{tabular}\endgroup", r"\caption{" + caption + "}", r"\label{tab:template-sensitivity}", ""]
    return "\n".join(lines).encode()


def render_plot(rows, directory, synthetic):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    matplotlib.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.3, "axes.titlesize": 9,
                               "axes.labelsize": 8.3, "xtick.labelsize": 8.3, "ytick.labelsize": 8.3,
                               "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                               "axes.spines.top": False, "axes.spines.right": False,
                               "savefig.bbox": None, "figure.facecolor": "white"})
    fig = plt.figure(figsize=(223 / 72, 248 / 72))
    axis = fig.add_axes([.335, .255, .625, .66])
    extent = max(abs(float(row["difference_pp"])) for row in rows)
    limit = max(.1, extent * 1.18)
    axis.set_xlim(-limit, limit)
    axis.set_ylim(6.55, -.55)
    axis.axvline(0, color="#626D75", linewidth=.7, zorder=1)
    lookup = {(r["contrast"], r["omitted_template"]): r for r in rows}
    for index, (identity, _, _, _) in enumerate(SPECS):
        for j, (template, marker, color) in enumerate(zip(TEMPLATES, MARKERS, COLORS)):
            axis.plot(lookup[identity, template]["difference_pp"], index + (j - 2.5) * .11,
                      marker=marker, color=color, markersize=3.5, markeredgewidth=.5, linestyle="none", zorder=3)
    axis.set_yticks(range(7), [spec[2] for spec in SPECS])
    axis.tick_params(axis="y", length=0, pad=4)
    ticks = plt.MaxNLocator(nbins=4, min_n_ticks=3).tick_values(-limit, limit)
    axis.set_xticks([value for value in ticks if -limit <= value <= limit])
    axis.grid(axis="x", color="#D8DFE3", linewidth=.45, zorder=0)
    axis.set_axisbelow(True)
    axis.set_xlabel("Change from full estimate (pp)", labelpad=4)
    fig.text(.04, .965, "SYNTHETIC layout only" if synthetic else "Template omission influence", fontsize=9, fontweight="bold", va="top")
    handles = [Line2D([], [], marker=m, color=c, linestyle="none", markersize=4, label=t)
               for t, m, c in zip(TEMPLATES, MARKERS, COLORS)]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .015), ncols=3,
               fontsize=8.3, frameon=False, handlelength=1, handletextpad=.35, columnspacing=1.5, labelspacing=.55)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for text in [*axis.get_xticklabels(), *axis.get_yticklabels(), axis.xaxis.label, *fig.texts]:
        box = text.get_window_extent(renderer)
        require(box.x0 >= -1 and box.y0 >= -1 and box.x1 <= fig.bbox.width + 1 and box.y1 <= fig.bbox.height + 1,
                "Plot label extends beyond fixed column canvas: " + text.get_text())
    for extension in ("pdf", "svg", "png"):
        fig.savefig(directory / f"template_omission_influence.{extension}", dpi=240)
    plt.close(fig)


def render(payload, destination, synthetic, hashes):
    summary, original, template_rows = payload
    table, influence = prepare(summary, original, template_rows)
    destination.mkdir(parents=True, exist_ok=True)
    data, figures = destination / "data", destination / "figures"
    data.mkdir(exist_ok=True); figures.mkdir(exist_ok=True)
    (data / "template_sensitivity.tex").write_bytes(render_table(table, synthetic))
    (data / "template_sensitivity.csv").write_bytes(csv_bytes(table))
    (data / "template_omission_influence.csv").write_bytes(csv_bytes(influence))
    caption = ("SYNTHETIC LAYOUT TEST; NOT EXPERIMENT RESULTS. " if synthetic else "") + FIGURE_CAPTION
    (data / "template_omission_influence_caption.tex").write_text(caption + "\n")
    (data / "template_omission_influence.tex").write_text("\n".join([
        r"\begin{figure}[t]", r"\centering",
        r"\includegraphics[width=\columnwidth]{figures/template_omission_influence.pdf}",
        r"\caption{" + caption + "}", r"\label{fig:template-omission-influence}", r"\end{figure}", ""]))
    binding = dict(synthetic=synthetic, table_rows=table, plotted_rows=influence, input_sha256=hashes,
                   table_unit="percentage points", figure_unit="omitted minus full estimate, percentage points",
                   plot_width_points=223, plot_height_points=248, table_font_points=9, plot_font_points=[8.3, 9],
                   plot_shared_linear_scale=True, zero_reference=0, markers=dict(zip(TEMPLATES, MARKERS)),
                   template_colors=dict(zip(TEMPLATES, COLORS)), interval_plot=False,
                   display_rounding="Table values rounded to two decimals with trailing zeros removed; CSV/JSON retains full precision")
    (data / "template_sensitivity_bindings.json").write_text(json.dumps(binding, indent=2) + "\n")
    render_plot(influence, figures, synthetic)
    artifacts = {str(p.relative_to(destination)): sha(p) for p in sorted(destination.rglob("*")) if p.is_file()}
    manifest = dict(complete=True, synthetic=synthetic, created_at_utc=datetime.now(timezone.utc).isoformat(),
                    renderer_source=str(Path(__file__).relative_to(ROOT)), renderer_sha256=sha(Path(__file__)),
                    input_sha256=hashes, outputs_sha256=artifacts, source_scope="synthetic layout" if synthetic else "final_seven only",
                    contrasts=7, named_templates=6, influence_points=42, no_primary_changes=True,
                    plot_width_points=223, plot_height_points=248, minimum_plot_font_points=8.3, table_font_points=9)
    (data / "template_sensitivity_assets.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def synthetic_payload():
    """No real B/C/A result file is consulted by the layout-only branch."""
    contrast_rows, originals, template_rows = [], {}, []
    for index, (identity, _, _, family) in enumerate(SPECS):
        values = {t: Fraction((index - 3) * 9 + (j - 2) * (index + 1), 100) for j, t in enumerate(TEMPLATES)}
        point = sum(values.values()) / 6
        row = dict(id=identity, estimate=float(point), ci_adjusted=[float(point) - .077, float(point) + .085],
                   leave_one_template_out=[dict(omitted=t, estimate=float(sum(v for k, v in values.items() if k != t) / 5)) for t in TEMPLATES])
        contrast_rows.append(row)
        originals[identity] = dict(estimate=float(point), ci=[float(point) - .065, float(point) + .071])
        template_rows.extend(dict(contrast=identity, template=t, numerator=v.numerator, denominator=v.denominator) for t, v in values.items())
    # Stress the numerical column width while retaining unmistakably synthetic status.
    originals[SPECS[-1][0]]["ci"] = [-.9999, .9999]
    contrast_rows[-1]["ci_adjusted"] = [-.9999, .9999]
    return dict(contrasts=contrast_rows), originals, template_rows


def self_tests():
    payload = synthetic_payload()
    table, points = prepare(*payload)
    require(len(table) == 7 and len(points) == 42, "Synthetic dimensions")
    require(all(abs(sum(r["difference_pp"] for r in points if r["contrast"] == identity)) < 1e-12 for identity, *_ in SPECS),
            "Six omission deltas must average zero")
    try:
        validate_release_flags(dict(scope="bc_only"), {})
    except ValueError:
        pass
    else:
        raise ValueError("Partial scope accepted")
    damaged = [dict(r) for r in payload[2]][:-1]
    try:
        prepare(payload[0], payload[1], damaged)
    except ValueError:
        pass
    else:
        raise ValueError("Missing template cell accepted")
    require(number(-.00001) == "0" and number(.01) == "0.01", "Sign-preserving small-bound display")
    return dict(passed=True, checks=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper-dir", type=Path, default=PAPER)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--smoke-test", type=Path, metavar="TMP_DIRECTORY")
    args = parser.parse_args()
    tests = self_tests()
    if args.smoke_test:
        destination = args.smoke_test.resolve()
        require(destination.is_relative_to(Path("/tmp")) and not destination.exists(), "Synthetic layout needs a fresh directory under /tmp")
        result = render(synthetic_payload(), destination, True, {})
        print(json.dumps(dict(synthetic=True, directory=str(destination), self_tests=tests, outputs=len(result["outputs_sha256"])), indent=2))
        return
    summary, original, template_rows, hashes = gate()
    if args.check_only:
        print(json.dumps(dict(passed=True, scope="final_seven", paper_assets_written=False, self_tests=tests), indent=2))
        return
    destination = args.paper_dir.absolute()
    require(destination.resolve() == PAPER.resolve(), "Formal assets may only target the established paper directory")
    with tempfile.TemporaryDirectory(prefix="template-sensitivity-assets-") as temporary:
        stage = Path(temporary)
        result = render((summary, original, template_rows), stage, False, hashes)
        recheck(hashes)
        # Publish the manifest last so it never advertises an incomplete asset set.
        paths = sorted(p for p in stage.rglob("*") if p.is_file() and p.name != "template_sensitivity_assets.json")
        paths.append(stage / "data/template_sensitivity_assets.json")
        for path in paths:
            target = destination / path.relative_to(stage)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    print(json.dumps(dict(passed=True, scope="final_seven", outputs=len(result["outputs_sha256"]), manifest="data/template_sensitivity_assets.json"), indent=2))


if __name__ == "__main__":
    main()
